import { useEffect, useRef, useState } from 'react'
import { getMaterialPlans, setMaterialPlan } from './materialApi'
import type { SavedPlanSummary } from './api'

export default function MaterialPlans({ materialId, plans }: { materialId: string; plans: SavedPlanSummary[] }) {
  const [linked, setLinked] = useState<string[]>([])
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [loaded, setLoaded] = useState(false)
  const [revision, setRevision] = useState(0)
  const lock = useRef(false)
  useEffect(() => {
    let active = true
    getMaterialPlans(materialId).then(result => {
      if (active) { setLinked(result.plans.map(plan => plan.plan_id)); setLoaded(true); setError('') }
    })
      .catch(() => { if (active) { setLoaded(false); setError('读取关联旅程失败，请重试。') } })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [materialId, revision])
  async function toggle(planId: string, checked: boolean) {
    if (lock.current || !loaded) return
    lock.current = true; setBusy(true); setError('')
    try {
      const result = await setMaterialPlan(materialId, planId, checked)
      setLinked(result.plans.map(plan => plan.plan_id))
    } catch (caught) {
      setLoaded(false)
      setError(caught instanceof Error ? caught.message : '保存关联失败')
    }
    finally { lock.current = false; setBusy(false) }
  }
  return <section className="ml-plan-links"><h3>关联旅程</h3>
    {loading ? <p role="status">正在读取关联…</p> : loaded && <>
      {plans.map(plan => <label key={plan.plan_id}><input type="checkbox" disabled={busy} checked={linked.includes(plan.plan_id)} onChange={event => void toggle(plan.plan_id, event.target.checked)} />
        <span>{plan.destination}<small>{plan.start_date} · {plan.days} 天</small></span></label>)}
      {!plans.length && <p>先在“我的旅程”中保存一份行程，再来关联资料。</p>}
      <small>关联不会自动读取或改动行程；取消关联会保留原资料。资料优先规划尚未接入。</small>
    </>}{error && <div role="alert" className="ml-error">{error} <button disabled={loading || busy} onClick={() => { setLoading(true); setError(''); setRevision(current => current + 1) }}>重试读取</button></div>}
  </section>
}
