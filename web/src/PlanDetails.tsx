import type { CreatePlanResponse, EditDayRequest } from './api'
import ItineraryView from './ItineraryView'
import EvidenceView from './EvidenceView'
import PlanMaterials from './PlanMaterials'

export interface PlanDetailsProps {
  plan: CreatePlanResponse
  notice: { kind: 'success' | 'error'; text: string } | null
  isSaved: boolean
  saving: boolean
  savingEdit: boolean
  selectedDayIndex: number
  onDayIndexChange: (index: number) => void
  completingRoutes: boolean
  onCompleteRoutes: () => void
  replanningRoutes: boolean
  onReplanRoutes: () => void
  onSave: () => void
  onEditDay: (dayNumber: number, body: EditDayRequest) => Promise<void>
}

export default function PlanDetails({ plan, notice, isSaved, saving, savingEdit, onSave, onEditDay, completingRoutes, onCompleteRoutes, replanningRoutes, onReplanRoutes, selectedDayIndex, onDayIndexChange }: PlanDetailsProps) {
  return (
    <div className="plan-details">
            <header className="trip-details-header">
              <div className="trip-details-title-row">
              <h2>{plan.itinerary.request.destination} · 旅行计划</h2>
              <button className="trip-save-button" type="button" onClick={onSave} disabled={saving || isSaved}>
                {isSaved ? '已保存' : saving ? '保存中…' : '保存当前行程'}
              </button>
              </div>
              <p className="muted">{plan.itinerary.request.start_date} · {plan.itinerary.request.days} 天 · {plan.itinerary.request.travelers} 人</p>
              {!isSaved && <p className="muted">未保存，刷新页面后无法重新打开</p>}
            </header>
            {notice && (
              <div
                className={notice.kind === 'error' ? 'banner banner-error' : 'banner banner-success'}
                role={notice.kind === 'error' ? 'alert' : 'status'}
              >
                {notice.text}
              </div>
            )}
            <ItineraryView
              itinerary={plan.itinerary}
              selectedDayIndex={selectedDayIndex}
              onDayIndexChange={onDayIndexChange}
              editable={isSaved}
              savingEdit={savingEdit}
              onEditDay={onEditDay}
              completingRoutes={completingRoutes}
              onCompleteRoutes={onCompleteRoutes}
              replanningRoutes={replanningRoutes}
              onReplanRoutes={onReplanRoutes}
            />
            {isSaved && <PlanMaterials key={`${plan.plan_id}:${JSON.stringify(plan.itinerary.request)}`} planId={plan.plan_id} trip={plan.itinerary.request} />}
            <EvidenceView evidence={plan.itinerary.web_evidence ?? ''} />
    </div>
  )
}
