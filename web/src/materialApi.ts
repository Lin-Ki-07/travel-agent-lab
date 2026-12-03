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
