import App from './App'
import './App.css'
import './DemoApp.css'

export default function DemoApp() {
  return <div className="static-demo">
    <div className="demo-banner" role="status">静态界面演示 · 示例数据 <a href="https://github.com/Lin-Ki-07/travel-agent-lab#快速开始" target="_blank" rel="noopener noreferrer">本地体验完整功能 ↗</a></div>
    <App />
  </div>
}
