import { useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { acceptCollection, checkCollection, localCollection, nativeSync, type SelectedCollection, type SelectedSnapshot } from './privateSync'
import { parsePairFile, type PairFile } from './pairFile'
import './style.css'

function App() {
 const [plans,setPlans]=useState<SelectedSnapshot[]>([])
 const [active,setActive]=useState<string|null>(null)
 const [remote,setRemote]=useState<SelectedCollection|null>(null)
 const [busy,setBusy]=useState(false)
 const [message,setMessage]=useState('行程保存在手机，离线也可查看。')
 const [pairing,setPairing]=useState(false)
 const [configured,setConfigured]=useState(false)
 const [pairFile,setPairFile]=useState<PairFile|null>(null)
 const lock=useRef(false)
 useEffect(()=>{void nativeSync.restore().then(result=>setConfigured(result.configured)).catch(()=>setMessage('电脑身份需重新确认，本地行程仍保留。'))},[])
 useEffect(()=>{void localCollection().then(setPlans).catch(()=>setMessage('本地行程读取失败，原资料保留。'))},[])
 useEffect(()=>{if(!pairFile)return;const timer=window.setTimeout(()=>{setPairFile(null);setMessage('二维码已过期，请在电脑重新生成。')},Math.max(0,pairFile.expiresAt-Date.now()));return()=>window.clearTimeout(timer)},[pairFile])
 async function run(action:()=>Promise<void>) {
  if(lock.current)return
  lock.current=true;setBusy(true)
  try{await action()}catch(error){setMessage(error instanceof Error?error.message:'操作未完成，本地资料保留。')}
  finally{lock.current=false;setBusy(false)}
 }
 const selected=plans.find(plan=>plan.plan_id===active)
 return <main className="screen">
  <p className="notice" role="status" aria-live="polite">{busy?'正在处理，请稍候…':message}</p>
  <p className="eyebrow">把旅行安排带在身边</p><h1>随身行程</h1>
  <section className="card computer"><h2>旅行电脑</h2><p>{configured?'已记住电脑 · USB连接后可检查更新':'扫码连接电脑，下载所选行程'}</p><button className="text-button" disabled={busy} onClick={()=>{setPairing(!pairing);setPairFile(null)}}>管理配对 →</button></section>
  {pairing&&<section className="card pairing">
   <button className="primary" disabled={busy} onClick={()=>void run(async()=>{setPairFile(null);const result=await nativeSync.scanPairCode();if(result.cancelled){setMessage('已取消扫码；未打开相机时请检查权限。');return}setPairFile(parsePairFile(result.text??''));setMessage('请核对电脑浮窗中的证书指纹。')})}>扫描电脑二维码</button>
   {pairFile&&<><h2>{pairFile.computerName}</h2><p className="muted">电脑浮窗点击“核对指纹”</p><p className="fingerprint">{pairFile.confirmedSha256.match(/.{1,4}/g)?.join(' ')}</p><button className="primary" disabled={busy} onClick={()=>void run(async()=>{const file=parsePairFile(JSON.stringify(pairFile));if(!window.confirm('与电脑指纹一致，确认信任并配对？'))return;setConfigured(false);setRemote(null);try{await nativeSync.configure(file);await nativeSync.pair({secret:file.secret});setConfigured(true);setPairing(false);setMessage('配对成功，请检查电脑所选行程。')}finally{setPairFile(null)}})}>指纹一致，确认配对</button></>}
   <button className="text-button" disabled={busy} onClick={()=>void run(async()=>{await nativeSync.disconnect();setConfigured(false);setPairFile(null);setRemote(null);setMessage('已清除配对，下载的行程仍保留。')})}>清除配对</button>
  </section>}
  <button className="primary" disabled={busy||!configured} onClick={()=>void run(async()=>{setRemote(null);const result=await checkCollection();setRemote(result);setMessage(result.plans.length?'电脑所选行程已就绪，请确认下载。':'电脑尚未选择行程。')})}>检查电脑所选行程</button>
  {remote&&remote.plans.length>0&&<section className="card"><h2>本次下载 · {remote.plans.length}份</h2>{remote.plans.map(plan=><p key={plan.plan_id}>{plan.itinerary.request.destination} · {plans.find(local=>local.plan_id===plan.plan_id)?.revision===plan.revision?'已是最新':plans.some(local=>local.plan_id===plan.plan_id)?'更新':'新增'}</p>)}<p className="muted">只更新这些行程，其他本地行程保留。</p><button className="primary" disabled={busy} onClick={()=>void run(async()=>{if(!window.confirm(`下载或更新这 ${remote.plans.length} 份行程？未选中的本地行程保留。`))return;const next=await acceptCollection(remote);setPlans(next);setRemote(null);setMessage('已保存到手机，可断开USB离线查看。')})}>确认下载／更新</button></section>}
  <section className="card"><h2>我的行程 · {plans.length}份</h2>{plans.length===0?<p className="muted">在电脑Web勾选已保存行程，再扫码下载。</p>:plans.map(plan=><button type="button" className="trip-choice" key={plan.plan_id} aria-pressed={active===plan.plan_id} onClick={()=>setActive(active===plan.plan_id?null:plan.plan_id)}>{plan.itinerary.request.destination}<span>{plan.itinerary.daily_plans.length}天 · 只读查看 →</span></button>)}</section>
  {selected&&<section className="card"><h2>{selected.itinerary.request.destination}</h2>{selected.itinerary.daily_plans.map((day,index)=><section key={index}><h3>第 {day.day_number??index+1} 天</h3>{day.activities.map((activity,i)=><div key={i} className="activity"><p className="muted">{activity.start_time} — {activity.end_time}</p><p>{selected.itinerary.places.find(place=>place.place_id===activity.place_id)?.name??'行程地点'}</p><p>{activity.description}</p></div>)}</section>)}</section>}
  <p className="muted">本版只读查看。下载时保持USB连接；已保存资料无需联网。</p>
 </main>
}
createRoot(document.getElementById('root')!).render(<App />)
