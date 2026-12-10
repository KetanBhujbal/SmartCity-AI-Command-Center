import React, { useEffect, useState } from 'react'
import { fetchMe } from '../api'

function Avatar({ name }) {
  const initials = name
    ? name.split(' ').map(w => w[0]).slice(0, 2).join('').toUpperCase()
    : 'A'
  return (
    <div style={{
      width: 88, height: 88, borderRadius: '50%',
      background: 'var(--navy)',
      display: 'flex', alignItems: 'center', justifyContent: 'center',
      fontSize: 32, fontWeight: 700, color: '#fff',
      boxShadow: '0 0 0 4px rgba(29, 78, 216, 0.25)',
      margin: '0 auto 20px',
      flexShrink: 0,
    }}>
      {initials}
    </div>
  )
}

function InfoRow({ label, value, mono }) {
  return (
    <div style={{
      display: 'flex', justifyContent: 'space-between', alignItems: 'center',
      padding: '12px 0', borderBottom: '1px solid var(--border)',
    }}>
      <span style={{ color: 'var(--muted)', fontSize: 13 }}>{label}</span>
      <span style={{ fontWeight: 500, fontFamily: mono ? 'monospace' : undefined, fontSize: 13 }}>
        {value || '—'}
      </span>
    </div>
  )
}

export default function Profile() {
  const [me, setMe]         = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError]   = useState('')

  useEffect(() => {
    fetchMe()
      .then(setMe)
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }, [])

  if (loading) return <div className="spinner-wrap"><div className="spinner" /></div>
  if (error)   return <div className="empty"><div className="empty-icon">⚠</div><p>{error}</p></div>
  if (!me)     return null

  const joinedDate = me.created_at
    ? new Date(me.created_at).toLocaleDateString('en-IN', { day: 'numeric', month: 'long', year: 'numeric' })
    : '—'

  return (
    <div style={{ maxWidth: 720, margin: '0 auto' }}>

      {/* ── Profile Hero Card ──────────────────────────────────── */}
      <div className="card" style={{
        background: 'var(--surface)',
        border: '1px solid var(--border)',
        textAlign: 'center',
        padding: '40px 32px 32px',
        marginBottom: 24,
      }}>
        <Avatar name={me.full_name} />

        <h2 style={{ margin: 0, fontSize: 24, fontWeight: 700 }}>{me.full_name}</h2>
        <p style={{ color: 'var(--muted)', margin: '6px 0 16px', fontSize: 14 }}>{me.email}</p>

        {/* Role badge */}
        <span style={{
          display: 'inline-block',
          padding: '4px 16px',
          borderRadius: 20,
          fontSize: 12,
          fontWeight: 700,
          background: 'var(--primary-s)',
          color: 'var(--primary)',
          border: '1px solid var(--info-border)',
          letterSpacing: '0.05em',
          textTransform: 'uppercase',
        }}>
          {me.role === 'admin' ? '🛡 Administrator' : '👤 User'}
        </span>
      </div>

      {/* ── Account Details ────────────────────────────────────── */}
      <div className="card" style={{ marginBottom: 24 }}>
        <div className="card-title">🪪 Account Details</div>
        <InfoRow label="Full Name"   value={me.full_name} />
        <InfoRow label="Email"       value={me.email} />
        <InfoRow label="Mobile"      value={me.phone} />
        <InfoRow label="Role"        value={me.role?.charAt(0).toUpperCase() + me.role?.slice(1)} />
        <InfoRow label="Account ID"  value={me.id} mono />
        <InfoRow label="Member Since" value={joinedDate} />
        <InfoRow label="Status"      value={me.is_active ? '✅ Active' : '❌ Inactive'} />
      </div>

      {/* ── System Info ────────────────────────────────────────── */}
      <div className="card" style={{ marginBottom: 24 }}>
        <div className="card-title">⚙️ System Info</div>
        <InfoRow label="Platform" value="SmartCity AI Command Center" />
        <InfoRow label="API" value="Same-origin /api/v1, or VITE_API_URL when the API is hosted separately" />
        <InfoRow label="Auth" value="JWT bearer token" />
        <InfoRow label="Detection" value="YOLOv8 pothole & MobileNetV2 waste models" />
        <InfoRow label="Map" value="Leaflet and OpenStreetMap" />
      </div>

      {/* ── Quick Links ────────────────────────────────────────── */}
      <div className="card">
        <div className="card-title">🔗 Quick Links</div>
        <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap', marginTop: 8 }}>
          {[
            { label: 'API docs', href: '/docs' },
            { label: 'Health', href: '/health' },
            { label: 'Map', href: '/map' },
            { label: 'Analytics', href: '/analytics' },
            { label: 'Citizens', href: '/users' },
          ].map(l => (
            <a key={l.label} href={l.href}
              target={l.href.startsWith('http') ? '_blank' : undefined}
              rel="noreferrer"
              className="btn btn-ghost"
              style={{ textDecoration: 'none', fontSize: 13 }}>
              {l.label}
            </a>
          ))}
        </div>
      </div>

    </div>
  )
}
