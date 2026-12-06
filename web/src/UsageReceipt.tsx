import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'

interface ReceiptCall {
  call_id: string
  purpose: string
  requested_model: string
  input_tokens: number | null
  output_tokens: number | null
  status: string
}

interface ReceiptUsage {
  summary: { calls: number; input_tokens: number; output_tokens: number; unknown_calls: number; reconciliation_calls: number }
  calls: ReceiptCall[]
  truncated: boolean
}

const purposeLabels: Record<string, string> = {
  planning: '行程生成', requirement_parse: '需求解析', conversation: '旅行问答',
  travel_tool_reasoning: '资料查询', edit_description: '替换描述',
}

export default function UsageReceipt({ usage, createdAt, onClose }: { usage: ReceiptUsage; createdAt: string; onClose: () => void }) {
  const [printed, setPrinted] = useState(false)
  const [paperHeight, setPaperHeight] = useState(0)
  const closeButton = useRef<HTMLButtonElement>(null)
  const paper = useRef<HTMLDivElement>(null)

  useLayoutEffect(() => {
    if (!paper.current) return
    setPaperHeight(paper.current.scrollHeight)
  }, [usage])

  useEffect(() => {
    closeButton.current?.focus()
    function onKeyDown(event: KeyboardEvent) { if (event.key === 'Escape') onClose() }
    document.addEventListener('keydown', onKeyDown)
    return () => document.removeEventListener('keydown', onKeyDown)
  }, [onClose])

  const summary = usage.summary
  const displayed = usage.calls.slice(0, 8)
  return createPortal(<div className="receipt-overlay" role="presentation" onMouseDown={event => {
    if (event.target === event.currentTarget) onClose()
  }}>
    <div className="receipt-dialog" role="dialog" aria-modal="true" aria-label="当前对话 Token 小票">
      <div className="receipt-actions">
        <strong>当前对话 · Token 小票</strong>
        <button ref={closeButton} type="button" onClick={onClose} aria-label="关闭小票">×</button>
      </div>
      <div className="receipt-printer" aria-hidden="true"><div className="receipt-printer-light" /><div className="receipt-printer-slot" /></div>
      <div className={paperHeight ? 'receipt-feed-window is-feeding' : 'receipt-feed-window'} style={{ '--paper-height': `${paperHeight}px` } as React.CSSProperties}>
      <div ref={paper} className={printed ? 'receipt-paper is-printed' : 'receipt-paper'}>
        <div className="receipt-paper-inner">
          <div className="receipt-mark">✦ TRAVEL AGENT LAB ✦</div>
          <h2>本次对话用量</h2>
          {import.meta.env.VITE_STATIC_DEMO === 'true' && <p className="receipt-note">演示数据 · 预设用量示例</p>}
          <p className="receipt-date">{createdAt}</p>
          <div className="receipt-rule" />
          <div className="receipt-row"><span>模型调用</span><strong>{summary.calls} 次</strong></div>
          <div className="receipt-row"><span>输入 Token</span><strong>{summary.input_tokens.toLocaleString()}</strong></div>
          <div className="receipt-row"><span>输出 Token</span><strong>{summary.output_tokens.toLocaleString()}</strong></div>
          <div className="receipt-rule" />
          <div className="receipt-row receipt-total"><span>已知用量合计</span><strong>{(summary.input_tokens + summary.output_tokens).toLocaleString()}</strong></div>
          {summary.unknown_calls > 0 && <p className="receipt-note">有 {summary.unknown_calls} 次调用的用量未知，合计仅包含已知 Token。</p>}
          {summary.reconciliation_calls > 0 && <p className="receipt-note">有 {summary.reconciliation_calls} 次调用记录未完成，需核对服务商用量。</p>}
          <div className="receipt-rule" />
          <div className="receipt-items-title">最近调用</div>
          {displayed.length ? displayed.map(call => <div className="receipt-item" key={call.call_id}>
            <span>{purposeLabels[call.purpose] ?? call.purpose} · {call.requested_model}</span>
            <span>{call.input_tokens === null || call.output_tokens === null ? '用量未知' : `${(call.input_tokens + call.output_tokens).toLocaleString()} Token`}</span>
          </div>) : <p className="receipt-note">当前对话暂无模型调用。</p>}
          {(usage.truncated || usage.calls.length > displayed.length) && <p className="receipt-note">仅列出最近 {displayed.length} 次；上方累计包含全部调用。</p>}
          <div className="receipt-rule" />
          <p className="receipt-footer">谢谢你的每一次旅行灵感 ✦</p>
          <p className="receipt-note">这是用量记录，不是付款凭证。费用与积分尚未计算。</p>
        </div>
      </div>
      </div>
      <div className="receipt-dialog-footer"><button type="button" onClick={() => { setPrinted(true); window.print() }}>打印小票</button></div>
    </div>
  </div>, document.body)
}
