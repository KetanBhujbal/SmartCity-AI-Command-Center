import React, { useEffect, useState } from 'react'
import {
  fetchWorkers, createWorker, updateWorker, deactivateWorker, activateWorker,
  resetWorkerPassword, fetchWorkerStats, fetchWorkerAssignments,
} from '../api'
import { usePresence } from '../App'

// ── Status badge ──────────────────────────────────────────────────────────────
function StatusBadge({ s }) {
  const colors = {
    available: 'var(--low)',
    busy:      'var(--medium)',
    offline:   'var(--muted)',
  }
  return (
    <span className="badge" style={{ background: colors[s] || 'var(--muted)', color: '#fff' }}>
      {s}
    </span>
  )
}

// ── Worker Type Badge ─────────────────────────────────────────────────────────
function WorkerTypeBadge({ type }) {
  if (type === 'POTHOLE') {
    return (
      <span className="badge" style={{ background: 'rgba(37,99,235,0.14)', color: '#60a5fa', border: '1px solid rgba(59,130,246,0.35)' }}>
        🛣️ POTHOLE
      </span>
    )
  }
  if (type === 'WASTE') {
    return (
      <span className="badge" style={{ background: 'rgba(16,185,129,0.14)', color: '#34d399', border: '1px solid rgba(16,185,129,0.35)' }}>
        ♻️ WASTE
      </span>
    )
  }
  return (
    <span className="badge" style={{ background: 'rgba(245,158,11,0.15)', color: '#fbbf24', border: '1px solid rgba(245,158,11,0.35)' }}>
      ⚠ Unclassified
    </span>
  )
}

function LocationFreshnessCell({ worker }) {
  if (worker.latitude == null || worker.longitude == null) {
    return <span style={{ fontSize: 12, color: 'var(--muted)' }}>⚪ No GPS</span>
  }
  const age = worker.location_age_seconds
  const acc = worker.location_accuracy_m != null ? ` · ±${Math.round(worker.location_accuracy_m)}m` : ''
  const updatedText = worker.location_updated_at
    ? new Date(worker.location_updated_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })
    : 'Unknown'
  if (worker.location_fresh) {
    return (
      <div>
        <div style={{ fontSize: 12, fontWeight: 600, color: '#22c55e' }}>
          🟢 Fresh ({age != null ? `${age}s ago` : 'recent'}{acc})
        </div>
        <div style={{ fontSize: 11, color: 'var(--muted)' }}>{updatedText}</div>
      </div>
    )
  }
  return (
    <div>
      <div style={{ fontSize: 12, fontWeight: 600, color: '#f59e0b' }}>
        🟠 Stale ({age != null ? `${age}s ago` : '>120s'}{acc})
      </div>
      <div style={{ fontSize: 11, color: 'var(--muted)' }}>{updatedText}</div>
    </div>
  )
}

