import type { Material } from './materialApi'
import type { CreatePlanResponse } from './api'

export const demoPlans = [{ plan_id: 'demo-qingdao', destination: '青岛', start_date: '2026-12-10', days: 3, generated_at: '2026-12-06T00:00:00Z', saved_at: '2026-12-06T00:00:00Z' }]

export const demoUsage = {
  summary: { calls: 2, input_tokens: 1480, output_tokens: 620, unknown_calls: 0, reconciliation_calls: 0 },
  calls: [
    { call_id: 'demo-planning', request_id: 'demo-request', purpose: 'planning', requested_model: '示例模型', input_tokens: 1200, output_tokens: 540, duration_ms: 3200, status: 'succeeded', usage_details: null, requires_reconciliation: false },
    { call_id: 'demo-parse', request_id: 'demo-request', purpose: 'requirement_parse', requested_model: '示例模型', input_tokens: 280, output_tokens: 80, duration_ms: 800, status: 'succeeded', usage_details: null, requires_reconciliation: false },
  ],
  truncated: false,
}

const base: Material = {
  id: 'coast', title: '青岛海边散步灵感', url: '', folder_id: 'qingdao',
  content: '第一天想沿海慢慢走。\n\n从八大关附近开始散步，留出停下来拍照和休息的时间。傍晚选择一处海边看日落，具体路线出发前再核对。\n\n如果遇到大风或下雨，就把室内参观安排提前。',
  notes: '这是用于展示界面的虚构笔记，希望行程宽松一些。',
  read_status: 'ready', read_text: '', read_error: '', read_at: '2026-12-06T00:00:00Z',
  created_at: '2026-12-06T00:00:00Z', updated_at: '2026-12-06T00:00:00Z',
}
const materials: Material[] = [
  { ...base, read_text: base.content },
  { ...base, id: 'museum', title: '博物馆参观准备清单', read_status: 'unread', read_at: null,
    content: '想留半天参观博物馆。\n\n出发前查看官方预约要求、开放日期和交通方式。具体场馆与展览尚未确定。', notes: '适合作为天气不佳时的备选。' },
  { ...base, id: 'weekend', folder_id: null, title: '周末旅行的几个小愿望', read_text: '找一家安静的咖啡馆，散步、看海，给自己留一点自由时间。',
    content: '找一家安静的咖啡馆，散步、看海，给自己留一点自由时间。', notes: '先收藏灵感，目的地以后再定。' },
]

export function demoMaterialRequest<T>(url: string, init?: RequestInit): T {
  if (init?.method && init.method !== 'GET') {
    throw new Error('静态演示仅供浏览。保存、读取和关联资料请下载项目，在本地启动前后端后体验。')
  }
  if (url === '/api/materials') return { materials } as T
  if (url === '/api/materials/folders') return { folders: [{ id: 'qingdao', name: '青岛攻略' }] } as T
  if (url === '/api/materials/plans/demo-qingdao') return { materials: [materials[0]] } as T
  if (/^\/api\/materials\/[^/]+\/plans$/.test(url)) return { plans: url.includes('/coast/') ? demoPlans : [] } as T
  throw new Error('此操作需要本地后端，静态演示暂不提供。')
}

export function demoPlanRequest<T>(url: string, init?: RequestInit): T {
  if (init?.method && init.method !== 'GET') throw new Error('静态演示仅供浏览，生成和保存行程请在本地运行项目。')
  if (url === '/api/plans') return { plans: demoPlans } as T
  if (url === '/api/preferences') return { preferences: [] } as T
  if (url === '/api/plans/demo-qingdao') {
    const plan: CreatePlanResponse = {
      plan_id: 'demo-qingdao', map_days: [],
      itinerary: {
        request: { destination: '青岛', start_date: '2026-12-10', days: 3, travelers: 1, budget_cny: null, preferences: ['轻松散步', '室内备选'] },
        places: [{ place_id: 'demo-coast', name: '海边散步区域（示例）', address: '具体地点待核对', latitude: 36.05, longitude: 120.35, source: '演示数据', queried_at: '2026-12-06T00:00:00Z' }],
        daily_plans: [1, 2, 3].map(day => ({
          day_number: day, plan_date: `2026-12-${day + 9}`,
          weather: { forecast_date: `2026-12-${day + 9}`, condition: null, min_temp_c: null, max_temp_c: null, available: false, source: '演示数据', queried_at: '2026-12-06T00:00:00Z' },
          activities: [{ place_id: 'demo-coast', description: ['海边散步，留出休息时间', '街区漫步，室内参观出发前核对', '自由活动，轻松结束旅程'][day - 1], start_time: '10:00:00', end_time: '12:00:00' }],
          transport_segments: [], estimated_cost_cny: null, cost_basis: null,
        })),
        estimated_total_cny: null, generated_at: '2026-12-06T00:00:00Z', web_evidence: '',
      },
    }
    return plan as T
  }
  throw new Error('此操作需要本地后端，静态演示暂不提供。')
}
