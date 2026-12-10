import React, { useState, useEffect, createContext, useContext } from 'react'
import { BrowserRouter, Routes, Route, Navigate, NavLink, useNavigate, useLocation } from 'react-router-dom'
import './index.css'
import { isLoggedIn, logout, fetchMe, fetchUnreadCount } from './api'
import usePresenceWebSocket from './usePresenceWebSocket'
import Login         from './pages/Login'
import Dashboard     from './pages/Dashboard'
import MapPage       from './pages/MapPage'
import Reports       from './pages/Reports'
import ReportDetail  from './pages/ReportDetail'
import Analytics     from './pages/Analytics'
import Profile       from './pages/Profile'
import Users         from './pages/Users'
import Workers       from './pages/Workers'
import Notifications from './pages/Notifications'
import { ThemeSwitch } from './theme'

export const PresenceContext = createContext({
  presenceMap:      {},
  connected:        false,
  wsAvailable:      false,
  isOnline:         () => false,
  getWorkerStatus:  () => ({ status: 'offline', availability_status: null, last_seen: null }),
})

export function usePresence() {
  return useContext(PresenceContext)
}

const NAV = [
  { to: '/',              label: 'Overview',       icon: '⌂' },
  { to: '/reports',       label: 'Complaints',     icon: '☰' },
  { to: '/workers',       label: 'Workers',        icon: '⚒' },
  { to: '/map',           label: 'Map',            icon: '◎' },
  { to: '/analytics',     label: 'Analytics',      icon: '▴' },
  { to: '/users',         label: 'Citizens',       icon: '○' },
  { to: '/notifications', label: 'Notifications',  icon: '🔔' },
  { to: '/profile',       label: 'Profile',        icon: '●' },
]

function titleFor(pathname) {
  if (pathname.startsWith('/reports/')) return 'Complaint detail'
  const hit = NAV.find(n => n.to === pathname)
  return hit?.label || 'Operations'
}

function WsStatusDot({ connected, wsAvailable }) {
  const title = connected
    ? 'Live updates connected'
    : wsAvailable
      ? 'Reconnecting'
      : 'Polling every 30 seconds'
  return (
    <span
      title={title}
      aria-label={title}
      style={{
        display: 'inline-block',
        width: 8, height: 8, borderRadius: '50%',
        background: connected ? '#22C55E' : '#F59E0B',
        flexShrink: 0,
      }}
    />
  )
}

function Sidebar({ adminName, open, collapsed, onNavigate }) {
  const navigate = useNavigate()
  const { connected, wsAvailable } = usePresence()
  const initials = adminName
    ? adminName.split(' ').map(w => w[0]).slice(0, 2).join('').toUpperCase()
    : 'A'

  return (
    <aside className={`sidebar${open ? ' open' : ''}${collapsed ? ' collapsed' : ''}`}>
      <div className="sidebar-logo">
        <div className="brand-mark" aria-hidden="true">SC</div>
        <div className="brand-copy">
          <h1>SmartCity</h1>
          <p>
            AI Command Center
            <WsStatusDot connected={connected} wsAvailable={wsAvailable} />
          </p>
        </div>
      </div>

      <nav className="sidebar-nav" aria-label="Primary">
        {NAV.map(n => (
          <NavLink
            key={n.to}
            to={n.to}
            end={n.to === '/'}
            title={n.label}
            onClick={onNavigate}
            className={({ isActive }) => `nav-item${isActive ? ' active' : ''}`}
          >
            <span className="nav-icon" aria-hidden="true">{n.icon}</span>
            <span className="nav-label">{n.label}</span>
          </NavLink>
        ))}
      </nav>

      <div className="sidebar-footer">
        <NavLink to="/profile" className="user-chip" title={adminName || 'Administrator'} onClick={onNavigate}>
          <div className="avatar" aria-hidden="true">{initials}</div>
          <div className="user-meta">
            <strong>{adminName || 'Administrator'}</strong>
            <span>Administrator</span>
          </div>
        </NavLink>
        <button className="nav-item" type="button" onClick={() => { logout(); navigate('/login') }}>
          <span className="nav-icon" aria-hidden="true">↪</span>
          <span className="nav-label">Sign out</span>
        </button>
      </div>
    </aside>
  )
}

