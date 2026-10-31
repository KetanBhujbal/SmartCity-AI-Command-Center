import React, { useEffect, useState, useCallback } from 'react'
import { fetchUsers } from '../api'
import { usePresence } from '../App'

const ROLE_COLORS = {
  admin: { bg: 'var(--role-admin-bg)', color: 'var(--role-admin-fg)', border: 'var(--role-admin-border)' },
  user:  { bg: 'var(--role-user-bg)', color: 'var(--role-user-fg)', border: 'var(--role-user-border)' },
}

/** Format an ISO last_seen timestamp as a human-readable relative time. */
function formatLastSeen(isoString) {
  if (!isoString) return ''
  try {
    const diff = Math.floor((Date.now() - new Date(isoString).getTime()) / 1000)
    if (diff < 60)   return `${diff}s ago`
    if (diff < 3600) return `${Math.floor(diff / 60)}m ago`
    if (diff < 86400)return `${Math.floor(diff / 3600)}h ago`
    return `${Math.floor(diff / 86400)}d ago`
  } catch { return '' }
}

function Avatar({ name, size = 38 }) {
  const initials = name
    ? name.split(' ').map(w => w[0]).slice(0, 2).join('').toUpperCase()
    : '?'
  return (
    <div style={{
      width: size, height: size, borderRadius: '50%', flexShrink: 0,
      background: 'var(--navy)',
      display: 'flex', alignItems: 'center', justifyContent: 'center',
      fontSize: size * 0.38, fontWeight: 700, color: '#fff',
    }}>{initials}</div>
  )
}

