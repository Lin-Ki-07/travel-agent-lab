import { useEffect, useRef, useState } from 'react'
import { getPlanMaterials, analyzePlanMaterials, supplementPlanMaterials, draftMaterialPlan } from './materialApi'
import type { Material, MaterialAnalysisResult, MaterialSupplementResult, MaterialDraft } from './materialApi'
import type { Itinerary } from './types'
import './PlanMaterials.css'
import MaterialPlaces from './MaterialPlaces'
import MaterialCitations from './MaterialCitations'
import { savePlan } from './api'

const reasons: Record<string, string> = {
  unread: '未读取，请先在资料库读取', read_failed: '读取失败，请先重试读取',
  empty_read_text: '读取正文为空', unknown_read_status: '读取状态未知',
  irrelevant: '正文与本次旅行无关', relevance_uncertain: '正文不足以判断相关性',
  relevance_failed: '判断失败，可重试', invalid_relevance_output: '返回的引用未通过校验',
  relevance_input_too_long: '资料过长，本次未判断', relevance_call_limit: '达到本次上限，尚未判断',
  relevance_output_too_long: '返回内容过长，本次未采用',
  pair_failed: '关系判断失败，可重试', invalid_pair_output: '关系引用未通过校验',
  pair_input_too_long: '正文过长，本对未判断', pair_output_too_long: '关系响应过长，本对未采用',
  pair_call_limit: '达到关系判断上限，本对未判断',
  pair_not_run_after_failure: '前一对调用失败，本对未判断', pair_not_assessed: '本对尚未判断',
  coverage_failed: '覆盖判断失败，可重试', coverage_call_limit: '本次未启用覆盖判断',
  coverage_input_too_long: '相关片段过长，覆盖待判断', coverage_output_too_long: '覆盖响应过长，尚未采用',
  invalid_coverage_output: '覆盖依据未通过校验', no_coverage_evidence: '本次没有可用相关片段',
}
const gapLabels: Record<string, string> = {
  insufficient_materials: '有效独立资料少于3条，需补充一般资料',
  relation_unresolved: '资料关系待判断，不能确认数量达标', relation_conflict: '资料关系冲突，需先核实',
  retrieval_incomplete: '部分资料未完成相关性判断或尚未读取', coverage_unresolved: '需求覆盖待判断',
  need_missing: '本次资料缺少需求依据', need_uncertain: '需求依据尚不明确',
  key_fact: '预约、开放时间或票价等关键事实需查官方来源', conflict: '资料信息相互冲突，需核实',
  place_ambiguity: '地点含糊或同名，需核对真实地点',
}

function DraftPreview({ draft, onSaved }: { draft: MaterialDraft; onSaved: () => Promise<void> }) {
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(false)
  const [error, setError] = useState('')
  async function saveDraft() {
    if (saving || saved) return
    setSaving(true)
    setError('')
    try {
      await savePlan(draft.plan_id)
      setSaved(true)
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : '保存草案失败')
      return
    } finally {
      setSaving(false)
    }
    await onSaved().catch(() => setError('列表暂未更新，刷新页面后可重新打开。'))
  }
  return <section aria-label="资料规划草案">
    <h4>行程草案</h4>
    <button type="button" disabled={saving || saved} onClick={saveDraft}>
      {saved ? '已保存为新旅程' : saving ? '正在保存草案…' : '保存为新旅程'}
    </button>
    {error && <p role="alert">{error}</p>}
    <p>预约、开放时间和票价须以官方核实为准。相关安排暂作备选。</p>
    {draft.itinerary.daily_plans.map((day, index) => <div key={day.plan_date}>
      <h5>{day.plan_date}</h5>
      <ul>{day.activities.map((activity, position) => <li key={position}>
        {activity.start_time.slice(0, 5)}–{activity.end_time.slice(0, 5)} · {draft.itinerary.places.find(p => p.place_id === activity.place_id)?.name} · {activity.description}
        <MaterialCitations ids={draft.citations[index][position]} sources={draft.sources} />
      </li>)}</ul>
    </div>)}
  </section>
}

