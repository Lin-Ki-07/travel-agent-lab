import type { Material } from './materialApi'

export const demoPlans = [{ plan_id: 'demo-qingdao', destination: '青岛', start_date: '2026-12-10', days: 3, generated_at: '2026-12-06T00:00:00Z', saved_at: '2026-12-06T00:00:00Z' }]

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
  if (/^\/api\/materials\/[^/]+\/plans$/.test(url)) return { plans: url.includes('/coast/') ? demoPlans : [] } as T
  throw new Error('此操作需要本地后端，静态演示暂不提供。')
}
