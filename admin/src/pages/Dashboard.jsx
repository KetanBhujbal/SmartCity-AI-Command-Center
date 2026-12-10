import React, { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
  PieChart, Pie, Cell, Legend,
} from 'recharts'
import { fetchSummary, fetchRecent, fetchByMonth, fetchMapMarkers } from '../api'
import { usePresence } from '../App'
import { WASTE_CATEGORIES, WASTE_CATEGORY_COLORS, wasteCategorySlug } from '../wasteConstants'

const SEV_COLORS = { low: '#15803D', medium: '#D97706', high: '#DC2626' }
const PRI_COLORS = { low: '#0EA5E9', medium: '#D97706', high: '#DC2626' }
const MONTHS = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec']

function MetricCard({ label, value, icon, accent }) {
  return (
    <div className="metric-card" style={{ '--accent': accent }}>
      <div className="metric-icon" aria-hidden="true">{icon}</div>
      <div className="metric-label">{label}</div>
      <div className="metric-value">{value ?? '—'}</div>
    </div>
  )
}

function SeverityBadge({ s }) {
  return <span className={`badge badge-${s}`}>{s}</span>
}
function StatusBadge({ s }) {
  return <span className={`badge badge-${s}`}>{s?.replace(/_/g, ' ')}</span>
}
function TypeBadge({ type }) {
  const isWaste = type === 'WASTE'
  return (
    <span className={`badge ${isWaste ? 'badge-type-waste' : 'badge-type-pothole'}`}>
      {isWaste ? 'WASTE' : 'POTHOLE'}
    </span>
  )
}

function MapPreview() {
  const ref = useRef(null)
  const mapRef = useRef(null)

  useEffect(() => {
    const L = window.L
    if (!L || !ref.current || mapRef.current) return undefined
    const map = L.map(ref.current, { zoomControl: false, attributionControl: false })
      .setView([20.5937, 78.9629], 4)
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '© OpenStreetMap',
    }).addTo(map)
    mapRef.current = map

    fetchMapMarkers({ complaintType: 'ALL' }).then(rows => {
      const pts = (rows || []).filter(r => r.latitude || r.longitude)
      const bounds = []
      pts.slice(0, 200).forEach(r => {
        const isWaste = r.complaint_type === 'WASTE'
        const color = isWaste
          ? (WASTE_CATEGORY_COLORS[r.waste_category] || '#059669')
          : (SEV_COLORS[r.severity] || '#1D4ED8')
        L.circleMarker([r.latitude, r.longitude], {
          radius: 6, color, weight: 2, fillColor: color, fillOpacity: 0.85,
        }).addTo(map)
        bounds.push([r.latitude, r.longitude])
      })
      if (bounds.length) map.fitBounds(bounds, { padding: [24, 24], maxZoom: 13 })
    }).catch(() => {})

    return () => { map.remove(); mapRef.current = null }
  }, [])

  return <div ref={ref} className="map-frame" role="img" aria-label="Map of reported complaints" />
}

