import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import App from './App.tsx'
import DemoApp from './DemoApp'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    {import.meta.env.VITE_STATIC_DEMO === 'true' ? <DemoApp /> : <App />}
  </StrictMode>,
)
