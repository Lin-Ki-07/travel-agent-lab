import './MaterialSidebar.css'

interface WorkspaceNavigationProps {
  active: 'trips' | 'library'
  onTrips: () => void
  onLibrary: () => void
}

export default function WorkspaceNavigation({ active, onTrips, onLibrary }: WorkspaceNavigationProps) {
  return <nav className="ml-rail" aria-label="工作空间">
    <button className={active === 'trips' ? 'active' : undefined} title="我的旅程" aria-label="我的旅程" aria-current={active === 'trips' ? 'page' : undefined} onClick={onTrips}><img src={`${import.meta.env.BASE_URL}icons/trips.svg`} alt="" /></button>
    <button className={active === 'library' ? 'active' : undefined} title="资料收藏" aria-label="资料收藏" aria-current={active === 'library' ? 'page' : undefined} onClick={onLibrary}><img src={`${import.meta.env.BASE_URL}icons/materials.svg`} alt="" /></button>
  </nav>
}
