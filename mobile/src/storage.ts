import { Capacitor } from '@capacitor/core'
import { CapacitorSQLite, SQLiteConnection, type SQLiteDBConnection } from '@capacitor-community/sqlite'

const sqlite = new SQLiteConnection(CapacitorSQLite)
let opening: Promise<SQLiteDBConnection> | undefined
const sample = { title: '合成旅行样例', note: '用于验证手机本地保存，不含真实资料。' }

function database(): Promise<SQLiteDBConnection> {
  if (Capacitor.getPlatform() !== 'android') {
    return Promise.reject(new Error('请在安卓模拟器或手机内验证原生 SQLite；浏览器不模拟成功。'))
  }
  opening ??= (async () => {
    const db = await sqlite.createConnection('travel_lab_sample', false, 'no-encryption', 1, false)
    await db.open()
    await db.execute('CREATE TABLE IF NOT EXISTS samples (id INTEGER PRIMARY KEY, payload TEXT NOT NULL);')
    return db
  })().catch((error: unknown) => { opening = undefined; throw error })
  return opening
}

export async function writeSample(): Promise<void> {
  const db = await database()
  await db.run('INSERT INTO samples (id, payload) VALUES (?, ?) ON CONFLICT(id) DO UPDATE SET payload = excluded.payload;', [1, JSON.stringify(sample)])
}

export async function readSample(): Promise<string> {
  const db = await database()
  const result = await db.query('SELECT payload FROM samples WHERE id = ?;', [1])
  const raw: unknown = result.values?.[0]?.payload
  if (typeof raw !== 'string') return '尚未写入样例。'
  const value: unknown = JSON.parse(raw)
  if (!value || typeof value !== 'object' || !('title' in value) || !('note' in value)
      || typeof value.title !== 'string' || typeof value.note !== 'string') throw new Error('本地样例格式不合法。')
  return `${value.title}：${value.note}`
}