export default function Dashboard() {
  const navigate = useNavigate()
  const { connected } = usePresence()
  const [summaryAll, setSummaryAll]         = useState(null)
  const [summaryPothole, setSummaryPothole] = useState(null)
  const [recent, setRecent]                 = useState([])
  const [monthly, setMonthly]               = useState([])
  const [loading, setLoading]               = useState(true)
  const [error, setError]                   = useState('')

  function load() {
    setLoading(true)
    setError('')
    Promise.all([
      fetchSummary('ALL'),
      fetchSummary('POTHOLE'),
      fetchRecent(8, 'ALL'),
      fetchByMonth('ALL'),
    ])
      .then(([allSum, potholeSum, rec, mon]) => {
        setSummaryAll(allSum)
        setSummaryPothole(potholeSum)
        setRecent(rec || [])
        setMonthly((mon || []).map(row => ({
          name: `${MONTHS[(row.month || 1) - 1]} ${row.year}`,
          count: row.count,
        })))
      })
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }

  useEffect(() => { load() }, [])

  if (loading) return <div className="spinner-wrap"><div className="spinner" role="status" aria-label="Loading overview" /></div>
  if (error) {
    return (
      <div className="empty">
        <div className="empty-icon">!</div>
        <p>{error}</p>
        <button className="btn btn-primary" style={{ marginTop: 12 }} onClick={load}>Retry</button>
      </div>
    )
  }

  const s = summaryAll
  const ps = summaryPothole || {}
  const status = s.by_status || {}
  const byType = s.by_complaint_type || {}
  const potholeCount = byType.POTHOLE ?? ps.total ?? 0
  const wasteCount = byType.WASTE ?? s.waste?.total ?? 0
  const wasteByCat = s.waste?.by_category || {}
  const severity = ps.by_severity || {}
  const priority = ps.by_priority || {}
  const w = s.workers || { total: 0, available: 0, busy: 0, offline: 0 }

  const sevData = [
    { name: 'Low', value: severity.low || 0 },
    { name: 'Medium', value: severity.medium || 0 },
    { name: 'High', value: severity.high || 0 },
  ].filter(d => d.value > 0)

  const priData = [
    { name: 'Low', value: priority.low || 0 },
    { name: 'Medium', value: priority.medium || 0 },
    { name: 'High', value: priority.high || 0 },
  ].filter(d => d.value > 0)

  const wasteCatData = WASTE_CATEGORIES.map(cat => ({
    name: cat,
    count: wasteByCat[cat] || 0,
    color: WASTE_CATEGORY_COLORS[cat],
  }))

  const reportMetrics = [
    { label: 'Total complaints', value: s.total, icon: '•', accent: 'var(--primary)' },
    { label: 'Pothole complaints', value: potholeCount, icon: '•', accent: 'var(--verified)' },
    { label: 'Waste complaints', value: wasteCount, icon: '•', accent: 'var(--low)' },
    { label: 'Newly submitted', value: status.pending, icon: '•', accent: 'var(--pending)' },
    { label: 'Verified', value: status.verified, icon: '•', accent: 'var(--verified)' },
    { label: 'Assigned', value: status.assigned, icon: '•', accent: 'var(--assigned)' },
    { label: 'In progress', value: status.in_progress, icon: '•', accent: 'var(--in-progress)' },
    { label: 'Awaiting verification', value: status.completed_by_worker, icon: '•', accent: 'var(--accent-text)' },
    { label: 'Resolved', value: status.resolved, icon: '•', accent: 'var(--resolved)' },
    { label: 'High severity (potholes)', value: severity.high ?? 0, icon: '•', accent: 'var(--high)' },
  ]
  const workerMetrics = [
    { label: 'Online workers', value: s.workers_online ?? 0, icon: '•', accent: 'var(--low)' },
    { label: 'Available', value: s.workers_available ?? w.available, icon: '•', accent: 'var(--low)' },
    { label: 'Busy', value: s.workers_busy ?? w.busy, icon: '•', accent: 'var(--medium)' },
    { label: 'Offline', value: w.offline, icon: '•', accent: 'var(--muted)' },
  ]

  const tooltip = {
    contentStyle: { background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: 8, fontSize: 13, color: 'var(--text)' },
    labelStyle: { color: 'var(--muted)' },
    itemStyle: { color: 'var(--text)' },
  }

  return (
    <div>
      <p className="page-lead">Live pothole &amp; waste complaint pipeline, worker presence, and the latest citizen reports.</p>

      <div className="section-label">
        Complaints
        <span className={`live-pill ${connected ? 'on' : 'off'}`}>{connected ? 'Live' : 'Polling'}</span>
      </div>
      <div className="metric-grid">
        {reportMetrics.map(m => <MetricCard key={m.label} {...m} />)}
      </div>

      <div className="section-label">Field crews</div>
      <div className="metric-grid cols-4">
        {workerMetrics.map(m => <MetricCard key={m.label} {...m} />)}
      </div>

      <div className="charts-grid" style={{ marginBottom: 16 }}>
        <div className="chart-card">
          <div className="chart-title">Complaint trend (all types)</div>
          {monthly.length === 0
            ? <div className="empty"><p>No dated complaints yet.</p></div>
            : (
              <ResponsiveContainer width="100%" height={220}>
                <BarChart data={monthly}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                  <XAxis dataKey="name" tick={{ fill: 'var(--muted)', fontSize: 12 }} axisLine={false} />
                  <YAxis allowDecimals={false} tick={{ fill: 'var(--muted)', fontSize: 12 }} axisLine={false} tickLine={false} />
                  <Tooltip {...tooltip} />
                  <Bar dataKey="count" fill="var(--primary)" radius={[6, 6, 0, 0]} name="Complaints" />
                </BarChart>
              </ResponsiveContainer>
            )}
        </div>
        <div className="chart-card">
          <div className="chart-title">Waste category distribution</div>
          {wasteCount === 0
            ? <div className="empty"><p>No waste complaints yet.</p></div>
            : (
              <ResponsiveContainer width="100%" height={220}>
                <BarChart data={wasteCatData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                  <XAxis dataKey="name" tick={{ fill: 'var(--muted)', fontSize: 11 }} axisLine={false} />
                  <YAxis allowDecimals={false} tick={{ fill: 'var(--muted)', fontSize: 12 }} axisLine={false} tickLine={false} />
                  <Tooltip {...tooltip} />
                  <Bar dataKey="count" radius={[6, 6, 0, 0]} name="Waste complaints">
                    {wasteCatData.map(d => <Cell key={d.name} fill={d.color} />)}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            )}
        </div>
      </div>

      <div className="charts-grid" style={{ marginBottom: 16 }}>
        <div className="chart-card">
          <div className="chart-title">Pothole severity distribution</div>
          {sevData.length === 0
            ? <div className="empty"><p>No pothole severity data yet.</p></div>
            : (
              <ResponsiveContainer width="100%" height={220}>
                <PieChart>
                  <Pie data={sevData} dataKey="value" nameKey="name" innerRadius={48} outerRadius={78}>
                    {sevData.map(d => <Cell key={d.name} fill={SEV_COLORS[d.name.toLowerCase()]} />)}
                  </Pie>
                  <Legend formatter={v => <span style={{ color: 'var(--text)', fontSize: 13 }}>{v}</span>} />
                  <Tooltip {...tooltip} />
                </PieChart>
              </ResponsiveContainer>
            )}
        </div>
        <div className="chart-card">
          <div className="chart-title">Pothole priority distribution</div>
          {priData.length === 0
            ? <div className="empty"><p>No pothole priority data yet.</p></div>
            : (
              <ResponsiveContainer width="100%" height={220}>
                <PieChart>
                  <Pie data={priData} dataKey="value" nameKey="name" innerRadius={48} outerRadius={78}>
                    {priData.map(d => <Cell key={d.name} fill={PRI_COLORS[d.name.toLowerCase()]} />)}
                  </Pie>
                  <Legend formatter={v => <span style={{ color: 'var(--text)', fontSize: 13 }}>{v}</span>} />
                  <Tooltip {...tooltip} />
                </PieChart>
              </ResponsiveContainer>
            )}
        </div>
      </div>

      <div className="split-2">
        <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
          <div className="card-title" style={{ padding: '16px 16px 0' }}>Recent reports</div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>ID</th><th>Type</th><th>Classification</th>
                  <th>Confidence</th><th>Status</th><th>Date</th>
                </tr>
              </thead>
              <tbody>
                {recent.length === 0 && (
                  <tr><td colSpan={6} style={{ textAlign: 'center', color: 'var(--muted)', padding: 32 }}>No complaints yet</td></tr>
                )}
                {recent.map(r => {
                  const isWaste = r.complaint_type === 'WASTE'
                  const conf = isWaste ? (r.waste_confidence ?? r.confidence ?? 0) : (r.confidence || 0)
                  return (
                    <tr key={r.id} onClick={() => navigate(`/reports/${r.id}`)}>
                      <td style={{ fontFamily: 'ui-monospace, monospace', fontSize: 12 }}>{r.id.substring(0, 8)}</td>
                      <td><TypeBadge type={r.complaint_type} /></td>
                      <td>
                        {isWaste ? (
                          <span className={`badge badge-waste-${wasteCategorySlug(r.waste_category)}`}>
                            {r.waste_category || 'Unclassified'}
                          </span>
                        ) : (
                          <SeverityBadge s={r.severity} />
                        )}
                      </td>
                      <td>{Math.round(conf * 100)}%</td>
                      <td><StatusBadge s={r.status} /></td>
                      <td style={{ color: 'var(--muted)', fontSize: 13 }}>{new Date(r.created_at).toLocaleString()}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </div>
        <div className="card">
          <div className="card-title" style={{ justifyContent: 'space-between' }}>
            Map preview
            <button className="btn btn-ghost" type="button" onClick={() => navigate('/map')}>Open map</button>
          </div>
          <MapPreview />
        </div>
      </div>
    </div>
  )
}
