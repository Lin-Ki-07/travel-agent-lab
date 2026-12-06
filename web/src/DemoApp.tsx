import { useState } from 'react'
import MaterialLibrary from './MaterialLibrary'
import WorkspaceNavigation from './WorkspaceNavigation'
import { demoPlans } from './demoData'
import './App.css'
import './DemoApp.css'

export default function DemoApp() {
  const [workspace, setWorkspace] = useState('library')
  return <div className="static-demo">
    <div className="demo-banner" role="status">静态界面演示 · 示例数据 <a href="https://github.com/Lin-Ki-07/travel-agent-lab#快速开始" target="_blank" rel="noopener noreferrer">本地体验完整功能 ↗</a></div>
    <MaterialLibrary hidden={workspace !== 'library'} plans={demoPlans} onTrips={() => setWorkspace('trips')} />
    {workspace === 'trips' && <div className="demo-trip-workspace">
      <WorkspaceNavigation active="trips" onTrips={() => setWorkspace('trips')} onLibrary={() => setWorkspace('library')} />
      <main className="demo-trip-preview">
        <h1>青岛 · 三日旅行灵感</h1>
        <p>示例行程概览，可通过左侧导航浏览收藏资料。</p>
        {['第一天 · 沿海散步，留出休息和看日落的时间', '第二天 · 博物馆与街区漫步，场馆出发前再核对', '第三天 · 咖啡馆与自由活动，轻松结束旅程'].map(day => <article key={day}>{day}</article>)}
        <p>真实地图、行程生成和保存请在本地运行项目体验。</p>
      </main>
    </div>}
  </div>
}
