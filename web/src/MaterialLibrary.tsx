import { useEffect, useRef, useState, type FormEvent } from 'react'
import { listMaterials, saveMaterial, type Material, type MaterialInput } from './materialApi'
import './MaterialLibrary.css'

const empty: MaterialInput = { title: '', url: '', content: '', notes: '' }
const message = (error: unknown) => error instanceof Error ? error.message : '请求失败，请稍后重试。'
function source(item: Material) {
  if (!item.url) return '粘贴文本'
  try { return new URL(item.url).hostname.replace(/^www\./, '') } catch { return '链接' }
}

export default function MaterialLibrary({ hidden, onTrips }: { hidden: boolean; onTrips: () => void }) {
  const [items, setItems] = useState<Material[]>([])
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [query, setQuery] = useState('')
  const [filter, setFilter] = useState('all')
  const [editor, setEditor] = useState<{ id?: string; value: MaterialInput } | null>(null)
  const [saving, setSaving] = useState(false)
  const dialog = useRef<HTMLDialogElement>(null)
  const trigger = useRef<HTMLElement | null>(null)
  const submitting = useRef(false)
  const selected = items.find(item => item.id === selectedId)
  const visible = items.filter(item => (filter === 'all' || (filter === 'link' ? !!item.url : !item.url))
    && `${item.title} ${item.notes}`.toLocaleLowerCase().includes(query.toLocaleLowerCase()))

  async function load() {
    setLoading(true); setError('')
    try {
      const result = await listMaterials()
      setItems(result.materials)
      setSelectedId(id => result.materials.some(item => item.id === id) ? id : result.materials[0]?.id ?? null)
    } catch (caught) { setError(message(caught)) }
    finally { setLoading(false) }
  }
  useEffect(() => {
    let active = true
    listMaterials().then(result => {
      if (!active) return
      setItems(result.materials); setSelectedId(result.materials[0]?.id ?? null)
    }).catch(caught => { if (active) setError(message(caught)) })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [])
  useEffect(() => {
    if (editor && !dialog.current?.open) dialog.current?.showModal()
  }, [editor])
  function openEditor(item?: Material) {
    trigger.current = document.activeElement as HTMLElement
    setNotice('')
    setEditor({ id: item?.id, value: item ? { title: item.title, url: item.url, content: item.content, notes: item.notes } : { ...empty } })
  }
  function closeEditor() {
    if (submitting.current) return
    dialog.current?.close(); setEditor(null); trigger.current?.focus()
  }
  async function submit(event: FormEvent) {
    event.preventDefault()
    if (!editor || submitting.current) return
    submitting.current = true; setSaving(true); setError('')
    try {
      const saved = await saveMaterial(editor.value, editor.id)
      setItems(current => [saved, ...current.filter(item => item.id !== saved.id)])
      setSelectedId(saved.id); setQuery(''); setFilter('all')
      dialog.current?.close(); setEditor(null); trigger.current?.focus()
      setNotice('资料已保存，刷新后仍可找回。')
    } catch (caught) { setError(message(caught)) }
    finally { submitting.current = false; setSaving(false) }
  }
  return <div className="material-library" hidden={hidden}>
    <aside className="ml-sidebar">
      <div className="ml-brand"><span>旅</span><div>Travel Agent<small>你的旅行，从这里展开</small></div></div>
      <p className="ml-label">工作空间</p>
      <nav aria-label="工作空间"><button onClick={onTrips}>我的旅程 <span>↗</span></button>
        <button className="ml-nav-active" aria-current="page">资料收藏 <span>{items.length}</span></button></nav>
      <div className="ml-sidebar-note"><strong>先收藏，再慢慢出发</strong><p>把偶然心动的地方，<br />留给下一次旅行。</p></div>
      <footer>本地私人资料库</footer>
    </aside>
    <div className="ml-body">
      <header className="ml-header"><strong>资料收藏</strong><span>保存在本机</span><button className="ml-primary" onClick={() => openEditor()}>＋ 收藏资料</button></header>
      <div className="ml-columns">
        <main className="ml-main">
          <h1>把心动，留给下一站。</h1><p className="ml-subtitle">收藏攻略、记下灵感，为下一次旅行慢慢准备。</p>
          <label className="ml-search"><span aria-hidden="true">⌕</span><input aria-label="搜索标题或备注" placeholder="搜索标题或备注" value={query} onChange={event => setQuery(event.target.value)} /></label>
          <div className="ml-toolbar"><div role="group" aria-label="资料类型">{[['all', '全部资料'], ['link', '链接'], ['text', '文本']].map(([key, label]) => <button key={key} aria-pressed={filter === key} className={filter === key ? 'active' : ''} onClick={() => setFilter(key)}>{label}</button>)}</div><span>最近修改 ↓</span></div>
          {error && !editor && <div className="ml-error" role="alert">{error} <button onClick={() => void load()}>重试</button></div>}
          {notice && <p className="ml-success" role="status">{notice}</p>}
          {loading ? <p role="status">正在读取收藏…</p> : <div className="ml-list">
            {visible.map((item, index) => <button key={item.id} className={`ml-card ${selectedId === item.id ? 'selected' : ''}`} onClick={() => setSelectedId(item.id)} aria-pressed={selectedId === item.id}>
              <span className={`ml-cover cover-${index % 4}`}><b>{item.title.slice(0, 2)}</b><small>{item.url ? 'LINK' : 'NOTE'}</small></span>
              <span className="ml-card-copy"><small>{source(item)} · {new Date(item.updated_at).toLocaleDateString('zh-CN')}</small><strong>{item.title}</strong><span>{item.notes || item.content || item.url}</span></span>
              <span className="ml-state">未读取</span>
            </button>)}
            {!visible.length && <div className="ml-empty"><span>▱</span><h2>{items.length ? '没有找到匹配资料' : '下一次旅行，从一个收藏开始'}</h2><p>{items.length ? '试试其他标题或备注关键词。' : '保存一篇攻略链接，或贴下你自己的旅行清单。'}</p>{!items.length && <button className="ml-primary" onClick={() => openEditor()}>收藏第一份资料</button>}</div>}
          </div>}
          <p className="ml-count">{visible.length} / {items.length} 条资料</p>
        </main>
        <aside className="ml-details" aria-label="资料详情">
          {selected ? <><div className="ml-detail-top"><span>资料详情</span><button onClick={() => openEditor(selected)}>编辑资料</button></div>
            <div className="ml-tags"><span>{selected.url ? '链接资料' : '粘贴文本'}</span><span>未读取</span></div>
            <h2>{selected.title}</h2>
            {selected.url && <section><h3>原始链接</h3><a href={selected.url} target="_blank" rel="noopener noreferrer">{source(selected)} ↗</a></section>}
            {selected.content && <section><h3>收藏正文</h3><p className="ml-content">{selected.content}</p></section>}
            <section><h3>我的备注</h3><p className="ml-notes">{selected.notes || '还没有备注，点击编辑记下你的想法。'}</p></section>
            <div className="ml-coming"><strong>已收藏，尚未读取</strong><p>本步仅保存原始资料。读取与旅程关联将在后续接入，当前不会自动访问链接或分析正文。</p></div>
          </> : <div className="ml-detail-empty"><h2>给灵感留个位置</h2><p>选择一份资料，在这里查看正文和备注。</p></div>}
        </aside>
      </div>
    </div>
    {editor && <dialog ref={dialog} className="ml-dialog" onCancel={event => { event.preventDefault(); closeEditor() }} aria-labelledby="ml-editor-title">
      <form onSubmit={event => void submit(event)}><div className="ml-dialog-heading"><h2 id="ml-editor-title">{editor.id ? '编辑资料' : '收藏资料'}</h2><button type="button" aria-label="关闭" disabled={saving} onClick={closeEditor}>×</button></div>
        <p>先保存你的灵感，资料不会自动读取。</p>
        {(['title', 'url', 'content', 'notes'] as const).map(field => <label key={field}>{({ title: '标题', url: '原始链接', content: '粘贴正文', notes: '我的备注' })[field]}
          {field === 'content' || field === 'notes' ? <textarea rows={field === 'content' ? 6 : 3} value={editor.value[field]} maxLength={field === 'content' ? 100000 : 10000} disabled={saving} onChange={event => setEditor({ ...editor, value: { ...editor.value, [field]: event.target.value } })} />
            : <input autoFocus={field === 'title'} required={field === 'title'} type={field === 'url' ? 'url' : 'text'} maxLength={field === 'title' ? 200 : 4096} value={editor.value[field]} disabled={saving} onChange={event => setEditor({ ...editor, value: { ...editor.value, [field]: event.target.value } })} />}</label>)}
        <small>链接和正文至少填写一项。</small>{error && <p className="ml-error" role="alert">{error}</p>}
        <div className="ml-dialog-actions"><button type="button" disabled={saving} onClick={closeEditor}>取消</button><button className="ml-primary" disabled={saving}>{saving ? '保存中…' : '保存资料'}</button></div>
      </form>
    </dialog>}
  </div>
}
