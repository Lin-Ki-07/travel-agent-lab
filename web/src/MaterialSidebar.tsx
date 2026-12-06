import { useEffect, useRef, useState, type CSSProperties, type PointerEvent, type ReactNode } from 'react'
import './MaterialSidebar.css'

const OPEN_WIDTH = 248

export default function MaterialSidebar({ children, onTrips }: { children: ReactNode; onTrips: () => void }) {
  const [width, setWidth] = useState(0)
  const position = useRef(0)
  const target = useRef(0)
  const animation = useRef(0)
  const drag = useRef<{ id: number; x: number; width: number } | null>(null)
  const moved = useRef(false)

  useEffect(() => () => cancelAnimationFrame(animation.current), [])

  function update(value: number) {
    position.current = value
    setWidth(value)
  }

  function settle(destination: number) {
    cancelAnimationFrame(animation.current)
    target.current = destination
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      update(destination)
      return
    }
    let velocity = 0
    let previous = performance.now()
    function step(now: number) {
      const dt = Math.min((now - previous) / 1000, 0.032)
      previous = now
      velocity += ((destination - position.current) * 420 - velocity * 38) * dt
      const next = position.current + velocity * dt
      if (Math.abs(destination - next) < 0.2 && Math.abs(velocity) < 1) {
        update(destination)
        return
      }
      update(next)
      animation.current = requestAnimationFrame(step)
    }
    animation.current = requestAnimationFrame(step)
  }

  function finish(event: PointerEvent<HTMLButtonElement>, cancelled = false) {
    if (drag.current?.id !== event.pointerId) return
    drag.current = null
    if (event.currentTarget.hasPointerCapture(event.pointerId)) event.currentTarget.releasePointerCapture(event.pointerId)
    settle(cancelled ? target.current : position.current >= OPEN_WIDTH / 2 ? OPEN_WIDTH : 0)
  }

  return <>
    <nav className="ml-rail" aria-label="工作空间">
      <span className="ml-rail-brand">旅</span>
      <button title="我的旅程" aria-label="我的旅程" onClick={onTrips}><img src="/icons/trips.svg" alt="" /></button>
      <button className="active" title="资料收藏" aria-label="资料收藏" aria-current="page" onClick={() => settle(target.current ? 0 : OPEN_WIDTH)}><img src="/icons/materials.svg" alt="" /></button>
    </nav>
    <div className="ml-folder-shell" style={{ width: Math.max(0, width) }}>
      <aside className="ml-sidebar" id="material-folders" inert={width < OPEN_WIDTH / 2} aria-label="资料文件夹">{children}</aside>
    </div>
    <button className="ml-sidebar-handle" aria-label="展开或收起文件夹" aria-expanded={width >= OPEN_WIDTH / 2} aria-controls="material-folders"
      style={{ '--sidebar-width': `${Math.max(0, width)}px` } as CSSProperties}
      onPointerDown={event => {
        if (event.button !== 0 || drag.current) return
        cancelAnimationFrame(animation.current)
        moved.current = false
        drag.current = { id: event.pointerId, x: event.clientX, width: position.current }
        event.currentTarget.setPointerCapture(event.pointerId)
      }}
      onPointerMove={event => {
        const start = drag.current
        if (!start || start.id !== event.pointerId) return
        const delta = event.clientX - start.x
        if (Math.abs(delta) > 3) moved.current = true
        const next = start.width + delta
        update(next < 0 ? 0 : next > OPEN_WIDTH ? OPEN_WIDTH + (next - OPEN_WIDTH) * 0.12 : next)
      }}
      onPointerUp={event => finish(event)} onPointerCancel={event => finish(event, true)}
      onLostPointerCapture={event => finish(event, true)}
      onClick={() => { if (!moved.current) settle(target.current ? 0 : OPEN_WIDTH); moved.current = false }}
      onKeyDown={event => {
        if (event.key === 'ArrowRight' || event.key === 'ArrowLeft') {
          event.preventDefault()
          settle(event.key === 'ArrowRight' ? OPEN_WIDTH : 0)
        }
      }}><span /></button>
  </>
}
