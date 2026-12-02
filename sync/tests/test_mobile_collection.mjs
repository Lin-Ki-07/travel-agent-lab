import fs from 'node:fs/promises'
import assert from 'node:assert/strict'
const rows=new Map(),calls=[]
let failSave=false,failNetwork=false
const plan=(id,revision='a')=>({protocol_version:1,schema_version:1,read_only:true,plan_id:id,revision:revision.repeat(64),itinerary:{request:{destination:`Synthetic ${id}`},places:[],daily_plans:[]}})
const batch=plans=>({protocol_version:1,collection_version:1,plans})
let remote=batch([plan('a'),plan('b')])
rows.set(2,JSON.stringify(plan('legacy')))
const db={open:async()=>{},execute:async()=>{},query:async(sql,args)=>({values:rows.has(args[0])?[{payload:rows.get(args[0])}]:[]}),run:async(sql,args)=>{calls.push(args[0]);if(failSave)throw Error('disk full');rows.set(args[0],args[1])}}
globalThis.__collectionMocks={Capacitor:{getPlatform:()=> 'android'},registerPlugin:()=>({collection:async()=>{if(failNetwork)throw Error('offline');return structuredClone(remote)}}),CapacitorSQLite:{},SQLiteConnection:class{async createConnection(){return db}}}
const source=await fs.readFile(new URL('../../mobile/src/privateSync.ts',import.meta.url),'utf8')
const modified=source.replace(/^import .*from '@capacitor\/core'\r?\n/m,'const { Capacitor, registerPlugin } = (globalThis as any).__collectionMocks\n').replace(/^import .*from '@capacitor-community\/sqlite'\r?\n/m,'const { CapacitorSQLite, SQLiteConnection } = (globalThis as any).__collectionMocks\ntype SQLiteDBConnection = any\n')
const file=new URL('../../mobile/src/.collection-test.ts',import.meta.url)
try{
 await fs.writeFile(file,modified)
 const sync=await import(file.href)
 assert.equal((await sync.localCollection())[0].plan_id,'legacy')
 await sync.checkCollection();assert.equal(calls.length,0)
 await sync.acceptCollection(remote)
 assert.deepEqual((await sync.localCollection()).map(p=>p.plan_id),['legacy','a','b'])
 await sync.acceptCollection(batch([plan('a','b')]))
 assert.deepEqual((await sync.localCollection()).map(p=>p.plan_id),['legacy','a','b'])
 assert.equal((await sync.localCollection())[1].revision,'b'.repeat(64))
 const before=rows.get(3)
 await sync.acceptCollection(batch([plan('a','b')]))
 assert.equal(rows.get(3),before)
 failNetwork=true;await assert.rejects(sync.checkCollection());assert.equal(rows.get(3),before)
 failSave=true;await assert.rejects(sync.acceptCollection(batch([plan('c')])));assert.equal(rows.get(3),before)
 failSave=false
 for(const invalid of [batch([plan('a'),plan('a')]),batch([{...plan('a'),revision:'bad'}]),batch([{...plan('a'),read_only:false}]),batch([{...plan('a'),itinerary:{request:{destination:'x'},places:[],daily_plans:[{activities:null}]}}])])await assert.rejects(sync.acceptCollection(invalid))
 assert.equal(rows.get(3),before)
 assert.ok(rows.has(2))
 assert.deepEqual((await sync.localCollection()).map(p=>p.plan_id),['legacy','a','b'])
 console.log('PASS: multi-plan merge, legacy readback, unselected retention, repeat update, preview no write, offline/disk failure atomic retention, malformed batch rejection')
}finally{await fs.unlink(file).catch(()=>{})}
