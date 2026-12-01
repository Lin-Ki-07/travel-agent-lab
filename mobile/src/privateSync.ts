import { Capacitor, registerPlugin } from '@capacitor/core'
import { CapacitorSQLite, SQLiteConnection, type SQLiteDBConnection } from '@capacitor-community/sqlite'

export type Fields = { time: string; description: string }
export type Plan = { protocol_version: 1; plan_id: 'sample'; revision: string; fields: Fields }
export type LocalState = { base: Plan; working: Fields; dirty: boolean; pending: string | null; conflict: Plan | null; copies?: { savedAt: string; base: Plan; working: Fields; remote: Plan }[] }
export const nativeSync = registerPlugin<{
  scanPairCode(): Promise<{ cancelled: boolean; text?: string }>
  restore(): Promise<{ configured: boolean }>
  configure(options: { address: string; certificatePem: string; confirmedSha256: string }): Promise<void>
  pair(options: { secret: string }): Promise<void>
  selected(): Promise<SelectedSnapshot>
  collection(): Promise<SelectedCollection>
  download(): Promise<Plan>
  upload(options: { baseRevision: string; requestId: string; time: string; description: string }): Promise<Plan>
  disconnect(): Promise<void>
}>('PrivateSync')
const sqlite = new SQLiteConnection(CapacitorSQLite)
let opening: Promise<SQLiteDBConnection> | undefined
async function database() {
  if (Capacitor.getPlatform() !== 'android') throw new Error('仅安卓原生实验支持')
  opening ??= (async () => {
    const db = await sqlite.createConnection('private_sync_synthetic', false, 'no-encryption', 1, false)
    await db.open()
    await db.execute('CREATE TABLE IF NOT EXISTS state (id INTEGER PRIMARY KEY, payload TEXT NOT NULL);')
    return db
  })().catch((error: unknown) => { opening = undefined; throw error })
  return opening
}
function validateFields(fields: Fields) {
  if (!/^(?:[01][0-9]|2[0-3]):[0-5][0-9]$/.test(fields.time) || !fields.description || fields.description.length > 1000)
    throw new Error('请填写有效时间与描述')
}
export async function readLocal(): Promise<LocalState | null> {
  const db = await database()
  const result = await db.query('SELECT payload FROM state WHERE id = ?;', [1])
  const raw: unknown = result.values?.[0]?.payload
  if (raw === undefined) return null
  if (typeof raw !== 'string') throw new Error('本地实验资料格式损坏')
  const state = JSON.parse(raw) as LocalState
  validateFields(state.working)
  if (state.base.protocol_version !== 1 || state.base.plan_id !== 'sample' || !/^[0-9a-f]{64}$/.test(state.base.revision))
    throw new Error('本地版本不兼容，保留原资料')
  return state
}
async function save(state: LocalState) {
  const db = await database()
  await db.run('INSERT INTO state(id,payload) VALUES(?,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload;', [1, JSON.stringify(state)])
}
export async function saveEdit(fields: Fields) {
  validateFields(fields)
  const state = await readLocal()
  if (!state) throw new Error('先下载合成行程')
  if (state.pending) throw new Error('上次上传未确认，先重试核对，避免改变请求内容')
  state.working = { ...fields }
  state.dirty = fields.time !== state.base.fields.time || fields.description !== state.base.fields.description
  await save(state)
}
// Checking never overwrites either local working data or the baseline.
export async function checkUpdates() {
  const remote = await nativeSync.download()
  const local = await readLocal()
  if (local && remote.revision !== local.base.revision) {
    local.conflict = remote
    await save(local)
  }
  return { local, remote }
}
// Caller must obtain user confirmation before discarding a dirty working copy.
export async function acceptDownload(remote: Plan) {
  const local = await readLocal()
  if (local?.dirty || local?.pending) throw new Error('存在本地修改，先保留副本并处理冲突')
  await save({ base: remote, working: { ...remote.fields }, dirty: false, pending: null, conflict: null, copies: local?.copies ?? [] })
}
// Caller must obtain explicit upload confirmation. Request ID is persisted before network IO.
export async function uploadLocal() {
  const state = await readLocal()
  if (!state?.dirty) throw new Error('没有待上传修改')
  if (state.conflict && !state.pending) throw new Error('两端都有变化，已保留两份资料，暂不覆盖')
  state.pending ??= crypto.randomUUID()
  await save(state)
  const result = await nativeSync.upload({ baseRevision: state.base.revision, requestId: state.pending, ...state.working })
  await save({ base: result, working: { ...result.fields }, dirty: false, pending: null, conflict: null, copies: state.copies ?? [] })
}

