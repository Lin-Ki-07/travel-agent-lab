import { useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { downloadSelected, selectedLocal, type SelectedSnapshot, acceptDownload, checkUpdates, nativeSync, readLocal, resolveConflict, saveEdit, uploadLocal, type LocalState, type Plan } from './privateSync'
import { parsePairFile, type PairFile } from './pairFile'
import './style.css'

function App() {
 const [selected,setSelected]=useState<SelectedSnapshot|null>(null)
 const [local,setLocal]=useState<LocalState|null>(null)
 const [remote,setRemote]=useState<Plan|null>(null)
 const [busy,setBusy]=useState(false)
 const [message,setMessage]=useState('本地资料可离线查看；同步由你手动发起。')
 const [pairing,setPairing]=useState(false)
 const [configured,setConfigured]=useState(false)
 const [editing,setEditing]=useState(false)
 const editTime=useRef<HTMLInputElement>(null), editDescription=useRef<HTMLTextAreaElement>(null)
 const lock=useRef(false)
 const [pairFile,setPairFile]=useState<PairFile|null>(null)
 useEffect(()=>{if(!pairFile)return;const timer=window.setTimeout(()=>{setPairFile(null);setMessage('配对码已过期，请在电脑重新生成并扫码。')},Math.max(0,pairFile.expiresAt-Date.now()));return()=>window.clearTimeout(timer)},[pairFile])
 useEffect(()=>{void nativeSync.restore().then(result=>{setConfigured(result.configured);if(result.configured)setMessage('已恢复电脑身份；连接状态请手动检查。')}).catch(()=>setMessage('电脑身份需重新确认，本地行程仍保留。'))},[])
 useEffect(()=>{void selectedLocal().then(setSelected).catch(()=>setMessage('已保存行程读取失败，原资料保留。'))},[])
 useEffect(()=>{void readLocal().then(setLocal).catch(()=>setMessage('本地资料读取失败，原资料保留。'))},[])
 async function run(action:()=>Promise<void>) {
  if(lock.current)return
  lock.current=true;setBusy(true)
  try {await action()}
  catch(error){setMessage(error instanceof Error?error.message:'操作未完成，本地资料保留。')}
  finally{lock.current=false;setBusy(false)}
 }
 return <main className="screen">
  <p className="notice" role="status" aria-live="polite">{busy?'正在处理，请稍候…':message}</p>
  <p className="eyebrow">由你决定何时更新</p><h1>与电脑同步</h1>
  <section className="card computer"><h2>旅行电脑</h2><p>{configured?'身份已核对 · 连接状态由检查结果确认':'尚未配置电脑身份'}</p><button className="text-button" disabled={busy} onClick={()=>setPairing(!pairing)}>管理配对 →</button></section>
  {pairing&&<section className="card pairing">
   <button className="primary" disabled={busy} onClick={()=>void run(async()=>{
    setPairFile(null)
    const result=await nativeSync.scanPairCode()
    if(result.cancelled){setMessage('已取消扫码；若未打开相机，请检查相机权限。');return}
    setPairFile(parsePairFile(result.text??''));setMessage('已读取电脑二维码，请核对下方指纹后确认。')
   })}>扫描电脑二维码</button>
   <p className="muted">在电脑配对页点击生成二维码，再用此按钮扫描。无需手填地址或传文件。</p>
   <details><summary>备用：导入配对文件</summary><label>选择电脑生成的配对文件<input type="file" accept=".json,application/json" disabled={busy} onChange={event=>{const file=event.currentTarget.files?.[0];event.currentTarget.value='';setPairFile(null);if(!file)return;void run(async()=>{if(file.size>24000)throw new Error('配对文件过大');setPairFile(parsePairFile(await file.text()));setMessage('文件已导入，请核对下方电脑指纹。')})}}/></label></details>
   {pairFile&&<><h2>{pairFile.computerName}</h2><p className="muted">证书指纹</p><p className="fingerprint">{pairFile.confirmedSha256.match(/.{1,4}/g)?.join(' ')}</p>
   <button className="primary" disabled={busy} onClick={()=>void run(async()=>{
    const file=parsePairFile(JSON.stringify(pairFile))
    if(!window.confirm('请与电脑显示的指纹核对一致。确认信任这台电脑并配对？'))return
    setMessage('正在连接电脑并配对，尚未检查更新…');
    setConfigured(false)
    try{await nativeSync.configure(file);await nativeSync.pair({secret:file.secret});setConfigured(true);setPairing(false);setMessage('配对成功，可手动检查更新。')}
    finally{setPairFile(null)}
   })}>指纹一致，确认配对</button></>}
   <button className="text-button" disabled={busy} onClick={()=>void run(async()=>{await nativeSync.disconnect();setConfigured(false);setPairFile(null);setMessage('手机凭证已清除，电脑端撤销需在电脑执行。')})}>清除手机配对</button>
  </section>}
  <section className="card"><h2>{local?.dirty?'手机有 1 份修改待同步':local?'本地已保存':'手机还没有行程'}</h2><p>{local?'合成旅行样例':'检查后选择下载'}</p>{local&&<p className="muted">{local.working.time} · {local.working.description}</p>}</section>
  {local&&!editing&&<button className="text-button" disabled={busy||!!local.pending} onClick={()=>setEditing(true)}>编辑时间与描述 →</button>}
  {local&&editing&&<form className="card pairing" onSubmit={event=>{event.preventDefault();void run(async()=>{await saveEdit({time:editTime.current!.value,description:editDescription.current!.value});setEditing(false);setLocal(await readLocal());setMessage('已保存到手机，尚未上传电脑。')})}}>
   <h2>编辑安排</h2><label>活动时间<input ref={editTime} type="time" required defaultValue={local.working.time}/></label>
   <label>活动描述<textarea ref={editDescription} required maxLength={1000} rows={4} defaultValue={local.working.description}/></label>
   <button className="primary" disabled={busy}>保存到手机</button><button type="button" className="text-button" disabled={busy} onClick={()=>setEditing(false)}>取消</button>
  </form>}
  <button className="primary" disabled={busy||!configured} onClick={()=>void run(async()=>{const result=await checkUpdates();setRemote(result.remote);setLocal(await readLocal());setMessage(result.local?.dirty&&result.remote.revision!==result.local.base.revision?'两端都有变化，两份资料已保留。':result.remote.revision===result.local?.base.revision?'电脑没有新版本。':'电脑资料已取得，请确认后下载。')})}>{busy?'正在处理…':configured?'连接并检查更新':'请先完成电脑配对'}</button>
  {remote&&<section className="card"><h2>本次检查结果</h2><p>{remote.fields.time} · {remote.fields.description}</p>
   <button className="primary" disabled={busy||!!local?.dirty||!!local?.pending} onClick={()=>void run(async()=>{if(!window.confirm('将此电脑版保存到手机？'))return;await acceptDownload(remote);setLocal(await readLocal());setMessage('已保存到手机，可以离线查看。')})}>确认下载到手机</button>
   {local?.dirty&&<button className="primary" disabled={busy||!!local.conflict&&!local.pending} onClick={()=>void run(async()=>{if(!window.confirm('确认上传手机修改到电脑？'))return;await uploadLocal();setLocal(await readLocal());setMessage('电脑已确认保存，手机同步基线已更新。')})}>确认上传手机修改</button>}
  </section>}
  {local?.conflict&&<section className="card"><h2>已保留两份资料</h2><p>手机：{local.working.time} · {local.working.description}</p><p>电脑：{local.conflict.fields.time} · {local.conflict.fields.description}</p><p className="muted">选择前会在手机保留两份副本；选择手机版后仍需单独确认上传。</p>
   <button className="primary" disabled={busy||!!local.pending} onClick={()=>void run(async()=>{if(!window.confirm('保留两份副本，并采用电脑版本作为手机当前资料？'))return;await resolveConflict('computer');setLocal(await readLocal());setMessage('两份副本已保留，当前采用电脑版。')})}>保留副本，采用电脑版</button>
   <button className="text-button" disabled={busy||!!local.pending} onClick={()=>void run(async()=>{if(!window.confirm('保留两份副本，继续采用手机版？之后仍需确认上传。'))return;await resolveConflict('phone');setLocal(await readLocal());setMessage('两份副本已保留；再次检查后可确认上传手机版。')})}>保留副本，继续用手机版</button></section>}
  <section className="card"><h2>电脑已选行程 · 只读导入</h2><p className="muted">真实行程与合成编辑实验分开保存，不写回电脑。</p>
   <button className="primary" disabled={busy||!configured} onClick={()=>void run(async()=>{if(!window.confirm('将电脑已选的行程完整保存到本机？此操作不修改电脑行程。'))return;setSelected(await downloadSelected());setMessage('已选行程已保存到手机，可离线查看。')})}>下载已选行程到手机</button>
   {selected&&<><h2>{selected.itinerary.request.destination}</h2>{selected.itinerary.daily_plans.map((day,index)=><section key={index}><h3>第 {day.day_number??index+1} 天</h3>{day.activities.map((activity,i)=><div key={i} className="activity"><p>{activity.start_time} — {activity.end_time}</p><p>{selected.itinerary.places.find(place=>place.place_id===activity.place_id)?.name??'行程地点'}</p><p>{activity.description}</p></div>)}</section>)}</>}
  </section>
<p className="muted">当前可通过 USB 连接电脑；Wi-Fi 验证暂缓。二维码用于配对，下载时仍需保持电脑连接。</p>
 </main>
}
createRoot(document.getElementById('root')!).render(<App />)
