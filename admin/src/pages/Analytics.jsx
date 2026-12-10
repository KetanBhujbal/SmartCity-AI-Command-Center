import React, { useEffect, useState } from 'react'
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
  PieChart, Pie, Cell, Legend
} from 'recharts'
import { fetchSummary, fetchByMonth, fetchWorkerPerformance } from '../api'
import { WASTE_CATEGORIES, WASTE_CATEGORY_COLORS } from '../wasteConstants'

const MONTH_NAMES = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec']
const SEV_COLORS    = ['#22C55E', '#F59E0B', '#EF4444']
const PRI_COLORS    = ['#0EA5E9', '#F59E0B', '#EF4444']
const STATUS_COLORS = ['#64748B', '#3B82F6', '#8B5CF6', '#F59E0B', '#0EA5E9', '#22C55E']

function PieLabel({ cx, cy, midAngle, innerRadius, outerRadius, percent }) {
  if (percent < 0.05) return null
  const RADIAN = Math.PI / 180
  const r = innerRadius + (outerRadius - innerRadius) * 0.5
  const x = cx + r * Math.cos(-midAngle * RADIAN)
  const y = cy + r * Math.sin(-midAngle * RADIAN)
  return (
    <text x={x} y={y} fill="white" textAnchor="middle" dominantBaseline="central" fontSize={12} fontWeight={600}>
      {`${(percent * 100).toFixed(0)}%`}
    </text>
  )
}

