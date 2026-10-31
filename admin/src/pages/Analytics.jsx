import React, { useEffect, useState } from 'react'
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
  PieChart, Pie, Cell, Legend
} from 'recharts'
import { fetchSummary, fetchByMonth, fetchWorkerPerformance } from '../api'

const MONTH_NAMES = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec']
const SEV_COLORS    = ['#22C55E', '#F59E0B', '#EF4444']
const STATUS_COLORS = ['#64748B', '#3B82F6', '#8B5CF6', '#F59E0B', '#22C55E']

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
  const [summary, setSummary] = useState(null)
  const [monthly, setMonthly] = useState([])
  const [workers, setWorkers] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError]     = useState('')

  useEffect(() => {
    Promise.all([fetchSummary(), fetchByMonth(), fetchWorkerPerformance()])
      .then(([s, m, w]) => {
        setSummary(s)
        setMonthly(m.map(r => ({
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

  const sevData = [
    { name: 'Low',    value: summary.by_severity.low },
    { name: 'Medium', value: summary.by_severity.medium },
    { name: 'High',   value: summary.by_severity.high },
  ].filter(d => d.value > 0)

  const statusData = [
    { name: 'Pending',     value: summary.by_status.pending },
    { name: 'Verified',    value: summary.by_status.verified },
    { name: 'Assigned',    value: summary.by_status.assigned },
    { name: 'In Progress', value: summary.by_status.in_progress },
    { name: 'Resolved',    value: summary.by_status.resolved },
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
          <div style={{ fontSize: 36, fontWeight: 800, color: 'var(--primary)' }}>{summary.total}</div>
          <div style={{ fontSize: 12, color: 'var(--muted)', marginTop: 4 }}>Total Reports</div>
        </div>
        <div className="card" style={{ flex: 1, minWidth: 140, textAlign: 'center' }}>
          <div style={{ fontSize: 36, fontWeight: 800, color: 'var(--high)' }}>{summary.by_severity.high}</div>
          <div style={{ fontSize: 12, color: 'var(--muted)', marginTop: 4 }}>High Severity</div>
        </div>
        <div className="card" style={{ flex: 1, minWidth: 140, textAlign: 'center' }}>
          <div style={{ fontSize: 36, fontWeight: 800, color: 'var(--resolved)' }}>{summary.by_status.resolved}</div>
          <div style={{ fontSize: 12, color: 'var(--muted)', marginTop: 4 }}>Resolved</div>
        </div>
        <div className="card" style={{ flex: 1, minWidth: 140, textAlign: 'center' }}>
          <div style={{ fontSize: 36, fontWeight: 800, color: 'var(--pending)' }}>{summary.by_status.pending}</div>
          <div style={{ fontSize: 12, color: 'var(--muted)', marginTop: 4 }}>Pending</div>
        </div>
      </div>

      {/* Monthly bar chart */}
      <div className="chart-card" style={{ marginBottom: 24 }}>
        <div className="chart-title">Reports by month</div>
        {monthly.length === 0
          ? <div className="empty"><p>No monthly data yet</p></div>
          : <ResponsiveContainer width="100%" height={260}>
              <BarChart data={monthly} margin={{ top: 5, right: 20, left: 0, bottom: 5 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis dataKey="name" tick={{ fill: 'var(--muted)', fontSize: 12 }} axisLine={false} />
                <YAxis tick={{ fill: 'var(--muted)', fontSize: 12 }} axisLine={false} tickLine={false} />
                <Tooltip {...tooltipStyle} />
                <Bar dataKey="count" fill="var(--primary)" radius={[6,6,0,0]} name="Reports" />
              </BarChart>
            </ResponsiveContainer>
        }
      </div>

      {/* Pie charts */}
      <div className="charts-grid">
        <div className="chart-card">
          <div className="chart-title">By severity</div>
          {sevData.length === 0
            ? <div className="empty"><p>No data</p></div>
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
          <div className="chart-title">By status</div>
          {statusData.length === 0
            ? <div className="empty"><p>No data</p></div>
            : <ResponsiveContainer width="100%" height={240}>
                <PieChart>
                  <Pie data={statusData} cx="50%" cy="50%" outerRadius={90}
                    dataKey="value" labelLine={false} label={PieLabel}>
                    {statusData.map((_, i) => <Cell key={i} fill={STATUS_COLORS[i]} />)}
                  </Pie>
                  <Legend formatter={v => <span style={{ color: 'var(--text)', fontSize: 13 }}>{v}</span>} />
                  <Tooltip {...tooltipStyle} />
                </PieChart>
              </ResponsiveContainer>
          }
        </div>
      </div>

      <div className="card" style={{ marginTop: 16 }}>
        <div className="card-title">Repair workload</div>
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
          const pending = (summary.by_status.pending || 0)
            + (summary.by_status.verified || 0)
            + (summary.by_status.assigned || 0)
            + (summary.by_status.in_progress || 0)
            + (summary.by_status.completed_by_worker || 0)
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
                <div className="metric-label">Avg. repair time</div>
                <div className="metric-value" style={{ fontSize: 22 }}>{avg == null ? '—' : `${avg} h`}</div>
              </div>
              <div className="metric-card" style={{ '--accent': 'var(--muted)' }}>
                <div className="metric-label">Complaints by area</div>
                <div className="metric-value" style={{ fontSize: 16, paddingTop: 8 }}>Not aggregated</div>
              </div>
            </div>
          )
        })()}
        <p className="page-lead">Completion rate and average repair time use completed worker assignments. Complaints are not grouped by geographic area in the current API.</p>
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
