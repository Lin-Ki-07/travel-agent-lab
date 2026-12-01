import fs from 'node:fs/promises'
import assert from 'node:assert/strict'
import { pathToFileURL } from 'node:url'
const source=await fs.readFile('../mobile/src/privateSync.ts','utf8')
let payload,fail=false,replyLost=false,calls=[]
let remote={protocol_version:1,plan_id:'sample',revision:'a'.repeat(64),fields:{time:'09:00',description:'合成基线'}}
const receipts=new Map()
const native={download:async()=>structuredClone(remote),upload:async body=>{calls.push(body.requestId);if(fail)throw Error('offline');let result=receipts.get(body.requestId);if(!result){result={...remote,revision:'b'.repeat(64),fields:{time:body.time,description:body.description}};receipts.set(body.requestId,result);remote=result}if(replyLost){replyLost=false;throw Error('response lost')}return structuredClone(result)}}
const db={open:async()=>{},execute:async()=>{},query:async()=>({values:payload?[{payload}]:[]}),run:async(sql,args)=>{payload=args[1]}}
globalThis.__syncMocks={Capacitor:{getPlatform:()=> 'android'},registerPlugin:()=>native,CapacitorSQLite:{},SQLiteConnection:class{async createConnection(){return db}}}
const file=new URL('../../mobile/src/.sync-state-test.ts',import.meta.url)
const modified=source.replace(/^import .*from '@capacitor\/core'\r?\n/m,'const { Capacitor, registerPlugin } = (globalThis as any).__syncMocks\n').replace(/^import .*from '@capacitor-community\/sqlite'\r?\n/m,'const { CapacitorSQLite, SQLiteConnection } = (globalThis as any).__syncMocks\ntype SQLiteDBConnection = any\n')
try{
 await fs.writeFile(file,modified)
 const sync=await import(pathToFileURL(file.pathname.replace(/^\/(\w:)/,'$1')).href)
 await sync.acceptDownload(remote)
 await sync.saveEdit({time:'10:00',description:'手机合成修改'})
 assert.equal((await sync.readLocal()).dirty,true)
 fail=true;await assert.rejects(sync.uploadLocal());const pending=(await sync.readLocal()).pending;assert.ok(pending)
 await assert.rejects(sync.saveEdit({time:'11:00',description:'不应变更待确认请求'}))
 fail=false;replyLost=true;await assert.rejects(sync.uploadLocal())
 await sync.checkUpdates();assert.ok((await sync.readLocal()).conflict)
 await sync.uploadLocal();assert.equal((await sync.readLocal()).dirty,false);assert.ok(calls.every(x=>x===pending))
 await sync.saveEdit({time:'11:00',description:'双端冲突手机副本'})
 remote={...remote,revision:'c'.repeat(64),fields:{time:'12:00',description:'电脑副本'}}
 await sync.checkUpdates();await assert.rejects(sync.uploadLocal());await assert.rejects(sync.acceptDownload(remote))
 const local=await sync.readLocal();assert.equal(local.working.time,'11:00');assert.equal(local.conflict.fields.time,'12:00')
 await sync.resolveConflict('phone');const resolved=await sync.readLocal();assert.equal(resolved.copies.length,1);assert.equal(resolved.working.time,'11:00');assert.equal(resolved.base.fields.time,'12:00');assert.equal(resolved.dirty,true)
 console.log('PASS: edit persistence, offline retention, stable request retry, lost response recovery, conflict copies, overwrite refusal')
}finally{await fs.unlink(file).catch(()=>{})}
