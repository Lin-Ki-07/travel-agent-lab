import { useEffect, useState } from 'react'
import UsageReceipt from './UsageReceipt'
import { demoUsage } from './demoData'

interface Call {
  call_id: string; request_id: string; purpose: string; requested_model: string
  input_tokens: number | null; output_tokens: number | null
  duration_ms: number | null; status: string; usage_details: Record<string, unknown> | null
  requires_reconciliation: boolean
}
interface Usage {
  summary: { calls: number; input_tokens: number; output_tokens: number; unknown_calls: number; reconciliation_calls: number }
  calls: Call[]; truncated: boolean
}
const labels: Record<string, string> = { planning: '行程生成', requirement_parse: '需求解析',
  conversation: '旅行问答', travel_tool_reasoning: '资料查询与推理', edit_description: '替换活动描述' }
const states: Record<string, string> = { pending: '待完成', succeeded: '成功', failed: '失败' }
const tokens = (value: number | null) => value === null ? '未知' : value.toLocaleString()

export default function UsagePanel({ conversationId, busy }: { conversationId: string; busy: boolean }) {
  const [open, setOpen] = useState(false)
  const [usage, setUsage] = useState<Usage | null>(null)
  const [error, setError] = useState('')
  const [refresh, setRefresh] = useState(0)
  const [receiptAt, setReceiptAt] = useState<string | null>(null)
  useEffect(() => {
    if (!open) return
    const controller = new AbortController()
    const result = import.meta.env.VITE_STATIC_DEMO === 'true'
      ? Promise.resolve(demoUsage)
      : fetch(`/api/usage/conversations/${encodeURIComponent(conversationId)}`, { signal: controller.signal })
        .then(async response => { if (!response.ok) throw new Error('用量暂时无法读取'); return response.json() as Promise<Usage> })
    result
      .then(value => { if (!controller.signal.aborted) { setUsage(value); setError('') } })
      .catch((reason: unknown) => { if (!controller.signal.aborted) setError(reason instanceof Error ? reason.message : '读取失败') })
    return () => controller.abort()
  }, [conversationId, open, busy, refresh])
  const groups = new Map<string, Call[]>()
  for (const call of usage?.calls ?? []) {
    groups.set(call.request_id, [...(groups.get(call.request_id) ?? []), call])
  }
  return <section className="usage-panel">
    <div className="usage-toolbar"><button className="usage-trigger" type="button" aria-expanded={open} onClick={() => setOpen(!open)}>
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" aria-hidden="true">
        <path d="M5 19V12M12 19V5M19 19V9" />
      </svg>
      <span>用量</span>
      <svg className={open ? 'usage-chevron is-open' : 'usage-chevron'} width="12" height="12" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="m4 6 4 4 4-4" /></svg>
    </button></div>
    {open && <div className="usage-content">
      <div className="usage-heading"><strong>当前对话用量</strong><div className="usage-heading-actions"><button type="button" onClick={() => setRefresh(value => value + 1)}>刷新</button><button type="button" onClick={() => setReceiptAt(new Date().toLocaleString('zh-CN'))} disabled={!usage || Boolean(error)}>打印小票</button></div></div>
      {error ? <p role="alert">{error}</p> : !usage ? <p>读取中…</p> : <>
        {import.meta.env.VITE_STATIC_DEMO === 'true' && <p>演示数据 · 以下用量为预设示例。</p>}
        <p>输入 {tokens(usage.summary.input_tokens)} · 输出 {tokens(usage.summary.output_tokens)} Token · {usage.summary.calls} 次调用</p>
        {usage.summary.unknown_calls > 0 && <p>部分用量未知，以上仅合计已知用量。</p>}
        {usage.summary.reconciliation_calls > 0 && <p role="status">有 {usage.summary.reconciliation_calls} 次调用长时间未完成记录，请核对服务商用量后再处理；不要直接按零用量结算。</p>}
        {!usage.summary.calls && <p>当前对话暂无调用记录</p>}
        {Array.from(groups, ([id, calls]) => <details key={id}><summary>请求 {id.slice(0, 8)} · {calls.length} 次调用</summary>
          {calls.map(call => <div className="usage-call" key={call.call_id}>
            <strong>{labels[call.purpose] ?? call.purpose} · {states[call.status] ?? call.status}</strong>
            <p>{call.requested_model}</p><p>输入 {tokens(call.input_tokens)} / 输出 {tokens(call.output_tokens)} Token</p>
            <p>{call.duration_ms === null ? '耗时未知' : `${(call.duration_ms / 1000).toFixed(2)} 秒`}</p>
            {call.requires_reconciliation && <p>记录未完成，可能已产生服务商用量；调用 ID：{call.call_id}</p>}
            {call.usage_details && Object.keys(call.usage_details).length > 0 && <details><summary>用量明细（含服务商返回的缓存数据）</summary><pre>{JSON.stringify(call.usage_details, null, 2)}</pre></details>}
          </div>)}
        </details>)}
        {usage.truncated && <p>累计包含全部记录，明细仅显示最近 100 次调用。</p>}
      </>}
    </div>}
    {receiptAt && usage && <UsageReceipt usage={usage} createdAt={receiptAt} onClose={() => setReceiptAt(null)} />}
  </section>
}
