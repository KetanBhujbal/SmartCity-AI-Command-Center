/**
 * Notifications.jsx — Admin Notification Center
 *
 * Shows the admin's incoming notifications (new complaints, repair completions).
 * Uses the same REST API as the mobile apps:
 *   GET    /api/v1/notifications/
 *   PATCH  /api/v1/notifications/{id}/read
 *   PATCH  /api/v1/notifications/read-all
 *   DELETE /api/v1/notifications/{id}
 */

import { useState, useEffect, useCallback } from 'react'

import { apiOrigin } from '../api'

const BASE = apiOrigin()

// ── Helpers ────────────────────────────────────────────────────────────────────

function getToken() {
  return localStorage.getItem('ph_token')
}

function authHeaders() {
  return { 'Authorization': `Bearer ${getToken()}`, 'Content-Type': 'application/json' }
}

function relativeTime(iso) {
  if (!iso) return ''
  const diff = Date.now() - new Date(iso).getTime()
  const min  = Math.floor(diff / 60000)
  const hr   = Math.floor(min  / 60)
  const day  = Math.floor(hr   / 24)
  if (min  < 1)  return 'Just now'
  if (min  < 60) return `${min}m ago`
  if (hr   < 24) return `${hr}h ago`
  if (day  < 7)  return `${day}d ago`
  return new Date(iso).toLocaleDateString()
}

function typeIcon(type) {
  const icons = {
    USER_COMPLAINT_SUBMITTED: '📬',
    ADMIN_NEW_COMPLAINT:      '🆕',
    USER_COMPLAINT_VERIFIED:  '✅',
    USER_WORKER_ASSIGNED:     '👷',
    WORKER_NEW_ASSIGNMENT:    '📋',
    USER_REPAIR_STARTED:      '🔧',
    USER_REPAIR_COMPLETED:    '🏁',
    ADMIN_REPAIR_COMPLETED:   '🏁',
    USER_COMPLAINT_RESOLVED:  '🎉',
    USER_REWORK_REQUIRED:     '🔄',
    WORKER_REWORK_REQUIRED:   '🔄',
    WORKER_ASSIGNMENT_REASSIGNED: '🔀',
    WORKER_ASSIGNMENT_CANCELLED:  '❌',
    ADMIN_HIGH_PRIORITY:      '🚨',
    ADMIN_WORKER_OFFLINE:     '📴',
    WORKER_ADMIN_UPDATE:      '📌',
  }
  return icons[type] || '🔔'
}

// ── NotificationCard ───────────────────────────────────────────────────────────

function NotificationCard({ notif, onRead, onDelete }) {
  const unread = !notif.is_read

  return (
    <div style={{
      background: unread ? 'var(--primary-s)' : 'var(--surface)',
      border: `1px solid ${unread ? '#BFDBFE' : 'var(--border)'}`,
      borderRadius: 12,
      padding: '14px 16px',
      display: 'flex',
      alignItems: 'flex-start',
      gap: 14,
      transition: 'background 0.2s',
      position: 'relative',
    }}>
      {/* Unread dot */}
      {unread && (
        <span style={{
          position: 'absolute', top: 14, right: 14,
          width: 8, height: 8, borderRadius: '50%',
          background: 'var(--primary)',
          boxShadow: '0 0 6px #1D4ED8',
        }}/>
      )}

      {/* Icon */}
      <span style={{ fontSize: 24, flexShrink: 0, lineHeight: 1.2 }}>
        {typeIcon(notif.notification_type)}
      </span>

      {/* Body */}
      <div style={{ flex: 1, minWidth: 0 }}>
        <div style={{
          fontWeight: unread ? 700 : 500,
          fontSize: 14,
          color: 'var(--text)',
          marginBottom: 2,
          whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis',
        }}>
          {notif.title}
        </div>
        <div style={{ fontSize: 12, color: 'var(--muted)', marginBottom: 6, lineHeight: 1.4 }}>
          {notif.message}
        </div>
        <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
          <span style={{ fontSize: 11, color: 'var(--muted)' }}>
            {relativeTime(notif.created_at)}
          </span>
          {notif.complaint_id && (
            <span style={{
              fontSize: 11, background: 'var(--primary-s)',
              color: 'var(--accent-text)', borderRadius: 4, padding: '1px 6px',
            }}>
              Complaint
            </span>
          )}
          {notif.assignment_id && (
            <span style={{
              fontSize: 11, background: '#22c55e22',
              color: '#22c55e', borderRadius: 4, padding: '1px 6px',
            }}>
              Assignment
            </span>
          )}
          {notif.push_status && (
            <span style={{ fontSize: 11, color: 'var(--muted)' }}>
              Push: {notif.push_status}
              {notif.push_status === 'accepted' ? ' (FCM accepted, device display not confirmed)' : ''}
            </span>
          )}
        </div>
      </div>

      {/* Actions */}
      <div style={{ display: 'flex', flexDirection: 'column', gap: 6, flexShrink: 0 }}>
        {unread && (
          <button
            onClick={() => onRead(notif.id)}
            style={{
              fontSize: 11, padding: '3px 8px', border: 'none', borderRadius: 6, cursor: 'pointer',
              background: 'var(--primary)', color: '#fff',
            }}
            title="Mark as read"
          >
            ✓ Read
          </button>
        )}
        <button
          onClick={() => onDelete(notif.id)}
          style={{
            fontSize: 11, padding: '3px 8px', border: 'none', borderRadius: 6, cursor: 'pointer',
            background: '#ef444422', color: '#ef4444',
          }}
          title="Delete"
        >
          🗑
        </button>
      </div>
    </div>
  )
}