export default function PlanMaterials({ planId, trip, onSaved }: {
  planId: string; trip: Itinerary['request']; onSaved: () => Promise<void>
}) {
  const [items, setItems] = useState<Material[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [revision, setRevision] = useState(0)
  const [retrieving, setRetrieving] = useState(false)
  const [retrievalError, setRetrievalError] = useState('')
  const [result, setResult] = useState<MaterialAnalysisResult | null>(null)
  const [supplement, setSupplement] = useState<MaterialSupplementResult | null>(null)
  const [searching, setSearching] = useState(false)
  const [searchError, setSearchError] = useState('')
  const [draft, setDraft] = useState<MaterialDraft | null>(null)
  const [drafting, setDrafting] = useState(false)
  const [draftError, setDraftError] = useState('')
  const searchSubmitting = useRef(false)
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
    setSupplement(null); setSearchError(''); setSearching(false); searchSubmitting.current = false
    setDraft(null); setDraftError(''); setDrafting(false)
  }
  async function retrieve() {
    if (submitting.current) return
    submitting.current = true
    const current = ++sequence.current
    setRetrieving(true); setRetrievalError(''); setResult(null)
    setSupplement(null); setSearchError(''); setSearching(false); searchSubmitting.current = false
    setDraft(null); setDraftError(''); setDrafting(false)
    try {
      const response = await analyzePlanMaterials(planId, {
        destination: trip.destination, start_date: trip.start_date, days: String(trip.days),
        travelers: String(trip.travelers), budget_cny: trip.budget_cny == null ? '' : String(trip.budget_cny),
        preferences: trip.preferences.join(','),
      })
      if (sequence.current === current) setResult(response)
    } catch (caught) {
      if (sequence.current === current) setRetrievalError(caught instanceof Error ? caught.message : '分析失败，请重试')
    } finally {
      if (sequence.current === current) { submitting.current = false; setRetrieving(false) }
    }
  }
  async function searchGaps() {
    if (!result || searchSubmitting.current || supplement) return
    searchSubmitting.current = true
    const current = sequence.current
    setSearching(true); setSearchError('')
    try {
      const response = await supplementPlanMaterials(result.analysis_id)
      if (sequence.current === current) setSupplement(response)
    } catch (caught) {
      if (sequence.current === current) setSearchError(caught instanceof Error ? caught.message : '补搜失败')
    } finally {
      if (sequence.current === current) { setSearching(false); searchSubmitting.current = false }
    }
  }
  const title = (id: string) => items.find(material => material.id === id)?.title ?? '资料'
  async function generateDraft() {
    if (!result || drafting) return
    const current = sequence.current
    setDraftError('')
    setDrafting(true)
    try {
      const response = await draftMaterialPlan(result.analysis_id)
      if (sequence.current === current) setDraft(response)
    } catch (caught) {
      if (sequence.current === current) setDraftError(caught instanceof Error ? caught.message : '草案生成失败')
    } finally {
      if (sequence.current === current) setDrafting(false)
    }
  }
  const retrieval = result?.retrieval
  return <section className="plan-materials" aria-label="旅程关联资料">
    <header><h3>关联资料</h3><button type="button" disabled={loading} onClick={refresh}>刷新资料</button></header>
    <p className="muted">请到资料库管理关联或读取资料。</p>
    <button type="button" disabled={loading || !!error || retrieving || searching} onClick={retrieve}>
      {retrieving ? '正在分析…' : '分析关联资料'}
    </button>
    <p className="muted">点击后调用模型，可能产生费用；每次最多判断3份已读取资料、3对关系及1次需求覆盖，长文可能跳过。分析不修改行程。</p>
    {retrievalError && <p role="alert">{retrievalError}</p>}
    {result && retrieval && <div aria-label="资料分析结果" aria-live="polite">
      <h4>{result.count.independent_count == null ? '独立资料数量待判断' : `本次采用资料去重后：${result.count.independent_count} 条`}</h4>
      {result.count.reason === 'relation_conflict' ? <p>同篇与不同信息的判断相互冲突，暂不确认数量。</p> :
        result.count.reason === 'relation_unresolved' && <p>部分资料关系尚未确认，暂不确认数量。</p>}
      <p className="muted">数量仅针对本次取得相关片段的资料；未判断的资料不计入，多个片段不重复计数。达到3条仍需检查需求缺口和关键事实。</p>
      {result.gaps && <div aria-label="资料缺口">
        <h4>待补充与核实</h4>
        {result.gaps.length ? <ul>{result.gaps.map((gap, index) => <li key={index}>
          {gapLabels[gap.kind] ?? '待进一步核实'}{gap.need ? `：${gap.need}` : ''}
          {gap.evidence.map((evidence, i) => <blockquote className="plan-material-text" key={i}>
            {title(evidence.material_id)}：{evidence.quote}
          </blockquote>)}
        </li>)}</ul> : <p>本次未识别出上述缺口，仍不代表资料完整或事实已核实。</p>}
        {result.coverage.reason && <p>{reasons[result.coverage.reason] ?? '覆盖尚未完成判断'}</p>}
        <p className="muted">缺口基于本次采用片段；补搜结果仍需核实。</p>
        {result.gaps.some(gap => ['insufficient_materials', 'relation_unresolved', 'relation_conflict', 'need_missing', 'need_uncertain', 'key_fact', 'conflict'].includes(gap.kind)) && <>
          <button type="button" disabled={searching || !!supplement} onClick={searchGaps}>
            {searching ? '正在补搜…' : supplement ? '本次补搜已结束' : '按缺口补搜'}
          </button>
          <p className="muted">点击后最多搜索3次，可能消耗Tavily额度；优先查关键事实，不重新调用分析模型。同次分析不重复搜索，重试请重新分析。</p>
        </>}
        {searchError && <p role="alert">{searchError}</p>}
        {supplement && <div aria-label="缺口补搜结果">
          <h4>补搜候选资料</h4>
          <p>搜索摘要尚未核实，不计入有效独立资料数；原缺口仍保留，未修改行程。</p>
          {supplement.queries.length === 0 && <p>本次没有可执行的补搜查询，请先处理待判断项。</p>}
          {supplement.queries.map((query, index) => <div key={index}>
            <h4>{query.query}</h4>
            <p>{query.strategy === 'official_priority' ? '优先寻找官方资料，需核对来源身份' : '优先寻找旅行体验资料'}</p>
            {query.status === 'failed' && <p>搜索失败，保留已有资料和缺口；关键事实仍待核实。</p>}
            {query.status === 'empty' && <p>未找到可引用结果，需补充资料或重新分析后重试。</p>}
            {query.status === 'not_run' && <p>{query.reason === 'search_limit' ? '达到本次搜索上限，尚未查询。' : '前次搜索失败，本项未执行。'}</p>}
            {query.results.map(candidate => <div key={candidate.url}>
              <a href={candidate.url} target="_blank" rel="noopener noreferrer">{candidate.title}</a>
              <blockquote className="plan-material-text">{candidate.text}</blockquote>
            </div>)}
          </div>)}
        </div>}
        {result.coverage.requirements.length > 0 && <details><summary>查看逐项需求依据</summary>
          {result.coverage.requirements.map((need, index) => <div key={index}>
            <h4>{need.need}：{{ supported: '有相关依据', missing: '缺少依据', uncertain: '待判断' }[need.status]}</h4>
            {need.evidence.map((evidence, i) => <blockquote className="plan-material-text" key={i}>
              {title(evidence.material_id)}：{evidence.quote}
            </blockquote>)}
          </div>)}
        </details>}
      </div>}
      <h4>本次相关片段</h4>
      <p className="muted">仅供参考，尚未用于行程；相关不代表事实准确或仍有效。</p>
      {retrieval.snippets.length ? retrieval.snippets.map((snippet, index) => <div key={`${snippet.material_id}:${index}`}>
        <strong>{snippet.title}</strong>
        <blockquote className="plan-material-text">{snippet.text}</blockquote>
        {/^https?:\/\//i.test(snippet.source_url) && <a href={snippet.source_url} target="_blank" rel="noopener noreferrer">查看原始来源</a>}
      </div>) : <p>本次未取得可用相关片段。</p>}
      {(retrieval.snippets.length > 0 || trip.preferences.length > 0) &&
        <MaterialPlaces key={result.analysis_id} analysisId={result.analysis_id} city={trip.destination} preferences={trip.preferences} />}
      <button type="button" disabled={drafting || searching} onClick={generateDraft}>
        {drafting ? '正在生成草案…' : '用本次资料生成草案'}
      </button>
      <p className="muted">先确认规划地点。生成会调用模型，可能产生费用。草案在当前页面预览。</p>
      {draftError && <p role="alert">{draftError}</p>}
      {draft && <DraftPreview key={draft.plan_id} draft={draft} onSaved={onSaved} />}
      {retrieval.excluded.length > 0 && <><h4>未采用资料</h4><ul>{retrieval.excluded.map(item => <li key={item.material_id}>
        {title(item.material_id)}：{reasons[item.reason] ?? '本次未采用，请刷新后重试'}
      </li>)}</ul></>}
      {result.count.relations.groups.filter(group => group.status === 'conflict').map(group => <p key={group.material_ids.join(':')}>
        关系冲突：{group.material_ids.map(title).join('、')}
      </p>)}
      {result.pair_batch.pairs.length > 0 && <details>
        <summary>查看资料关系与原文依据</summary>
        <p className="muted">模型关系判断仅供参考，原文引用校验不代表判断正确或来源作者独立。</p>
        {result.pair_batch.pairs.map(pair => <div key={`${pair.left_id}:${pair.right_id}`}>
          <h4>{title(pair.left_id)} / {title(pair.right_id)}</h4>
          <p>{pair.result.assessment ? {
            same_article: '判为同篇资料', distinct_information: '判为不同体验或信息', uncertain: '关系待判断',
          }[pair.result.assessment.status] : (reasons[pair.result.reason ?? ''] ?? '关系尚未判断')}</p>
          {pair.result.assessment && [
            { id: pair.left_id, quotes: pair.result.assessment.left_quotes },
            { id: pair.right_id, quotes: pair.result.assessment.right_quotes },
          ].filter(side => side.quotes.length > 0).map(side => <div key={side.id}>
            <strong>{title(side.id)}</strong>
            {side.quotes.map((quote, index) => <blockquote className="plan-material-text" key={index}>{quote}</blockquote>)}
          </div>)}
        </div>)}
      </details>}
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
