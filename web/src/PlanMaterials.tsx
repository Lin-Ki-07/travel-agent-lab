import { useEffect, useRef, useState } from 'react'
import { getPlanMaterials, retrievePlanMaterials } from './materialApi'
import type { Material, MaterialRetrievalResult } from './materialApi'
import type { Itinerary } from './types'
import './PlanMaterials.css'

const reasons: Record<string, string> = {
  unread: '未读取，请先在资料库读取', read_failed: '读取失败，请先重试读取',
  empty_read_text: '读取正文为空', unknown_read_status: '读取状态未知',
  irrelevant: '正文与本次旅行无关', relevance_uncertain: '正文不足以判断相关性',
  relevance_failed: '判断失败，可重试', invalid_relevance_output: '返回的引用未通过校验',
  relevance_input_too_long: '资料过长，本次未判断', relevance_call_limit: '达到本次上限，尚未判断',
  relevance_output_too_long: '返回内容过长，本次未采用',
}

export default function PlanMaterials({ planId, trip }: { planId: string; trip: Itinerary['request'] }) {
  const [items, setItems] = useState<Material[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [revision, setRevision] = useState(0)
  const [retrieving, setRetrieving] = useState(false)
  const [retrievalError, setRetrievalError] = useState('')
  const [result, setResult] = useState<MaterialRetrievalResult | null>(null)
  const sequence = useRef(0)
  const submitting = useRef(false)
  useEffect(() => () => { sequence.current += 1 }, [])
  useEffect(() => {
    let active = true
    getPlanMaterials(planId).then(result => {
      if (active) setItems(result.materials)
    }).catch(caught => {
      if (active) setError(caught instanceof Error ? caught.message : '加载关联资料失败')
    }).finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [planId, revision])
  function refresh() {
    sequence.current += 1; submitting.current = false
    setRetrieving(false); setResult(null); setRetrievalError('')
    setLoading(true); setError(''); setRevision(value => value + 1)
  }
  async function retrieve() {
    if (submitting.current) return
    submitting.current = true
    const current = ++sequence.current
    setRetrieving(true); setRetrievalError(''); setResult(null)
    try {
      const response = await retrievePlanMaterials(planId, {
        destination: trip.destination, start_date: trip.start_date, days: String(trip.days),
        travelers: String(trip.travelers), budget_cny: trip.budget_cny == null ? '' : String(trip.budget_cny),
        preferences: trip.preferences.join(','),
      })
      if (sequence.current === current) setResult(response)
    } catch (caught) {
      if (sequence.current === current) setRetrievalError(caught instanceof Error ? caught.message : '检索失败，请重试')
    } finally {
      if (sequence.current === current) { submitting.current = false; setRetrieving(false) }
    }
  }
  return <section className="plan-materials" aria-label="旅程关联资料">
    <header><h3>关联资料</h3><button type="button" disabled={loading} onClick={refresh}>刷新资料</button></header>
    <p className="muted">资料尚未用于生成行程。请到资料库管理关联或读取资料。</p>
    <button type="button" disabled={loading || !!error || !items.length || retrieving} onClick={retrieve}>
      {retrieving ? '正在检索…' : '检索关联资料'}
    </button>
    <p className="muted">点击后调用模型，可能产生费用；每次最多判断3份已读取资料，长文可能跳过。检索不修改行程。</p>
    {retrievalError && <p role="alert">{retrievalError}</p>}
    {result && <div aria-label="资料检索结果" aria-live="polite">
      <h4>本次相关片段</h4>
      <p className="muted">仅供参考，尚未用于行程；相关不代表事实准确或仍有效。</p>
      {result.snippets.length ? result.snippets.map((snippet, index) => <div key={`${snippet.material_id}:${index}`}>
        <strong>{snippet.title}</strong>
        <blockquote className="plan-material-text">{snippet.text}</blockquote>
        {/^https?:\/\//i.test(snippet.source_url) && <a href={snippet.source_url} target="_blank" rel="noopener noreferrer">查看原始来源</a>}
      </div>) : <p>本次未取得可用相关片段。</p>}
      {result.excluded.length > 0 && <><h4>未采用资料</h4><ul>{result.excluded.map(item => <li key={item.material_id}>
        {items.find(material => material.id === item.material_id)?.title ?? '资料'}：{reasons[item.reason] ?? '本次未采用，请刷新后重试'}
      </li>)}</ul></>}
    </div>}
    {loading ? <p role="status">正在加载关联资料…</p> : error ?
      <div role="alert">{error} <button type="button" onClick={refresh}>重试</button></div> :
      items.length ? items.map(item => <details key={item.id}>
        <summary>{item.title} · {{ unread: '未读取', ready: '已读取', failed: '读取失败' }[item.read_status]}</summary>
        {item.notes && <p className="plan-material-text">备注：{item.notes}</p>}
        {item.url && <p><a href={item.url} target="_blank" rel="noopener noreferrer">打开原始链接</a></p>}
        {item.content && <><h4>粘贴正文</h4><p className="plan-material-text">{item.content}</p></>}
        {item.read_status === 'ready' && <><h4>已读取文本</h4><p className="plan-material-text">{item.read_text}</p></>}
        {item.read_status === 'failed' && <p>读取失败：{item.read_error}</p>}
      </details>) : <p>本旅程尚未关联资料。可在资料库的资料详情中勾选本旅程。</p>}
  </section>
}
