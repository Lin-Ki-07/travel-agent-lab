import { useEffect, useState } from 'react'
import { getPlanMaterials } from './materialApi'
import type { Material } from './materialApi'
import './PlanMaterials.css'

export default function PlanMaterials({ planId }: { planId: string }) {
  const [items, setItems] = useState<Material[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [revision, setRevision] = useState(0)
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
    setLoading(true); setError(''); setRevision(value => value + 1)
  }
  return <section className="plan-materials" aria-label="旅程关联资料">
    <header><h3>关联资料</h3><button type="button" disabled={loading} onClick={refresh}>刷新资料</button></header>
    <p className="muted">仅展示当前收藏，尚未用于生成行程。请到资料库管理关联或读取资料。</p>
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