// Both versions are archived in the same atomic row update before accepting a choice.
export async function resolveConflict(choice: 'computer' | 'phone') {
  const local = await readLocal()
  if (!local?.conflict) throw new Error('没有待处理冲突')
  if (local.pending) throw new Error('先重试未确认的上传，再处理冲突')
  const remote = local.conflict
  const copies = [...(local.copies ?? []), { savedAt: new Date().toISOString(), base: local.base, working: local.working, remote }]
  await save({ base: remote, working: choice === 'computer' ? { ...remote.fields } : { ...local.working },
    dirty: choice === 'phone', pending: null, conflict: null, copies })
}
export type SelectedSnapshot = { protocol_version: 1; schema_version: 1; plan_id: string; revision: string; read_only: true; itinerary: { request: { destination: string }; places: { place_id: string; name: string; address: string }[]; daily_plans: { day_number: number; activities: { place_id: string; start_time: string; end_time: string; description: string }[] }[] } }
export async function selectedLocal(): Promise<SelectedSnapshot | null> {
 const db=await database()
 const result=await db.query('SELECT payload FROM state WHERE id = ?;', [2])
 const raw:unknown=result.values?.[0]?.payload
 if(raw===undefined)return null
 if(typeof raw!=='string')throw new Error('只读行程格式损坏')
 const snapshot=JSON.parse(raw) as SelectedSnapshot
 if(snapshot.protocol_version!==1||snapshot.schema_version!==1||snapshot.read_only!==true||!Array.isArray(snapshot.itinerary?.daily_plans))throw new Error('只读行程版本不兼容')
 return snapshot
}
export async function downloadSelected() {
 const snapshot=await nativeSync.selected()
 if(snapshot.read_only!==true||snapshot.protocol_version!==1||snapshot.schema_version!==1||!Array.isArray(snapshot.itinerary?.daily_plans))throw new Error('只读行程版本不兼容')
 const db=await database()
 await db.run('INSERT INTO state(id,payload) VALUES(?,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload;', [2,JSON.stringify(snapshot)])
 return snapshot
}

export type SelectedCollection = { protocol_version: 1; collection_version: 1; plans: SelectedSnapshot[] }
export function validateCollection(value: SelectedCollection): SelectedCollection {
 if(!value || value.protocol_version!==1 || value.collection_version!==1 || !Array.isArray(value.plans) || value.plans.length>20)throw new Error('行程列表版本不兼容，原资料保留。')
 const ids=new Set<string>()
 for(const plan of value.plans){
  if(!plan || plan.protocol_version!==1 || plan.schema_version!==1 || plan.read_only!==true || typeof plan.plan_id!=='string' || !plan.plan_id || plan.plan_id.length>128
   || typeof plan.revision!=='string' || !/^[0-9a-f]{64}$/.test(plan.revision) || ids.has(plan.plan_id)
   || typeof plan.itinerary?.request?.destination!=='string' || !Array.isArray(plan.itinerary?.daily_plans) || !Array.isArray(plan.itinerary?.places))throw new Error('行程资料格式不兼容，原资料保留。')
  if(plan.itinerary.places.some(place=>!place||typeof place.place_id!=='string'||typeof place.name!=='string')
   || plan.itinerary.daily_plans.some(day=>!day||!Array.isArray(day.activities)||day.activities.some(activity=>!activity||typeof activity.place_id!=='string'||typeof activity.start_time!=='string'||typeof activity.end_time!=='string'||typeof activity.description!=='string')))throw new Error('行程活动格式不兼容，原资料保留。')
  ids.add(plan.plan_id)
 }
 return value
}
export async function localCollection(): Promise<SelectedSnapshot[]> {
 const db=await database()
 const result=await db.query('SELECT payload FROM state WHERE id = ?;', [3])
 const raw:unknown=result.values?.[0]?.payload
 if(raw===undefined){const legacy=await selectedLocal();return legacy?[legacy]:[]}
 if(typeof raw!=='string')throw new Error('本地行程列表损坏，原资料保留。')
 const value=JSON.parse(raw) as {plans:SelectedSnapshot[]}
 // Local library may contain more than one download batch.
 if(!Array.isArray(value.plans))throw new Error('本地行程列表损坏，原资料保留。')
 for(let i=0;i<value.plans.length;i+=20)validateCollection({protocol_version:1,collection_version:1,plans:value.plans.slice(i,i+20)})
 return value.plans
}
export async function checkCollection(): Promise<SelectedCollection> {
 return validateCollection(await nativeSync.collection())
}
export async function acceptCollection(remote: SelectedCollection): Promise<SelectedSnapshot[]> {
 validateCollection(remote)
 const plans=new Map((await localCollection()).map(plan=>[plan.plan_id,plan]))
 for(const plan of remote.plans)plans.set(plan.plan_id,plan)
 const merged=[...plans.values()]
 const db=await database()
 // One SQLite upsert makes the entire batch atomic; unselected rows remain in the payload.
 await db.run('INSERT INTO state(id,payload) VALUES(?,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload;', [3,JSON.stringify({protocol_version:1,collection_version:1,plans:merged})])
 return merged
}