// ── Add/Edit Worker Modal ─────────────────────────────────────────────────────
function WorkerModal({ worker, onClose, onSaved }) {
  const isEdit = !!worker
  const [form, setForm] = useState({
    worker_id:           worker?.worker_id    || '',
    full_name:           worker?.full_name    || '',
    mobile:              worker?.mobile       || '',
    email:               worker?.email        || '',
    password:            '',
    area:                worker?.area         || '',
    worker_type:         worker?.worker_type  || (isEdit ? '' : 'POTHOLE'),
    latitude:            worker?.latitude     ?? '',
    longitude:           worker?.longitude    ?? '',
    specialization:      worker?.specialization || '',
    availability_status: worker?.availability_status || 'available',
    max_workload:        worker?.max_workload  || 5,
  })
  const [saving, setSaving] = useState(false)
  const [error,  setError]  = useState('')

  const set = (k, v) => setForm(f => ({ ...f, [k]: v }))

  async function handleSubmit(e) {
    e.preventDefault()
    setSaving(true); setError('')
    try {
      if (!form.worker_type) {
        setError('Please select a worker specialization (POTHOLE or WASTE).')
        setSaving(false)
        return
      }
      const payload = { ...form }
      if (payload.latitude  === '') payload.latitude  = null
      if (payload.longitude === '') payload.longitude = null
      if (isEdit && !payload.password) delete payload.password
      payload.max_workload = parseInt(payload.max_workload) || 5

      if (isEdit) await updateWorker(worker.id, payload)
      else        await createWorker(payload)
      onSaved()
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  const inputStyle = {
    width: '100%', background: 'var(--surface-2)', border: '1px solid var(--border)',
    borderRadius: 8, padding: '10px 14px', color: 'var(--text)', fontSize: 14,
    boxSizing: 'border-box',
  }
  const labelStyle = { display: 'block', fontSize: 12, color: 'var(--muted)', marginBottom: 4 }

  return (
    <div style={{
      position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.7)',
      display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 1000,
    }}>
      <div style={{
        background: 'var(--surface)', borderRadius: 16, padding: 32,
        width: 560, maxHeight: '90vh', overflowY: 'auto',
        boxShadow: '0 25px 60px rgba(0,0,0,0.5)',
      }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 24 }}>
          <h3 style={{ margin: 0, fontSize: 20, fontWeight: 700 }}>
            {isEdit ? '✏️ Edit Worker' : '➕ Add New Worker'}
          </h3>
          <button onClick={onClose} style={{ background: 'none', border: 'none', color: 'var(--muted)', fontSize: 20, cursor: 'pointer' }}>✕</button>
        </div>

        {error && (
          <div style={{ background: 'rgba(239,68,68,0.1)', border: '1px solid var(--high)', borderRadius: 8, padding: 12, marginBottom: 16, color: 'var(--high)', fontSize: 13 }}>
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit}>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 16 }}>
            <div>
              <label style={labelStyle}>Worker ID *</label>
              <input style={inputStyle} value={form.worker_id} onChange={e => set('worker_id', e.target.value)}
                placeholder="WRK-001" required disabled={isEdit} />
            </div>
            <div>
              <label style={labelStyle}>Full Name *</label>
              <input style={inputStyle} value={form.full_name} onChange={e => set('full_name', e.target.value)}
                placeholder="Rahul Patil" required />
            </div>
            <div>
              <label style={labelStyle}>Mobile *</label>
              <input style={inputStyle} value={form.mobile} onChange={e => set('mobile', e.target.value)}
                placeholder="9876543210" required />
            </div>
            <div>
              <label style={labelStyle}>Email *</label>
              <input type="email" style={inputStyle} value={form.email} onChange={e => set('email', e.target.value)}
                placeholder="worker@example.com" required />
            </div>
            <div>
              <label style={labelStyle}>{isEdit ? 'New Password (leave blank to keep)' : 'Password *'}</label>
              <input type="password" style={inputStyle} value={form.password} onChange={e => set('password', e.target.value)}
                placeholder="••••••••" required={!isEdit} />
            </div>
            <div>
              <label style={labelStyle}>Area / Zone *</label>
              <input style={inputStyle} value={form.area} onChange={e => set('area', e.target.value)}
                placeholder="Pune North" required />
            </div>
            <div>
              <label style={labelStyle}>Latitude (area center)</label>
              <input type="number" step="any" style={inputStyle} value={form.latitude}
                onChange={e => set('latitude', e.target.value)} placeholder="18.5204" />
            </div>
            <div>
              <label style={labelStyle}>Longitude (area center)</label>
              <input type="number" step="any" style={inputStyle} value={form.longitude}
                onChange={e => set('longitude', e.target.value)} placeholder="73.8567" />
            </div>
            <div>
              <label style={labelStyle}>Domain Specialization *</label>
              <select style={inputStyle} value={form.worker_type} onChange={e => set('worker_type', e.target.value)} required>
                {!form.worker_type && <option value="">-- Select Specialization --</option>}
                <option value="POTHOLE">POTHOLE (Road Maintenance)</option>
                <option value="WASTE">WASTE (Waste Management)</option>
              </select>
            </div>
            <div>
              <label style={labelStyle}>Role / Sub-skill Note</label>
              <input style={inputStyle} value={form.specialization} onChange={e => set('specialization', e.target.value)}
                placeholder="Asphalt patching / Hazardous crew" />
            </div>
            <div>
              <label style={labelStyle}>Availability</label>
              <select style={inputStyle} value={form.availability_status} onChange={e => set('availability_status', e.target.value)}>
                <option value="available">Available</option>
                <option value="busy">Busy</option>
                <option value="offline">Offline</option>
              </select>
            </div>
            <div>
              <label style={labelStyle}>Max Workload (jobs)</label>
              <input type="number" style={inputStyle} value={form.max_workload}
                onChange={e => set('max_workload', e.target.value)} min={1} max={50} />
            </div>
          </div>

          <div style={{ display: 'flex', gap: 12, marginTop: 24, justifyContent: 'flex-end' }}>
            <button type="button" onClick={onClose}
              style={{ padding: '10px 20px', borderRadius: 8, border: '1px solid var(--border)', background: 'none', color: 'var(--text)', cursor: 'pointer' }}>
              Cancel
            </button>
            <button type="submit" disabled={saving}
              style={{ padding: '10px 24px', borderRadius: 8, border: 'none', background: 'var(--primary)', color: '#fff', fontWeight: 600, cursor: 'pointer', opacity: saving ? 0.7 : 1 }}>
              {saving ? 'Saving…' : (isEdit ? 'Save Changes' : 'Create Worker')}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

// ── Reset Password Modal ──────────────────────────────────────────────────────
function ResetPwModal({ worker, onClose }) {
  const [newPw, setNewPw] = useState('')
  const [saving, setSaving] = useState(false)
  const [done, setDone] = useState(false)
  const [error, setError] = useState('')

  async function handleReset(e) {
    e.preventDefault()
    setSaving(true); setError('')
    try {
      await resetWorkerPassword(worker.id, newPw)
      setDone(true)
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <div style={{
      position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.7)',
      display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 1001,
    }}>
      <div style={{
        background: 'var(--surface)', borderRadius: 16, padding: 32,
        width: 400, boxShadow: '0 25px 60px rgba(0,0,0,0.5)',
      }}>
        <h3 style={{ marginTop: 0 }}>🔐 Reset Password — {worker.full_name}</h3>
        {done ? (
          <div style={{ color: 'var(--low)', marginBottom: 16 }}>✓ Password reset successfully.</div>
        ) : (
          <form onSubmit={handleReset}>
            {error && <div style={{ color: 'var(--high)', marginBottom: 12 }}>{error}</div>}
            <label style={{ display: 'block', fontSize: 12, color: 'var(--muted)', marginBottom: 4 }}>New Password</label>
            <input type="password"
              style={{ width: '100%', background: 'var(--surface-2)', border: '1px solid var(--border)', borderRadius: 8, padding: '10px 14px', color: 'var(--text)', boxSizing: 'border-box', marginBottom: 16 }}
              value={newPw} onChange={e => setNewPw(e.target.value)} required minLength={6} />
            <div style={{ display: 'flex', gap: 12, justifyContent: 'flex-end' }}>
              <button type="button" onClick={onClose} style={{ padding: '9px 18px', borderRadius: 8, border: '1px solid var(--border)', background: 'none', color: 'var(--text)', cursor: 'pointer' }}>Cancel</button>
              <button type="submit" disabled={saving} style={{ padding: '9px 18px', borderRadius: 8, border: 'none', background: 'var(--primary)', color: '#fff', fontWeight: 600, cursor: 'pointer' }}>
                {saving ? 'Resetting…' : 'Reset'}
              </button>
            </div>
          </form>
        )}
        {done && <button onClick={onClose} style={{ padding: '9px 18px', borderRadius: 8, border: 'none', background: 'var(--primary)', color: '#fff', cursor: 'pointer' }}>Close</button>}
      </div>
    </div>
  )
}

// ── Worker Stats Panel ────────────────────────────────────────────────────────
function WorkerStatsPanel({ workerId, onClose }) {
  const [stats, setStats]       = useState(null)
  const [history, setHistory]   = useState([])
  const [loading, setLoading]   = useState(true)

  useEffect(() => {
    Promise.all([fetchWorkerStats(workerId), fetchWorkerAssignments(workerId)])
      .then(([s, h]) => { setStats(s); setHistory(h) })
      .finally(() => setLoading(false))
  }, [workerId])

  return (
    <div style={{
      position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.7)',
      display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 1001,
    }}>
      <div style={{
        background: 'var(--surface)', borderRadius: 16, padding: 32,
        width: 640, maxHeight: '90vh', overflowY: 'auto',
        boxShadow: '0 25px 60px rgba(0,0,0,0.5)',
      }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 24 }}>
          <h3 style={{ margin: 0 }}>📊 Worker Performance</h3>
          <button onClick={onClose} style={{ background: 'none', border: 'none', color: 'var(--muted)', fontSize: 20, cursor: 'pointer' }}>✕</button>
        </div>
        {loading ? <div className="spinner-wrap"><div className="spinner" /></div> : (
          <>
            {stats && (
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 12, marginBottom: 24 }}>
                {[
                  { label: 'Active Jobs', value: stats.active_jobs, accent: 'var(--medium)' },
                  { label: 'Total Assigned', value: stats.total_assigned, accent: 'var(--primary)' },
                  { label: 'Completed', value: stats.total_completed, accent: 'var(--low)' },
                  { label: 'Avg Time (hrs)', value: stats.avg_completion_hours ?? '—', accent: 'var(--verified)' },
                ].map(m => (
                  <div key={m.label} className="metric-card" style={{ '--accent': m.accent }}>
                    <div className="metric-label">{m.label}</div>
                    <div className="metric-value" style={{ fontSize: 22 }}>{m.value}</div>
                  </div>
                ))}
              </div>
            )}
            <div className="card-title" style={{ marginBottom: 12 }}>Assignment History</div>
            <div className="table-wrap">
              <table>
                <thead><tr><th>Complaint</th><th>Assigned</th><th>Completed</th><th>Status</th></tr></thead>
                <tbody>
                  {history.length === 0 && (
                    <tr><td colSpan={4} style={{ textAlign: 'center', color: 'var(--muted)', padding: 24 }}>No assignments yet</td></tr>
                  )}
                  {history.map(h => (
                    <tr key={h.id}>
                      <td style={{ fontFamily: 'monospace', fontSize: 11 }}>{h.complaint_id?.substring(0, 8)}…</td>
                      <td style={{ fontSize: 12 }}>{h.assigned_at ? new Date(h.assigned_at).toLocaleDateString() : '—'}</td>
                      <td style={{ fontSize: 12 }}>{h.completed_at ? new Date(h.completed_at).toLocaleDateString() : '—'}</td>
                      <td><span className={`badge badge-${h.status}`}>{h.status?.replace('_', ' ')}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </div>
    </div>
  )
}

// ── Main Workers Page ─────────────────────────────────────────────────────────
export default function Workers() {
  const [workers,   setWorkers]   = useState([])
  const [loading,   setLoading]   = useState(true)
  const [error,     setError]     = useState('')
  const [showAdd,   setShowAdd]   = useState(false)
  const [editWorker, setEditWorker] = useState(null)
  const [resetWorker, setResetWorker] = useState(null)
  const [statsWorker, setStatsWorker] = useState(null)
  const [search,    setSearch]    = useState('')
  const [typeFilter, setTypeFilter] = useState('')

  const { presenceMap, getWorkerStatus } = usePresence()

  const load = () => {
    setLoading(true)
    fetchWorkers()
      .then(setWorkers)
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }

  useEffect(load, [])

  async function handleDeactivate(w) {
    if (!confirm(`Deactivate ${w.full_name}? They will be marked offline and cannot log in.`)) return
    try {
      await deactivateWorker(w.id)
      load()
    } catch (e) {
      alert(e.message)
    }
  }

  async function handleActivate(w) {
    if (!confirm(`Reactivate ${w.full_name}? They will be set to Available and can log in again.`)) return
    try {
      await activateWorker(w.id)
      load()
    } catch (e) {
      alert(e.message)
    }
  }

  const workersWithPresence = workers.map(w => {
    const ps = getWorkerStatus(w.id)
    return {
      ...w,
      presence_status:     ps.status                  ?? w.presence_status     ?? 'offline',
      availability_status: ps.availability_status     ?? w.availability_status ?? 'offline',
      last_seen:           ps.last_seen               ?? w.last_seen,
    }
  })

  const filtered = workersWithPresence.filter(w => {
    const matchesSearch = [w.full_name, w.worker_id, w.area, w.email].some(f =>
      f?.toLowerCase().includes(search.toLowerCase())
    )
    if (!matchesSearch) return false
    if (typeFilter === 'UNCLASSIFIED') return !w.worker_type
    if (typeFilter) return w.worker_type === typeFilter
    return true
  })

  if (loading) return <div className="spinner-wrap"><div className="spinner" /></div>

  return (
    <div>
      <p className="page-lead">Manage field workers, track assignments and performance.</p>

      {error && <div style={{ color: 'var(--high)', marginBottom: 16 }}>⚠ {error}</div>}

      {/* Stats banner */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(5,1fr)', gap: 16, marginBottom: 24 }}>
        {[
          { label: 'Total Workers', value: workers.length,                                                             accent: 'var(--primary)' },
          { label: 'Online Now',    value: workersWithPresence.filter(w => w.presence_status === 'online').length,     accent: '#22c55e' },
          { label: 'Available',     value: workersWithPresence.filter(w => w.availability_status === 'available').length, accent: 'var(--low)' },
          { label: 'Busy',          value: workersWithPresence.filter(w => w.availability_status === 'busy').length,      accent: 'var(--medium)' },
          { label: 'Offline',       value: workersWithPresence.filter(w => w.presence_status === 'offline').length,    accent: 'var(--muted)' },
        ].map(m => (
          <div key={m.label} className="metric-card" style={{ '--accent': m.accent }}>
            <div className="metric-label">{m.label}</div>
            <div className="metric-value">{m.value}</div>
          </div>
        ))}
      </div>

      {/* Toolbar */}
      <div className="card">
        <div style={{ display: 'flex', gap: 12, alignItems: 'center', marginBottom: 20, flexWrap: 'wrap' }}>
          <input
            placeholder="Search workers…"
            value={search}
            onChange={e => setSearch(e.target.value)}
            style={{
              flex: 1, minWidth: 200, background: 'var(--surface-2)', border: '1px solid var(--border)',
              borderRadius: 8, padding: '9px 14px', color: 'var(--text)', fontSize: 14,
            }}
          />
          <select
            aria-label="Filter by worker specialization"
            value={typeFilter}
            onChange={e => setTypeFilter(e.target.value)}
            style={{
              background: 'var(--surface-2)', border: '1px solid var(--border)',
              borderRadius: 8, padding: '9px 14px', color: 'var(--text)', fontSize: 13,
            }}
          >
            <option value="">All Specializations</option>
            <option value="POTHOLE">🛣️ Pothole Workers</option>
            <option value="WASTE">♻️ Waste Workers</option>
            <option value="UNCLASSIFIED">⚠ Unclassified</option>
          </select>
          <button
            onClick={() => setShowAdd(true)}
            style={{ padding: '9px 20px', borderRadius: 8, border: 'none', background: 'var(--primary)', color: '#fff', fontWeight: 600, cursor: 'pointer', whiteSpace: 'nowrap' }}>
            ➕ Add Worker
          </button>
        </div>

        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Worker</th>
                <th>ID</th>
                <th>Specialization</th>
                <th>Area</th>
                <th>Mobile</th>
                <th>Presence</th>
                <th>GPS Location</th>
                <th>Availability</th>
                <th>Workload</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {filtered.length === 0 && (
                <tr><td colSpan={10} style={{ textAlign: 'center', color: 'var(--muted)', padding: 32 }}>No workers found</td></tr>
              )}
              {filtered.map(w => (
                <tr key={w.id}>
                  <td>
                    <div style={{ fontWeight: 600, fontSize: 14 }}>{w.full_name}</div>
                    <div style={{ fontSize: 11, color: 'var(--muted)' }}>{w.email}</div>
                    {!w.is_active && (
                      <span style={{
                        display: 'inline-block', marginTop: 4,
                        fontSize: 10, fontWeight: 700, letterSpacing: '0.06em',
                        color: 'var(--high)', background: 'rgba(248,113,113,0.12)',
                        border: '1px solid rgba(248,113,113,0.3)',
                        borderRadius: 4, padding: '1px 6px',
                      }}>INACTIVE</span>
                    )}
                  </td>
                  <td>
                    <code style={{ fontSize: 12, background: 'var(--surface-2)', padding: '2px 8px', borderRadius: 4 }}>
                      {w.worker_id}
                    </code>
                  </td>
                  <td>
                    <WorkerTypeBadge type={w.worker_type} />
                    {w.specialization && (
                      <div style={{ fontSize: 11, color: 'var(--muted)', marginTop: 4 }}>{w.specialization}</div>
                    )}
                  </td>
                  <td style={{ fontSize: 13 }}>{w.area}</td>
                  <td style={{ fontSize: 13 }}>{w.mobile}</td>
                  <td>
                    {/* Presence (Online / Offline) */}
                    <span style={{
                      display: 'inline-flex', alignItems: 'center', gap: 5,
                      fontWeight: 600, fontSize: 12,
                      color: w.presence_status === 'online' ? '#22c55e' : 'var(--muted)',
                    }}>
                      <span style={{
                        width: 8, height: 8, borderRadius: '50%', flexShrink: 0,
                        background: w.presence_status === 'online' ? '#22c55e' : '#6b7280',
                        boxShadow: w.presence_status === 'online' ? '0 0 6px #22c55e88' : 'none',
                      }} />
                      {w.presence_status === 'online' ? 'Online' : 'Offline'}
                    </span>
                  </td>
                  <td><LocationFreshnessCell worker={w} /></td>
                  <td><StatusBadge s={w.availability_status} /></td>
                  <td>
                    <span style={{
                      fontWeight: 700, fontSize: 16,
                      color: w.active_jobs > 0 ? 'var(--medium)' : 'var(--muted)',
                    }}>{w.active_jobs} / {w.max_workload ?? 5}</span>
                  </td>
                  <td>
                    <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                      <button onClick={() => setStatsWorker(w.id)}
                        style={{ padding: '4px 10px', fontSize: 11, borderRadius: 6, border: '1px solid var(--border)', background: 'none', color: 'var(--text)', cursor: 'pointer' }}>
                        📊 Stats
                      </button>
                      <button onClick={() => setEditWorker(w)}
                        style={{ padding: '4px 10px', fontSize: 11, borderRadius: 6, border: '1px solid var(--border)', background: 'none', color: 'var(--text)', cursor: 'pointer' }}>
                        ✏️ Edit
                      </button>
                      <button onClick={() => setResetWorker(w)}
                        style={{ padding: '4px 10px', fontSize: 11, borderRadius: 6, border: '1px solid var(--border)', background: 'none', color: 'var(--text)', cursor: 'pointer' }}>
                        🔐 Reset PW
                      </button>
                      {w.is_active ? (
                        <button onClick={() => handleDeactivate(w)}
                          style={{ padding: '4px 10px', fontSize: 11, borderRadius: 6, border: '1px solid var(--high)', background: 'none', color: 'var(--high)', cursor: 'pointer' }}>
                          🚫 Deactivate
                        </button>
                      ) : (
                        <button onClick={() => handleActivate(w)}
                          style={{ padding: '4px 10px', fontSize: 11, borderRadius: 6, border: '1px solid var(--low)', background: 'rgba(52,211,153,0.08)', color: 'var(--low)', cursor: 'pointer', fontWeight: 600 }}>
                          ✅ Activate
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Modals */}
      {showAdd && (
        <WorkerModal
          onClose={() => setShowAdd(false)}
          onSaved={() => { setShowAdd(false); load() }}
        />
      )}
      {editWorker && (
        <WorkerModal
          worker={editWorker}
          onClose={() => setEditWorker(null)}
          onSaved={() => { setEditWorker(null); load() }}
        />
      )}
      {resetWorker && (
        <ResetPwModal worker={resetWorker} onClose={() => { setResetWorker(null); load() }} />
      )}
      {statsWorker && (
        <WorkerStatsPanel workerId={statsWorker} onClose={() => setStatsWorker(null)} />
      )}
    </div>
  )
}
