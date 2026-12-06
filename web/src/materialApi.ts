import { demoMaterialRequest } from './demoData.ts'

export interface Material {
  id: string
  title: string
  url: string
  content: string
  notes: string
  folder_id: string | null
  read_status: 'unread' | 'ready' | 'failed'
  read_text: string
  read_error: string
  read_at: string | null
  created_at: string
  updated_at: string
}
import type { SavedPlanSummary } from './api'
import type { Itinerary, MaterialSource } from './types'
export const getMaterialPlans = (id: string) => request<{ plans: SavedPlanSummary[] }>(`/api/materials/${encodeURIComponent(id)}/plans`)
export const setMaterialPlan = (id: string, planId: string, linked: boolean) => request<{ plans: SavedPlanSummary[] }>(
  `/api/materials/${encodeURIComponent(id)}/plans/${encodeURIComponent(planId)}`,
  { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ linked }) },
)
export type MaterialInput = Pick<Material, 'title' | 'url' | 'content' | 'notes' | 'folder_id'>
export interface MaterialFolder { id: string; name: string }

export class DuplicateMaterialError extends Error {
  readonly material: Material
  constructor(material: Material) { super('该链接已收藏'); this.material = material }
}

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  if (import.meta.env?.VITE_STATIC_DEMO === 'true') {
    return demoMaterialRequest<T>(url, init)
  }
  const response = await fetch(url, init)
  const body = await response.json().catch(() => null)
  if (response.status === 409 && body?.detail?.code === 'duplicate_url' && body.detail.material?.id) throw new DuplicateMaterialError(body.detail.material)
  if (!response.ok) throw new Error(typeof body?.detail === 'string' ? body.detail : `资料请求失败（${response.status}）`)
  return body as T
}
export const listMaterials = () => request<{ materials: Material[] }>('/api/materials')
export const readMaterial = (id: string) => request<Material>(`/api/materials/${encodeURIComponent(id)}/read`, { method: 'POST' })
export const listFolders = () => request<{ folders: MaterialFolder[] }>('/api/materials/folders')
export const createFolder = (name: string) => request<MaterialFolder>('/api/materials/folders', {
  method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name }),
})
export const saveMaterial = (data: MaterialInput, id?: string) => request<Material>(
  id ? `/api/materials/${encodeURIComponent(id)}` : '/api/materials',
  { method: id ? 'PUT' : 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) },
)

export const getPlanMaterials = (planId: string) => request<{ materials: Material[] }>(`/api/materials/plans/${encodeURIComponent(planId)}`)

export interface MaterialRetrievalResult {
  snippets: { material_id: string; title: string; text: string; source_url: string }[]
  excluded: { material_id: string; reason: string }[]
}
export const retrievePlanMaterials = (planId: string, trip: Record<string, string>) =>
  request<MaterialRetrievalResult>('/api/materials/retrieve', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ plan_id: planId, trip, max_calls: 3,
      max_input_chars: 20000, max_output_chars: 4000 }),
  })

export interface MaterialPairComparison {
  left_id: string
  right_id: string
  result: {
    assessment: {
      left_id: string; right_id: string
      status: 'same_article' | 'distinct_information' | 'uncertain'
      left_quotes: string[]; right_quotes: string[]
    } | null
    reason: string | null
    excluded: MaterialRetrievalResult['excluded']
  }
}
export interface MaterialRelationGroup {
  material_ids: string[]
  status: 'same_article' | 'conflict' | 'unresolved'
  conflict_pairs: [string, string][]
}
export interface MaterialAnalysisResult {
  analysis_id: string
  retrieval: MaterialRetrievalResult
  pair_batch: { pairs: MaterialPairComparison[]; excluded: MaterialRetrievalResult['excluded']; attempted_calls: number }
  count: {
    independent_count: number | null
    reason: 'relation_unresolved' | 'relation_conflict' | null
    relations: { groups: MaterialRelationGroup[]; pairs: MaterialPairComparison[]; excluded: MaterialRetrievalResult['excluded'] }
    excluded: MaterialRetrievalResult['excluded']
  }
  relevance_calls: number
  pair_calls: number
  coverage_calls: number
  coverage: {
    requirements: { need: string; status: 'supported' | 'missing' | 'uncertain'; evidence: { material_id: string; quote: string }[] }[]
    checks: { kind: string; evidence: { material_id: string; quote: string }[] }[]
    reason: string | null
  }
  gaps: { kind: string; need: string; evidence: { material_id: string; quote: string }[] }[]
}
export interface MaterialSupplementResult {
  search_calls: number
  verified: boolean
  unresolved_gaps: MaterialAnalysisResult['gaps']
  queries: { kind: string; query: string; strategy: string; status: string; reason: string | null
    results: { title: string; url: string; text: string }[] }[]
}
export interface MaterialPoi { place_id: string; name: string; address: string; longitude: number; latitude: number }
export interface MaterialDraft {
  plan_id: string
  itinerary: Itinerary
  citations: string[][][]
  sources: Record<string, MaterialSource>
  unresolved_gaps: MaterialAnalysisResult['gaps']
}
export const draftMaterialPlan = (analysis_id: string) => request<MaterialDraft>('/api/materials/draft', {
  method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ analysis_id }),
})
export interface PlaceLookup { status: 'candidates' | 'failed' | 'no_match'; candidates: MaterialPoi[] }
export const lookupMaterialPlace = (analysis_id: string, keyword: string) => request<PlaceLookup>('/api/materials/places', {
  method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ analysis_id, keyword }),
})
export const chooseMaterialPlace = (analysis_id: string, keyword: string, place_id: string | null) =>
  request<{place: MaterialPoi | null}>('/api/materials/places/choice', {
    method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ analysis_id, keyword, place_id }),
  })
export const supplementPlanMaterials = (analysisId: string) => request<MaterialSupplementResult>('/api/materials/supplement', {
  method: 'POST', headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ analysis_id: analysisId, max_searches: 3 }),
})
export const analyzePlanMaterials = (planId: string, trip: Record<string, string>) =>
  request<MaterialAnalysisResult>('/api/materials/analyze', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ plan_id: planId, trip, max_relevance_calls: 3, max_pair_calls: 3,
      max_relevance_input_chars: 20000, max_relevance_output_chars: 4000,
      max_pair_input_chars: 20000, max_pair_output_chars: 4000,
      max_coverage_calls: 1, max_coverage_input_chars: 20000, max_coverage_output_chars: 4000 }),
  })