export default function Users() {
  const [users, setUsers]       = useState([])
  const [loading, setLoading]   = useState(true)
  const [error, setError]       = useState('')
  const [search, setSearch]     = useState('')
  const [roleFilter, setRoleFilter] = useState('')
  const [presenceFilter, setPresenceFilter] = useState('')  // '' | 'online' | 'offline'

  const { presenceMap, isOnline } = usePresence()

  useEffect(() => {
    fetchUsers()
      .then(setUsers)
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }, [])

  // Merge presence data — WebSocket updates override API response presence_status
  const usersWithPresence = users.map(u => ({
    ...u,
    presence_status: presenceMap[u.id]?.status ?? u.presence_status ?? 'offline',
    last_seen:       presenceMap[u.id]?.last_seen ?? u.last_seen,
  }))

  const filtered = usersWithPresence.filter(u => {
    const q = search.toLowerCase()
    const matchSearch = !q ||
      u.full_name?.toLowerCase().includes(q) ||
      u.email?.toLowerCase().includes(q) ||
      u.phone?.includes(q)
    const matchRole     = !roleFilter     || u.role === roleFilter
    const matchPresence = !presenceFilter || u.presence_status === presenceFilter
    return matchSearch && matchRole && matchPresence
  })

  const admins      = users.filter(u => u.role === 'admin').length
  const activeUsers = users.filter(u => u.is_active).length
  const onlineCount = usersWithPresence.filter(u => u.presence_status === 'online').length

  if (loading) return <div className="spinner-wrap"><div className="spinner"/></div>
  if (error)   return <div className="empty"><div className="empty-icon">⚠</div><p>{error}</p></div>

  return (
    <div>
      {/* ── Stats row ─────────────────────────────────────────── */}
      <div className="stat-strip">
        {[
          { label: 'Total users', value: users.length, color: 'var(--primary)' },
          { label: 'Active', value: activeUsers, color: 'var(--low)' },
          { label: 'Administrators', value: admins, color: 'var(--medium)' },
          { label: 'Online now', value: onlineCount, color: 'var(--low)' },
        ].map(s => (
          <div key={s.label} className="card" style={{ textAlign: 'center', padding: '16px' }}>
            <div style={{ fontSize: 28, fontWeight: 700, color: s.color }}>{s.value}</div>
            <div style={{ fontSize: 12, color: 'var(--muted)', marginTop: 2 }}>{s.label}</div>
          </div>
        ))}
      </div>

      {/* ── Filters ───────────────────────────────────────────── */}
      <div className="filter-bar" style={{ marginBottom: 16 }}>
        <input
          type="text"
          placeholder="🔍  Search by name, email or phone…"
          value={search}
          onChange={e => setSearch(e.target.value)}
          style={{ flex: 1, minWidth: 200 }}
        />
        <select value={roleFilter} onChange={e => setRoleFilter(e.target.value)}>
          <option value="">All Roles</option>
          <option value="admin">Admin</option>
          <option value="user">User</option>
        </select>
        <select value={presenceFilter} onChange={e => setPresenceFilter(e.target.value)}>
          <option value="">🟢 All Presence</option>
          <option value="online">🟢 Online</option>
          <option value="offline">⚫ Offline</option>
        </select>
        {(search || roleFilter || presenceFilter) && (
          <button className="btn btn-ghost" onClick={() => { setSearch(''); setRoleFilter(''); setPresenceFilter('') }}>
            ✕ Clear
          </button>
        )}
        <span style={{ marginLeft: 'auto', fontSize: 12, color: 'var(--muted)' }}>
          {filtered.length} of {users.length}
        </span>
      </div>

      {/* ── User Cards ────────────────────────────────────────── */}
      {filtered.length === 0 ? (
        <div className="empty">
          <div className="empty-icon">👤</div>
          <p>No users match your filters</p>
        </div>
      ) : (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(320px,1fr))', gap: 16 }}>
          {filtered.map(u => {
            const rc = ROLE_COLORS[u.role] || ROLE_COLORS.user
            const joined = u.created_at
              ? new Date(u.created_at).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })
              : '—'
            return (
              <div key={u.id} className="card" style={{
                border: u.role === 'admin' ? '1px solid var(--role-admin-border)' : undefined,
                background: u.role === 'admin'
                  ? 'var(--primary-s)'
                  : undefined,
                transition: 'transform 0.15s, box-shadow 0.15s',
              }}
                onMouseEnter={e => { e.currentTarget.style.transform = 'translateY(-2px)'; e.currentTarget.style.boxShadow = '0 8px 24px rgba(0,0,0,0.3)' }}
                onMouseLeave={e => { e.currentTarget.style.transform = ''; e.currentTarget.style.boxShadow = '' }}
              >
                {/* Header */}
                <div style={{ display: 'flex', gap: 14, alignItems: 'center', marginBottom: 16 }}>
                  <Avatar name={u.full_name} />
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div style={{ fontWeight: 700, fontSize: 15, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                      {u.full_name || 'Unnamed'}
                    </div>
                    <div style={{ fontSize: 12, color: 'var(--muted)', marginTop: 2, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                      {u.email}
                    </div>
                  </div>
                  <span style={{
                    padding: '3px 10px', borderRadius: 20, fontSize: 11, fontWeight: 700,
                    background: rc.bg, color: rc.color, border: `1px solid ${rc.border}`,
                    textTransform: 'uppercase', flexShrink: 0,
                  }}>
                    {u.role}
                  </span>
                </div>

                {/* Details */}
                <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                  {u.phone && (
                    <div style={{ display: 'flex', gap: 8, alignItems: 'center', fontSize: 13 }}>
                      <span style={{ color: 'var(--muted)', width: 20 }}>📞</span>
                      <a href={`tel:${u.phone}`} style={{ color: 'var(--primary)', textDecoration: 'none' }}>{u.phone}</a>
                    </div>
                  )}
                  <div style={{ display: 'flex', gap: 8, alignItems: 'center', fontSize: 13 }}>
                    <span style={{ color: 'var(--muted)', width: 20 }}>✉️</span>
                    <a href={`mailto:${u.email}`} style={{ color: 'var(--primary)', textDecoration: 'none' }}>{u.email}</a>
                  </div>
                  <div style={{ display: 'flex', gap: 8, alignItems: 'center', fontSize: 13 }}>
                    <span style={{ color: 'var(--muted)', width: 20 }}>📅</span>
                    <span style={{ color: 'var(--muted)' }}>Joined {joined}</span>
                  </div>
                  <div style={{ display: 'flex', gap: 8, alignItems: 'center', fontSize: 13 }}>
                    <span style={{ color: 'var(--muted)', width: 20 }}>{u.is_active ? '🟢' : '🔴'}</span>
                    <span style={{ color: u.is_active ? 'var(--low)' : 'var(--high)' }}>
                      {u.is_active ? 'Active' : 'Inactive'}
                    </span>
                  </div>
                  {/* Presence status — real-time via WebSocket */}
                  <div style={{ display: 'flex', gap: 8, alignItems: 'center', fontSize: 13 }}>
                    <span style={{ width: 20 }}>{u.presence_status === 'online' ? '🟢' : '⚫'}</span>
                    <span style={{
                      fontWeight: 600,
                      color: u.presence_status === 'online' ? '#22c55e' : 'var(--muted)'
                    }}>
                      {u.presence_status === 'online' ? 'Online' : 'Offline'}
                    </span>
                    {u.last_seen && u.presence_status !== 'online' && (
                      <span style={{ color: 'var(--muted)', fontSize: 11 }}>
                        &nbsp;· {formatLastSeen(u.last_seen)}
                      </span>
                    )}
                  </div>
                </div>

                {/* ID footer */}
                <div style={{ marginTop: 14, paddingTop: 10, borderTop: '1px solid var(--border)',
                  fontFamily: 'monospace', fontSize: 10, color: 'var(--muted)', wordBreak: 'break-all' }}>
                  {u.id}
                </div>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