function Layout({ title, children, unread, setUnread }) {
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem('rd_nav') === '1')
  const [open, setOpen] = useState(false)
  const [adminName, setAdminName] = useState('')
  const [adminEmail, setAdminEmail] = useState('')
  const location = useLocation()
  const pageTitle = titleFor(location.pathname) || title

  useEffect(() => {
    document.title = `${pageTitle} — SmartCity AI Command Center`
  }, [pageTitle])

  useEffect(() => {
    fetchMe().then(me => {
      setAdminName(me?.full_name || '')
      setAdminEmail(me?.email || '')
    }).catch(() => {})
    let stop = false
    async function loadUnread() {
      try {
        const data = await fetchUnreadCount()
        if (!stop) setUnread(data?.count || 0)
      } catch { /* keep the last count */ }
    }
    loadUnread()
    const timer = setInterval(loadUnread, 60000)
    return () => { stop = true; clearInterval(timer) }
  }, [setUnread])

  function toggleCollapse() {
    setCollapsed(v => {
      localStorage.setItem('rd_nav', v ? '0' : '1')
      return !v
    })
  }

  return (
    <div className={`layout${collapsed ? ' collapsed' : ''}`}>
      <div className={`sidebar-backdrop${open ? ' show' : ''}`} onClick={() => setOpen(false)} />
      <Sidebar
        adminName={adminName}
        open={open}
        collapsed={collapsed}
        onNavigate={() => setOpen(false)}
      />
      <main className="main">
        <header className="topbar">
          <button className="menu-btn" type="button" aria-label="Open navigation" onClick={() => setOpen(true)}>☰</button>
          <button className="icon-btn" type="button" aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'} onClick={toggleCollapse}>
            {collapsed ? '»' : '«'}
          </button>
          <div className="crumbs">
            <p>SmartCity AI Command Center / {pageTitle}</p>
            <h2>{pageTitle}</h2>
          </div>
          <div className="topbar-actions">
            <ThemeSwitch />
            <span className="topbar-chip">{adminEmail || 'Administrator'}</span>
            <NavLink to="/notifications" className="icon-btn" aria-label={`Notifications${unread ? `, ${unread} unread` : ''}`}>
              🔔
              {unread > 0 && <span className="notif-count">{unread > 99 ? '99+' : unread}</span>}
            </NavLink>
          </div>
        </header>
        <div className="page-content">{children}</div>
      </main>
    </div>
  )
}

function PrivateRoute({ children }) {
  return isLoggedIn() ? children : <Navigate to="/login" replace />
}

export default function App() {
  const [unread, setUnread] = useState(0)
  const presence = usePresenceWebSocket(isLoggedIn())

  function W(title, Component) {
    return (
      <PrivateRoute>
        <Layout title={title} unread={unread} setUnread={setUnread}>
          <Component />
        </Layout>
      </PrivateRoute>
    )
  }

  return (
    <PresenceContext.Provider value={presence}>
      <BrowserRouter>
        <Routes>
          <Route path="/login"           element={<Login />} />
          <Route path="/"                element={W('Overview',        Dashboard)}     />
          <Route path="/reports"         element={W('Complaints',      Reports)}       />
          <Route path="/reports/:id"     element={W('Complaint detail', ReportDetail)} />
          <Route path="/workers"         element={W('Workers',         Workers)}       />
          <Route path="/map"             element={W('Map',             MapPage)}       />
          <Route path="/analytics"       element={W('Analytics',       Analytics)}     />
          <Route path="/users"           element={W('Citizens',        Users)}         />
          <Route path="/notifications"   element={W('Notifications',   Notifications)} />
          <Route path="/profile"         element={W('Profile',         Profile)}       />
          <Route path="*"                element={<Navigate to="/" replace />}         />
        </Routes>
      </BrowserRouter>
    </PresenceContext.Provider>
  )
}

export { Layout }