export default function Analytics() {
  const [summaryAll, setSummaryAll]         = useState(null)
  const [summaryPothole, setSummaryPothole] = useState(null)
  const [monthly, setMonthly]               = useState([])
  const [workers, setWorkers]               = useState([])
  const [loading, setLoading]               = useState(true)
  const [error, setError]                   = useState('')

  useEffect(() => {
    Promise.all([
      fetchSummary('ALL'),
      fetchSummary('POTHOLE'),
      fetchByMonth('ALL'),
      fetchWorkerPerformance(),
    ])
      .then(([allSum, potholeSum, m, w]) => {
        setSummaryAll(allSum)
        setSummaryPothole(potholeSum)
        setMonthly((m || []).map(r => ({
          name: `${MONTH_NAMES[r.month - 1]} ${r.year}`,
          count: r.count
        })))
        setWorkers(Array.isArray(w) ? w : [])
      })
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }, [])

  if (loading) return <div className="spinner-wrap"><div className="spinner"/></div>
  if (error)   return <div className="empty"><div className="empty-icon">⚠</div><p>{error}</p></div>

  const byType = summaryAll.by_complaint_type || {}
  const potholeTotal = byType.POTHOLE ?? summaryPothole.total ?? 0
  const wasteTotal = byType.WASTE ?? summaryAll.waste?.total ?? 0
  const wasteByCat = summaryAll.waste?.by_category || {}

  const sevData = [
    { name: 'Low',    value: summaryPothole.by_severity?.low || 0 },
    { name: 'Medium', value: summaryPothole.by_severity?.medium || 0 },
    { name: 'High',   value: summaryPothole.by_severity?.high || 0 },
  ].filter(d => d.value > 0)

  const priData = [
    { name: 'Low',    value: summaryPothole.by_priority?.low || 0 },
    { name: 'Medium', value: summaryPothole.by_priority?.medium || 0 },
    { name: 'High',   value: summaryPothole.by_priority?.high || 0 },
  ].filter(d => d.value > 0)

  const wasteCatData = WASTE_CATEGORIES.map(cat => ({
    name: cat,
    count: wasteByCat[cat] || 0,
    color: WASTE_CATEGORY_COLORS[cat],
  }))

  const statusData = [
    { name: 'Pending',              value: summaryAll.by_status?.pending || 0 },
    { name: 'Verified',             value: summaryAll.by_status?.verified || 0 },
    { name: 'Assigned',             value: summaryAll.by_status?.assigned || 0 },
    { name: 'In Progress',          value: summaryAll.by_status?.in_progress || 0 },
    { name: 'Awaiting Verification', value: summaryAll.by_status?.completed_by_worker || 0 },
    { name: 'Resolved',             value: summaryAll.by_status?.resolved || 0 },
  ].filter(d => d.value > 0)

  const tooltipStyle = {
    contentStyle: { background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: 8 },
    labelStyle:   { color: 'var(--muted)' },
    itemStyle:    { color: 'var(--text)' },
  }

  return (
    <div>
      {/* Summary row */}
      <div style={{ display: 'flex', gap: 16, marginBottom: 24, flexWrap: 'wrap' }}>
        <div className="card" style={{ flex: 1, minWidth: 140, textAlign: 'center' }}>
          <div style={{ fontSize: 36, fontWeight: 800, color: 'var(--primary)' }}>{summaryAll.total}</div>
          <div style={{ fontSize: 12, color: 'var(--muted)', marginTop: 4 }}>Total Complaints</div>
        </div>
        <div className="card" style={{ flex: 1, minWidth: 140, textAlign: 'center' }}>
          <div style={{ fontSize: 36, fontWeight: 800, color: 'var(--verified)' }}>{potholeTotal}</div>
          <div style={{ fontSize: 12, color: 'var(--muted)', marginTop: 4 }}>Pothole Complaints</div>
        </div>
        <div className="card" style={{ flex: 1, minWidth: 140, textAlign: 'center' }}>
          <div style={{ fontSize: 36, fontWeight: 800, color: 'var(--low)' }}>{wasteTotal}</div>
          <div style={{ fontSize: 12, color: 'var(--muted)', marginTop: 4 }}>Waste Complaints</div>
        </div>
        <div className="card" style={{ flex: 1, minWidth: 140, textAlign: 'center' }}>
          <div style={{ fontSize: 36, fontWeight: 800, color: 'var(--high)' }}>{summaryPothole.by_severity?.high || 0}</div>
          <div style={{ fontSize: 12, color: 'var(--muted)', marginTop: 4 }}>High Severity (Potholes)</div>
        </div>
        <div className="card" style={{ flex: 1, minWidth: 140, textAlign: 'center' }}>
          <div style={{ fontSize: 36, fontWeight: 800, color: 'var(--resolved)' }}>{summaryAll.by_status?.resolved || 0}</div>
          <div style={{ fontSize: 12, color: 'var(--muted)', marginTop: 4 }}>Resolved</div>
        </div>
        <div className="card" style={{ flex: 1, minWidth: 140, textAlign: 'center' }}>
          <div style={{ fontSize: 36, fontWeight: 800, color: 'var(--pending)' }}>{summaryAll.by_status?.pending || 0}</div>
          <div style={{ fontSize: 12, color: 'var(--muted)', marginTop: 4 }}>Pending</div>
        </div>
      </div>

      {/* Monthly bar chart + Waste category bar chart */}
      <div className="charts-grid" style={{ marginBottom: 24 }}>
        <div className="chart-card">
          <div className="chart-title">Reports by month (all types)</div>
          {monthly.length === 0
            ? <div className="empty"><p>No monthly data yet</p></div>
            : <ResponsiveContainer width="100%" height={260}>
                <BarChart data={monthly} margin={{ top: 5, right: 20, left: 0, bottom: 5 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                  <XAxis dataKey="name" tick={{ fill: 'var(--muted)', fontSize: 12 }} axisLine={false} />
                  <YAxis allowDecimals={false} tick={{ fill: 'var(--muted)', fontSize: 12 }} axisLine={false} tickLine={false} />
                  <Tooltip {...tooltipStyle} />
                  <Bar dataKey="count" fill="var(--primary)" radius={[6,6,0,0]} name="Reports" />
                </BarChart>
              </ResponsiveContainer>
          }
        </div>

        <div className="chart-card">
          <div className="chart-title">Waste complaints by category</div>
          {wasteTotal === 0
            ? <div className="empty"><p>No waste complaints yet</p></div>
            : <ResponsiveContainer width="100%" height={260}>
                <BarChart data={wasteCatData} margin={{ top: 5, right: 20, left: 0, bottom: 5 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                  <XAxis dataKey="name" tick={{ fill: 'var(--muted)', fontSize: 11 }} axisLine={false} />
                  <YAxis allowDecimals={false} tick={{ fill: 'var(--muted)', fontSize: 12 }} axisLine={false} tickLine={false} />
                  <Tooltip {...tooltipStyle} />
                  <Bar dataKey="count" radius={[6,6,0,0]} name="Waste complaints">
                    {wasteCatData.map(d => <Cell key={d.name} fill={d.color} />)}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
          }
        </div>
      </div>

      {/* Pothole severity & priority (strictly pothole-scoped) + overall status */}
      <div className="charts-grid">
        <div className="chart-card">
          <div className="chart-title">Pothole severity distribution</div>
          {sevData.length === 0
            ? <div className="empty"><p>No pothole data</p></div>
            : <ResponsiveContainer width="100%" height={240}>
                <PieChart>
                  <Pie data={sevData} cx="50%" cy="50%" outerRadius={90}
                    dataKey="value" labelLine={false} label={PieLabel}>
                    {sevData.map((_, i) => <Cell key={i} fill={SEV_COLORS[i]} />)}
                  </Pie>
                  <Legend formatter={v => <span style={{ color: 'var(--text)', fontSize: 13 }}>{v}</span>} />
                  <Tooltip {...tooltipStyle} />
                </PieChart>
              </ResponsiveContainer>
          }
        </div>

        <div className="chart-card">
          <div className="chart-title">Pothole priority distribution</div>
          {priData.length === 0
            ? <div className="empty"><p>No pothole priority data</p></div>
            : <ResponsiveContainer width="100%" height={240}>
                <PieChart>
                  <Pie data={priData} cx="50%" cy="50%" outerRadius={90}
                    dataKey="value" labelLine={false} label={PieLabel}>
                    {priData.map((_, i) => <Cell key={i} fill={PRI_COLORS[i]} />)}
                  </Pie>
                  <Legend formatter={v => <span style={{ color: 'var(--text)', fontSize: 13 }}>{v}</span>} />
                  <Tooltip {...tooltipStyle} />
                </PieChart>
              </ResponsiveContainer>
          }
        </div>
      </div>

      <div className="chart-card" style={{ marginTop: 16 }}>
        <div className="chart-title">Overall workflow status (all complaints)</div>
        {statusData.length === 0
          ? <div className="empty"><p>No data</p></div>
          : <ResponsiveContainer width="100%" height={240}>
              <PieChart>
                <Pie data={statusData} cx="50%" cy="50%" outerRadius={90}
                  dataKey="value" labelLine={false} label={PieLabel}>
                  {statusData.map((_, i) => <Cell key={i} fill={STATUS_COLORS[i % STATUS_COLORS.length]} />)}
                </Pie>
                <Legend formatter={v => <span style={{ color: 'var(--text)', fontSize: 13 }}>{v}</span>} />
                <Tooltip {...tooltipStyle} />
              </PieChart>
            </ResponsiveContainer>
        }
      </div>

      <div className="card" style={{ marginTop: 16 }}>
        <div className="card-title">Repair &amp; cleanup workload</div>
        {(() => {
          const assigned = workers.reduce((n, w) => n + (w.total_assigned || 0), 0)
          const completed = workers.reduce((n, w) => n + (w.total_completed || 0), 0)
          const weighted = workers.reduce((acc, w) => {
            if (w.avg_completion_hours != null && w.total_completed) {
              acc.hours += w.avg_completion_hours * w.total_completed
              acc.jobs += w.total_completed
            }
            return acc
          }, { hours: 0, jobs: 0 })
          const pending = (summaryAll.by_status?.pending || 0)
            + (summaryAll.by_status?.verified || 0)
            + (summaryAll.by_status?.assigned || 0)
            + (summaryAll.by_status?.in_progress || 0)
            + (summaryAll.by_status?.completed_by_worker || 0)
          const rate = assigned ? Math.round((completed / assigned) * 100) : null
          const avg = weighted.jobs ? (weighted.hours / weighted.jobs).toFixed(1) : null
          return (
            <div className="metric-grid cols-4">
              <div className="metric-card" style={{ '--accent': 'var(--primary)' }}>
                <div className="metric-label">Pending workload</div>
                <div className="metric-value">{pending}</div>
              </div>
              <div className="metric-card" style={{ '--accent': 'var(--low)' }}>
                <div className="metric-label">Completion rate</div>
                <div className="metric-value">{rate == null ? '—' : `${rate}%`}</div>
              </div>
              <div className="metric-card" style={{ '--accent': 'var(--medium)' }}>
                <div className="metric-label">Avg. resolution time</div>
                <div className="metric-value" style={{ fontSize: 22 }}>{avg == null ? '—' : `${avg} h`}</div>
              </div>
              <div className="metric-card" style={{ '--accent': 'var(--muted)' }}>
                <div className="metric-label">Complaints by area</div>
                <div className="metric-value" style={{ fontSize: 16, paddingTop: 8 }}>Not aggregated</div>
              </div>
            </div>
          )
        })()}
        <p className="page-lead">Completion rate and average resolution time use completed worker assignments. Complaints are not grouped by geographic area in the current API.</p>
        {workers.length === 0
          ? <div className="empty"><p>No active workers to report.</p></div>
          : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Worker</th><th>Area</th><th>Status</th>
                    <th>Active</th><th>Assigned</th><th>Completed</th><th>Avg hours</th>
                  </tr>
                </thead>
                <tbody>
                  {workers.map(w => (
                    <tr key={w.worker_id} style={{ cursor: 'default' }}>
                      <td>{w.full_name}</td>
                      <td>{w.area || '—'}</td>
                      <td><span className="badge badge-pending">{w.availability_status}</span></td>
                      <td>{w.active_jobs}</td>
                      <td>{w.total_assigned}</td>
                      <td>{w.total_completed}</td>
                      <td>{w.avg_completion_hours == null ? 'Not enough data' : w.avg_completion_hours}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
      </div>
    </div>
  )
}
