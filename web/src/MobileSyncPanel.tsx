import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { listSavedPlans, type SavedPlanSummary } from './api'
import './MobileSyncPanel.css'

type PairCode = { svg: string; fingerprint: string; expiresAt: number }

async function syncRequest<T>(path: string, planIds?: string[]): Promise<T> {
  const session = await fetch('/mobile-sync/session', { cache: 'no-store' })
  if (!session.ok) throw new Error('手机同步服务未启动，请启动电脑USB同步服务。')
  const { csrf } = await session.json() as { csrf: string }
  const response = await fetch(`/mobile-sync/${path}`, {
    method: 'POST', cache: 'no-store', headers: { 'Content-Type': 'application/json', 'X-Pair-CSRF': csrf },
    body: JSON.stringify(planIds ? { plan_ids: planIds } : {}),
  })
  const result = await response.json()
  if (!response.ok) throw new Error(typeof result.detail === 'string' ? result.detail : '同步未准备好，请重试。')
  return result as T
}

export default function MobileSyncPanel() {
  const [plans, setPlans] = useState<SavedPlanSummary[]>([])
  const [selected, setSelected] = useState<Set<string>>(new Set())
  const [expanded, setExpanded] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [code, setCode] = useState<PairCode | null>(null)
  const [modal, setModal] = useState(false)
  const [expired, setExpired] = useState(false)
  const [consumed, setConsumed] = useState(false)
  const [pinVisible, setPinVisible] = useState(false)
  const dialog = useRef<HTMLDialogElement>(null)
  const pending = useRef(false)
  const requestId = useRef(0)

  useEffect(() => {
    if (!modal) return
    const previous = document.activeElement as HTMLElement | null
    dialog.current?.showModal()
    return () => { previous?.focus() }
  }, [modal])
  useEffect(() => {
    if (!code || !modal) return
    const timer = window.setInterval(() => {
      if (Date.now() >= code.expiresAt) { setExpired(true); setCode(null) }
    }, 500)
    return () => window.clearInterval(timer)
  }, [code, modal])
  useEffect(() => {
    if (!code || !modal) return
    let cancelled = false, polling = false
    const timer = window.setInterval(() => {
      if (polling) return
      polling = true
      void syncRequest<{ active: boolean }>('status').then(result => {
        if (!cancelled && !result.active) { setConsumed(true); setCode(null) }
      }).catch(() => { if (!cancelled) { setError('同步服务已断开，请重试。'); setCode(null) } }).finally(() => { polling = false })
    }, 2000)
    return () => { cancelled = true; window.clearInterval(timer) }
  }, [code, modal])

  async function openSelection() {
    if (expanded) { setExpanded(false); return }
    setExpanded(true); setError(''); setBusy(true)
    try {
      const result = await listSavedPlans()
      setPlans(result.plans)
      setSelected(previous => new Set([...previous].filter(id => result.plans.some(plan => plan.plan_id === id))))
    } catch { setError('无法读取已保存行程，请重试。') }
    finally { setBusy(false) }
  }
  function close() {
    requestId.current += 1
    setModal(false); setCode(null); setPinVisible(false)
  }
  async function prepare(pair: boolean) {
    if (pending.current || !selected.size) return
    pending.current = true; setBusy(true); setError('')
    const current = ++requestId.current
    if (pair) { setCode(null); setExpired(false); setConsumed(false); setPinVisible(false); setModal(true) }
    try {
      if (pair) {
        const result = await syncRequest<PairCode>('pair', [...selected])
        if (current === requestId.current) setCode(result)
      } else {
        await syncRequest('selection', [...selected])
        setError('已更新选择，请在手机检查并下载。')
      }
    } catch (e) { if (current === requestId.current) setError(e instanceof Error ? e.message : '同步准备失败，请重试。') }
    finally { pending.current = false; setBusy(false) }
  }

  return <section className="mobile-sync-entry">
    <button type="button" className="mobile-sync-toggle" aria-expanded={expanded} onClick={() => void openSelection()}>随身行程 · 同步到手机</button>
    {expanded && <div className="mobile-sync-selection">
      {plans.length === 0 && <p>{busy ? '正在读取…' : '先保存一份行程，再带到手机。'}</p>}
      {plans.map(plan => <label key={plan.plan_id}>
        <input type="checkbox" checked={selected.has(plan.plan_id)} disabled={busy || !selected.has(plan.plan_id) && selected.size >= 20} onChange={event => {
          const checked = event.target.checked
          setSelected(previous => { const next = new Set(previous); if (checked) next.add(plan.plan_id); else next.delete(plan.plan_id); return next })
        }} />
        <span>{plan.destination}<small>{plan.start_date} · {plan.days}天</small></span>
      </label>)}
      <button type="button" disabled={busy || !selected.size} onClick={() => void prepare(true)}>同步到手机{selected.size > 0 ? `（${selected.size}）` : ''}</button>
      <button type="button" className="mobile-sync-update" disabled={busy || !selected.size} onClick={() => void prepare(false)}>已配对，仅更新所选资料</button>
      {!modal && error && <p role="status">{error}</p>}
    </div>}
    {modal && createPortal(<dialog ref={dialog} className="mobile-sync-dialog" aria-label="手机扫码配对" onCancel={close} onClick={event => { if (event.target === event.currentTarget) close() }}>
      <div className="mobile-sync-dialog-body">
        <button className="mobile-sync-close" type="button" aria-label="关闭二维码" onClick={close}>×</button>
        <div className="mobile-sync-qr">
          {code ? <img alt="电脑配对二维码" src={`data:image/svg+xml;charset=utf-8,${encodeURIComponent(code.svg)}`} /> :
            <p role="status">{busy ? '正在生成…' : consumed ? '已扫描使用，请在手机确认结果' : expired ? '二维码已过期' : error || '暂时无法生成二维码'}</p>}
        </div>
        <p className="mobile-sync-hint">USB连接电脑，用手机App扫码配对。</p>
        {code && <button className="mobile-sync-pin-toggle" type="button" onClick={() => setPinVisible(!pinVisible)}>核对指纹</button>}
        {pinVisible && code && <p className="mobile-sync-pin">{code.fingerprint.match(/.{1,4}/g)?.join(' ')}</p>}
        {!busy && !code && <button type="button" onClick={() => void prepare(true)}>重新生成</button>}
      </div>
    </dialog>, document.body)}
  </section>
}
