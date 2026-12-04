import { useState } from 'react'
import { chooseMaterialPlace, lookupMaterialPlace, type MaterialPoi, type PlaceLookup } from './materialApi'

interface Row extends PlaceLookup { keyword: string; choice: MaterialPoi | null }

export default function MaterialPlaces({ analysisId, city, preferences }: {
  analysisId: string; city: string; preferences: string[]
}) {
  const [keyword, setKeyword] = useState('')
  const [rows, setRows] = useState<Row[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function act(operation: () => Promise<void>) {
    setBusy(true)
    setError('')
    try { await operation() }
    catch (e) { setError(e instanceof Error ? e.message : '地点核对失败') }
    finally { setBusy(false) }
  }
  const name = keyword.trim()
  function lookup() {
    void act(async () => {
      const result = await lookupMaterialPlace(analysisId, name)
      setRows(previous => [...previous, { ...result, keyword: name, choice: null }])
      setKeyword('')
    })
  }
  function choose(row: Row, id: string | null) {
    void act(async () => {
      const { place } = await chooseMaterialPlace(analysisId, row.keyword, id)
      setRows(previous => previous.map(r => r.keyword === row.keyword ? { ...r, choice: place } : r))
    })
  }
  return <section aria-label="地点核对">
    <h4>核对资料中的地点</h4>
    <p>从相关片段或旅行偏好中输入地名原文。每次点击在{city}查询一次高德，每次分析最多查三个地名。</p>
    {preferences.length > 0 && <p>旅行偏好：{preferences.join('、')}</p>}
    <label>地名原文 <input maxLength={64} value={keyword} onChange={e => setKeyword(e.target.value)} /></label>
    <button type="button" disabled={busy || !name || rows.length >= 3 || rows.some(r => r.keyword === name)} onClick={lookup}>查询高德候选</button>
    {error && <p role="alert">{error}</p>}
    {rows.map(row => <div key={row.keyword}>
      <strong>{row.keyword}</strong>
      {row.choice ? <p>已确认：{row.choice.name}（{row.choice.address || row.choice.place_id}）
        <button type="button" disabled={busy} onClick={() => choose(row, null)}>撤销确认</button></p> :
        <><p>{row.status === 'failed' ? '高德查询失败，地点待确认。' : row.status === 'no_match' ?
          '未找到匹配地点，请补充地名或地址。' : '请对照原文确认地点。都不符合时可保留待确认。'}</p>
          {row.candidates.map(p => <p key={p.place_id}>{p.name} · {p.address || '地址未提供'} · {p.longitude}, {p.latitude}
            <button type="button" disabled={busy} onClick={() => choose(row, p.place_id)}>确认此地点</button></p>)}</>}
    </div>)}
  </section>
}
