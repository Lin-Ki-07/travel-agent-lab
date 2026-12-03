import { useEffect, useRef, useState, type FormEvent } from 'react'
import { DuplicateMaterialError, listMaterials, saveMaterial, listFolders, createFolder, readMaterial, type MaterialFolder, type Material, type MaterialInput } from './materialApi'
import './MaterialLibrary.css'
import MaterialPlans from './MaterialPlans'
import type { SavedPlanSummary } from './api'

const empty: MaterialInput = { title: '', url: '', content: '', notes: '', folder_id: null }
const message = (error: unknown) => error instanceof Error ? error.message : '请求失败，请稍后重试。'
const readLabel = (item: Material) => ({ unread: '未读取', ready: '已读取', failed: '读取失败' })[item.read_status]
function source(item: Material) {
  if (!item.url) return '粘贴文本'
  try { return new URL(item.url).hostname.replace(/^www\./, '') } catch { return '链接' }
}

export default function MaterialLibrary({ hidden, onTrips, plans }: { hidden: boolean; onTrips: () => void; plans: SavedPlanSummary[] }) {
  const [folders, setFolders] = useState<MaterialFolder[]>([])
  const [folderFilter, setFolderFilter] = useState('all')
  const [folderForm, setFolderForm] = useState(false)
  const [folderName, setFolderName] = useState('')
  const [folderBusy, setFolderBusy] = useState(false)
  const [folderError, setFolderError] = useState('')
  const folderSubmitting = useRef(false)
  const [items, setItems] = useState<Material[]>([])
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [query, setQuery] = useState('')
  const [filter, setFilter] = useState('all')
  const [editor, setEditor] = useState<{ id?: string; value: MaterialInput } | null>(null)
  const [saving, setSaving] = useState(false)
  const [duplicate, setDuplicate] = useState<Material | null>(null)
  const dialog = useRef<HTMLDialogElement>(null)
  const trigger = useRef<HTMLElement | null>(null)
  const submitting = useRef(false)
  const [readingId, setReadingId] = useState<string | null>(null)
  const reading = useRef(false)
  const inFolder = (item: Material) => folderFilter === 'all' || (folderFilter === 'unfiled' ? !item.folder_id : item.folder_id === folderFilter)
  const selected = items.find(item => item.id === selectedId && inFolder(item))
  const visible = items.filter(item => inFolder(item) && (filter === 'all' || (filter === 'link' ? !!item.url : !item.url))
    && `${item.title} ${item.notes}`.toLocaleLowerCase().includes(query.toLocaleLowerCase()))

  async function load() {
    setLoading(true); setError('')
    try {
      const [result, folderResult] = await Promise.all([listMaterials(), listFolders()])
      setFolders(folderResult.folders)
      setItems(result.materials)
      setSelectedId(id => result.materials.some(item => item.id === id) ? id : result.materials[0]?.id ?? null)
    } catch (caught) { setError(message(caught)) }
    finally { setLoading(false) }
  }
  useEffect(() => {
    let active = true
    Promise.all([listMaterials(), listFolders()]).then(([result, folderResult]) => {
      if (!active) return
      setFolders(folderResult.folders)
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
    setNotice(''); setDuplicate(null); setError('')
    setEditor({ id: item?.id, value: item ? { title: item.title, url: item.url, content: item.content, notes: item.notes, folder_id: item.folder_id } : { ...empty, folder_id: folders.some(folder => folder.id === folderFilter) ? folderFilter : null } })
  }
  function closeEditor() {
    if (submitting.current) return
    dialog.current?.close(); setEditor(null); trigger.current?.focus()
  }
  async function submit(event: FormEvent) {
    event.preventDefault()
    if (!editor || submitting.current) return
    submitting.current = true; setSaving(true); setError(''); setDuplicate(null)
    try {
      const saved = await saveMaterial(editor.value, editor.id)
      setItems(current => [saved, ...current.filter(item => item.id !== saved.id)])
      setSelectedId(saved.id); setQuery(''); setFilter('all'); setFolderFilter(saved.folder_id ?? 'unfiled')
      dialog.current?.close(); setEditor(null); trigger.current?.focus()
      setNotice('资料已保存，刷新后仍可找回。')
    } catch (caught) {
      if (caught instanceof DuplicateMaterialError) setDuplicate(caught.material)
      else setError(message(caught))
    }
    finally { submitting.current = false; setSaving(false) }
  }
  async function addFolder(event: FormEvent) {
    event.preventDefault()
    if (folderSubmitting.current) return
    folderSubmitting.current = true; setFolderBusy(true); setFolderError('')
    try {
      const folder = await createFolder(folderName)
      setFolders(current => [...current, folder].sort((a, b) => a.name.localeCompare(b.name, 'zh-CN')))
      setFolderFilter(folder.id); setFolderForm(false); setFolderName(''); setNotice('文件夹已创建。')
    } catch (caught) { setFolderError(message(caught)) }
    finally { folderSubmitting.current = false; setFolderBusy(false) }
  }
  async function readSelected(item: Material) {
    if (reading.current) return
    reading.current = true; setReadingId(item.id); setError(''); setNotice('')
    try {
      const updated = await readMaterial(item.id)
      setItems(current => current.map(row => row.id === updated.id ? updated : row))
      setNotice(updated.read_status === 'ready' ? '正文已读取，尚未进行 AI 分析。' : '读取未完成，原始收藏已保留。')
    } catch (caught) { setError(message(caught)) }
    finally { reading.current = false; setReadingId(null) }
  }
  return <div className="material-library" hidden={hidden}>
    <aside className="ml-sidebar">
      <div className="ml-brand"><span>旅</span><div>Travel Agent<small>你的旅行，从这里展开</small></div></div>
      <p className="ml-label">工作空间</p>
      <nav aria-label="工作空间"><button onClick={onTrips}>我的旅程 <span>↗</span></button>
        <button className="ml-nav-active" aria-current="page">资料收藏 <span>{items.length}</span></button></nav>
      <div className="ml-folder-heading"><span>文件夹</span><button aria-label="新建文件夹" onClick={() => { setFolderForm(current => !current); setFolderError('') }}>＋</button></div>
      {folderForm && <form className="ml-folder-form" onSubmit={event => void addFolder(event)}>
        <input autoFocus aria-label="文件夹名称" placeholder="文件夹名称" maxLength={60} required value={folderName} disabled={folderBusy} onChange={event => setFolderName(event.target.value)} />
        <button disabled={folderBusy}>{folderBusy ? '创建中…' : '创建'}</button>
        {folderError && <p role="alert">{folderError}</p>}
      </form>}
      <nav className="ml-folders" aria-label="文件夹筛选">
        {[{ id: 'all', name: '全部资料' }, ...folders, { id: 'unfiled', name: '未分类' }].map(folder => <button key={folder.id} aria-pressed={folderFilter === folder.id} className={folderFilter === folder.id ? 'ml-nav-active' : ''} onClick={() => { setFolderFilter(folder.id); setQuery(''); setNotice('') }}>
          <span>{folder.name}</span><small>{items.filter(item => folder.id === 'all' || (folder.id === 'unfiled' ? !item.folder_id : item.folder_id === folder.id)).length}</small>
        </button>)}
      </nav>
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
              <span className="ml-state">{readingId === item.id ? '读取中…' : readLabel(item)}</span>
            </button>)}
            {!visible.length && <div className="ml-empty"><span>▱</span><h2>{items.length ? '没有找到匹配资料' : '下一次旅行，从一个收藏开始'}</h2><p>{items.length ? '试试其他标题或备注关键词。' : '保存一篇攻略链接，或贴下你自己的旅行清单。'}</p>{!items.length && <button className="ml-primary" onClick={() => openEditor()}>收藏第一份资料</button>}</div>}
          </div>}
          <p className="ml-count">{visible.length} / {items.length} 条资料</p>
        </main>
        <aside className="ml-details" aria-label="资料详情">
          {selected ? <><div className="ml-detail-top"><span>资料详情</span><button onClick={() => openEditor(selected)}>编辑资料</button></div>
            <div className="ml-tags"><span>{selected.url ? '链接资料' : '粘贴文本'}</span><span>{readingId === selected.id ? '读取中…' : readLabel(selected)}</span></div>
            <h2>{selected.title}</h2>
            {selected.url && <section><h3>原始链接</h3><a href={selected.url} target="_blank" rel="noopener noreferrer">{source(selected)} ↗</a></section>}
            {selected.content && <section><h3>收藏正文</h3><p className="ml-content">{selected.content}</p></section>}
            <section><h3>我的备注</h3><p className="ml-notes">{selected.notes || '还没有备注，点击编辑记下你的想法。'}</p></section>
            <MaterialPlans key={selected.id} materialId={selected.id} plans={plans} />
            {selected.read_status === 'ready' && <section><h3>已读取正文</h3><p className="ml-content">{selected.read_text}</p><small>取得文本不代表原文完整或事实已核实。</small></section>}
            <div className="ml-coming"><strong>{readLabel(selected)}</strong>
              <p>{selected.content ? '点击后读取你粘贴的正文，不调用外部服务。' : '点击后将此链接发送至 Tavily 获取网页文本，可能消耗服务额度。'}</p>
              {selected.read_error && <p role="alert">{selected.read_error}</p>}
              <button className="ml-primary" disabled={readingId !== null} onClick={() => void readSelected(selected)}>{readingId === selected.id ? '读取中…' : selected.read_status === 'failed' ? '重试读取' : selected.read_status === 'ready' ? '重新读取' : '读取资料'}</button>
            </div>
          </> : <div className="ml-detail-empty"><h2>给灵感留个位置</h2><p>选择一份资料，在这里查看正文和备注。</p></div>}
        </aside>
      </div>
    </div>
    {editor && <dialog ref={dialog} className="ml-dialog" onCancel={event => { event.preventDefault(); closeEditor() }} aria-labelledby="ml-editor-title">
      <form onSubmit={event => void submit(event)}><div className="ml-dialog-heading"><h2 id="ml-editor-title">{editor.id ? '编辑资料' : '收藏资料'}</h2><button type="button" aria-label="关闭" disabled={saving} onClick={closeEditor}>×</button></div>
        <p>先保存你的灵感，资料不会自动读取。</p>
        <label>所属文件夹<select value={editor.value.folder_id ?? ''} disabled={saving} onChange={event => setEditor({ ...editor, value: { ...editor.value, folder_id: event.target.value || null } })}>
          <option value="">未分类</option>{folders.map(folder => <option key={folder.id} value={folder.id}>{folder.name}</option>)}
        </select></label>
        {(['title', 'url', 'content', 'notes'] as const).map(field => <label key={field}>{({ title: '标题', url: '原始链接', content: '粘贴正文', notes: '我的备注' })[field]}
          {field === 'content' || field === 'notes' ? <textarea rows={field === 'content' ? 6 : 3} value={editor.value[field]} maxLength={field === 'content' ? 100000 : 10000} disabled={saving} onChange={event => setEditor({ ...editor, value: { ...editor.value, [field]: event.target.value } })} />
            : <input autoFocus={field === 'title'} required={field === 'title'} type={field === 'url' ? 'url' : 'text'} maxLength={field === 'title' ? 200 : 4096} value={editor.value[field]} disabled={saving} onChange={event => setEditor({ ...editor, value: { ...editor.value, [field]: event.target.value } })} />}</label>)}
        <small>链接和正文至少填写一项。</small>{error && <p className="ml-error" role="alert">{error}</p>}
        {duplicate && <div role="alert" className="ml-error">该链接已收藏。<button type="button" onClick={() => {
          setItems(current => {
            const result = current.some(item => item.id === duplicate.id) ? current.map(item => item.id === duplicate.id ? duplicate : item) : [...current, duplicate]
            return result.sort((a, b) => b.updated_at.localeCompare(a.updated_at) || a.id.localeCompare(b.id))
          })
          setSelectedId(duplicate.id); setQuery(''); setFilter('all'); setFolderFilter('all')
          dialog.current?.close(); setEditor(null); setDuplicate(null); setNotice('已打开原有收藏，未修改资料。')
          trigger.current?.focus()
        }}>查看已有资料</button></div>}
        <div className="ml-dialog-actions"><button type="button" disabled={saving} onClick={closeEditor}>取消</button><button className="ml-primary" disabled={saving}>{saving ? '保存中…' : '保存资料'}</button></div>
      </form>
    </dialog>}
  </div>
}