// ── Main page ─────────────────────────────────────────────────────────────────

export default function Notifications() {
  const [notifications, setNotifications] = useState([])
  const [loading,       setLoading]       = useState(true)
  const [error,         setError]         = useState(null)
  const [filter,        setFilter]        = useState('all')   // all | unread
  const [unreadCount,   setUnreadCount]   = useState(0)

  // ── Fetch ──────────────────────────────────────────────────────────────────

  const fetchNotifications = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await fetch(`${BASE}/api/v1/notifications/?skip=0&limit=200&unread_only=false`, {
        headers: authHeaders(),
      })
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const data = await res.json()
      setNotifications(data)
      setUnreadCount(data.filter(n => !n.is_read).length)
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { fetchNotifications() }, [fetchNotifications])

  useEffect(() => {
    const token = getToken()
    if (!token) return undefined
    const origin = apiOrigin() || window.location.origin
    const url = new URL(origin)
    const proto = url.protocol === 'https:' ? 'wss' : 'ws'
    const socket = new WebSocket(`${proto}://${url.host}/ws/notifications?token=${encodeURIComponent(token)}`)
    socket.onmessage = (event) => {
      try {
        const payload = JSON.parse(event.data)
        if (payload.event === 'notification') fetchNotifications()
      } catch {
        // keepalive text is ignored
      }
    }
    const ping = setInterval(() => {
      if (socket.readyState === WebSocket.OPEN) socket.send('ping')
    }, 30000)
    return () => {
      clearInterval(ping)
      socket.close()
    }
  }, [fetchNotifications])

  // ── Actions ────────────────────────────────────────────────────────────────

  async function markRead(id) {
    try {
      await fetch(`${BASE}/api/v1/notifications/${id}/read`, {
        method: 'PATCH', headers: authHeaders(),
      })
      setNotifications(prev => prev.map(n => n.id === id ? { ...n, is_read: true } : n))
      setUnreadCount(c => Math.max(0, c - 1))
    } catch { /* silent */ }
  }

  async function markAllRead() {
    try {
      await fetch(`${BASE}/api/v1/notifications/read-all`, {
        method: 'PATCH', headers: authHeaders(),
      })
      setNotifications(prev => prev.map(n => ({ ...n, is_read: true })))
      setUnreadCount(0)
    } catch { /* silent */ }
  }

  async function deleteNotif(id) {
    try {
      await fetch(`${BASE}/api/v1/notifications/${id}`, {
        method: 'DELETE', headers: authHeaders(),
      })
      setNotifications(prev => {
        const removed = prev.find(n => n.id === id)
        if (removed && !removed.is_read) setUnreadCount(c => Math.max(0, c - 1))
        return prev.filter(n => n.id !== id)
      })
    } catch { /* silent */ }
  }

  // ── Filter ─────────────────────────────────────────────────────────────────

  const visible = filter === 'unread'
    ? notifications.filter(n => !n.is_read)
    : notifications

  // ── Render ─────────────────────────────────────────────────────────────────

  return (
    <div style={{ maxWidth: 720, margin: '0 auto' }}>

      {/* Header row */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 20, flexWrap: 'wrap' }}>
        <h2 style={{ flex: 1, margin: 0, fontSize: 20 }}>
          🔔 Notifications
          {unreadCount > 0 && (
            <span style={{
              marginLeft: 10, background: 'var(--primary)',
              color: '#fff', borderRadius: 12, padding: '1px 8px', fontSize: 12,
            }}>
              {unreadCount}
            </span>
          )}
        </h2>

        {/* Filter toggle */}
        <div style={{ display: 'flex', gap: 6 }}>
          {['all', 'unread'].map(f => (
            <button
              key={f}
              onClick={() => setFilter(f)}
              style={{
                padding: '4px 12px', border: 'none', borderRadius: 20, cursor: 'pointer',
                fontSize: 12,
                background: filter === f ? 'var(--primary)' : 'var(--surface)',
                color: filter === f ? '#fff' : 'var(--muted)',
              }}
            >
              {f.charAt(0).toUpperCase() + f.slice(1)}
            </button>
          ))}
        </div>

        {/* Actions */}
        {unreadCount > 0 && (
          <button
            onClick={markAllRead}
            style={{
              padding: '4px 12px', border: '1px solid var(--border, #2a2a3a)',
              borderRadius: 20, cursor: 'pointer', fontSize: 12,
              background: 'transparent', color: 'var(--muted)',
            }}
          >
            ✓ Mark all read
          </button>
        )}
        <button
          onClick={fetchNotifications}
          style={{
            padding: '4px 12px', border: '1px solid var(--border, #2a2a3a)',
            borderRadius: 20, cursor: 'pointer', fontSize: 12,
            background: 'transparent', color: 'var(--muted)',
          }}
        >
          ↻ Refresh
        </button>
      </div>

      {/* States */}
      {loading && (
        <div style={{ textAlign: 'center', color: 'var(--muted)', padding: 40 }}>
          Loading notifications…
        </div>
      )}
      {error && (
        <div style={{ textAlign: 'center', color: '#ef4444', padding: 40 }}>
          Error: {error}
        </div>
      )}

      {/* List */}
      {!loading && !error && visible.length === 0 && (
        <div style={{ textAlign: 'center', color: 'var(--muted)', padding: 60, fontSize: 14 }}>
          🎉 No {filter === 'unread' ? 'unread ' : ''}notifications
        </div>
      )}

      <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
        {visible.map(notif => (
          <NotificationCard
            key={notif.id}
            notif={notif}
            onRead={markRead}
            onDelete={deleteNotif}
          />
        ))}
      </div>

    </div>
  )
}
