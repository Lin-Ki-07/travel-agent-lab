import { useState } from 'react'
import { createRoot } from 'react-dom/client'
import { readSample, writeSample } from './storage'
import './style.css'

function App() {
  const [message, setMessage] = useState('先写入样例，关闭应用后再打开并读取。')
  const [busy, setBusy] = useState(false)
  async function run(action: 'write' | 'read') {
    setBusy(true)
    try {
      if (action === 'write') { await writeSample(); setMessage('样例已写入手机 SQLite。') }
      else setMessage(await readSample())
    } catch (error) { setMessage(error instanceof Error ? error.message : '本地存储操作失败。') }
    finally { setBusy(false) }
  }
  return <main><p className="eyebrow">TRAVEL AGENT LAB / 10.1</p><h1>本地保存实验</h1>
    <p>仅使用合成资料，验证原生 SQLite。</p>
    <section aria-live="polite">{message}</section>
    <button disabled={busy} onClick={() => void run('write')}>写入样例</button>
    <button className="secondary" disabled={busy} onClick={() => void run('read')}>读取样例</button>
  </main>
}
createRoot(document.getElementById('root')!).render(<App />)
