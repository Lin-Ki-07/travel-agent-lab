import { useEffect, useRef, useState } from 'react'
import { getPlanMaterials, analyzePlanMaterials } from './materialApi'
import type { Material, MaterialAnalysisResult } from './materialApi'
import type { Itinerary } from './types'
import './PlanMaterials.css'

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

export default function PlanMaterials({ planId, trip }: { planId: string; trip: Itinerary['request'] }) {
  const [items, setItems] = useState<Material[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [revision, setRevision] = useState(0)
  const [retrieving, setRetrieving] = useState(false)
  const [retrievalError, setRetrievalError] = useState('')
  const [result, setResult] = useState<MaterialAnalysisResult | null>(null)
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
  const title = (id: string) => items.find(material => material.id === id)?.title ?? '资料'
  const retrieval = result?.retrieval
  return <section className="plan-materials" aria-label="旅程关联资料">
    <header><h3>关联资料</h3><button type="button" disabled={loading} onClick={refresh}>刷新资料</button></header>
    <p className="muted">资料尚未用于生成行程。请到资料库管理关联或读取资料。</p>
    <button type="button" disabled={loading || !!error || !items.length || retrieving} onClick={retrieve}>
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
        <p className="muted">缺口基于本次采用片段，尚未执行补搜或地点核对。</p>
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
