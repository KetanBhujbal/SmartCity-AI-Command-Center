import React, { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { fetchReports } from '../api'

const SEV_OPTIONS    = ['', 'low', 'medium', 'high']
const STATUS_OPTIONS = ['', 'pending', 'verified', 'assigned', 'in_progress', 'completed_by_worker', 'resolved']

function SeverityBadge({ s }) {
  return <span className={`badge badge-${s}`}>{s}</span>
}
function StatusBadge({ s }) {
  return <span className={`badge badge-${s}`}>{s?.replace('_', ' ')}</span>
}

export default function Reports() {
  const navigate = useNavigate()
  const [data, setData]         = useState(null)
  const [loading, setLoading]   = useState(true)
  const [error, setError]       = useState('')
  const [page, setPage]         = useState(1)
  const [severity, setSeverity] = useState('')
  const [status, setStatus]     = useState('')
  const [priority, setPriority] = useState('')
  const [sort, setSort]         = useState('latest')
  const [query, setQuery]       = useState('')
  const [search, setSearch]     = useState('')

  const PAGE_SIZE = 20

  useEffect(() => {
    setLoading(true)
    setError('')
    fetchReports({
      page,
      pageSize: PAGE_SIZE,
      severity: severity || undefined,
      status: status || undefined,
      priority: priority || undefined,
      search: search || undefined,
      sort,
    })
      .then(d => setData(d))
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }, [page, severity, status, priority, search, sort])

  const totalPages = data ? Math.ceil(data.total / PAGE_SIZE) : 1

  return (
    <div>
      {/* Filter bar */}
      <form className="filter-bar" onSubmit={e => { e.preventDefault(); setPage(1); setSearch(query.trim()) }}>
        <label className="sr-only" htmlFor="report-search">Search complaints</label>
        <input id="report-search" className="search" type="search" value={query}
          placeholder="Search complaint ID or address"
          onChange={e => setQuery(e.target.value)} />
        <select aria-label="Severity" value={severity} onChange={e => { setSeverity(e.target.value); setPage(1) }}>
          <option value="">All severities</option>
          {SEV_OPTIONS.filter(Boolean).map(o => <option key={o} value={o}>{o.charAt(0).toUpperCase() + o.slice(1)}</option>)}
        </select>
        <select aria-label="Priority" value={priority} onChange={e => { setPriority(e.target.value); setPage(1) }}>
          <option value="">All priorities</option>
          {SEV_OPTIONS.filter(Boolean).map(o => <option key={o} value={o}>{o.charAt(0).toUpperCase() + o.slice(1)}</option>)}
        </select>
        <select aria-label="Status" value={status} onChange={e => { setStatus(e.target.value); setPage(1) }}>
          <option value="">All statuses</option>
          {STATUS_OPTIONS.filter(Boolean).map(o => <option key={o} value={o}>{o.replaceAll('_', ' ')}</option>)}
        </select>
        <select aria-label="Sort" value={sort} onChange={e => { setSort(e.target.value); setPage(1) }}>
          <option value="latest">Latest</option>
          <option value="priority">Priority</option>
        </select>
        <button className="btn btn-primary" type="submit">Search</button>
        {(severity || status || priority || search) && (
          <button className="btn btn-ghost" type="button" onClick={() => { setSeverity(''); setStatus(''); setPriority(''); setQuery(''); setSearch(''); setPage(1) }}>
            Clear
          </button>
        )}
        {data && <span style={{ marginLeft: 'auto', fontSize: 12, color: 'var(--muted)' }}>
          {data.total} complaint{data.total !== 1 ? 's' : ''}
        </span>}
      </form>

      {/* Table */}
      <div className="card" style={{ padding: 0 }}>
        {loading && <div className="spinner-wrap"><div className="spinner"/></div>}
        {error   && <div className="empty"><div className="empty-icon">⚠</div><p>{error}</p></div>}

        {!loading && !error && (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Image</th>
                  <th>ID</th>
                  <th>Reporter</th>
                  <th>Location</th>
                  <th>Severity</th>
                  <th>Priority</th>
                  <th>Confidence</th>
                  <th>Date</th>
                  <th>Status</th>
                  <th>Worker</th>
                  <th>Duplicate</th>
                </tr>
              </thead>
              <tbody>
                {(!data || data.items.length === 0) && (
                  <tr><td colSpan={11} style={{ textAlign: 'center', color: 'var(--muted)', padding: 40 }}>
                    No reports match the current filters
                  </td></tr>
                )}
                {data?.items.map(r => (
                  <tr key={r.id} onClick={() => navigate(`/reports/${r.id}`)}>
                    <td>
                      {r.image_url
                        ? <img className="thumb" src={r.image_url} alt="pothole"
                            onError={e => { e.target.style.display = 'none' }} />
                        : <div className="thumb" style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 18 }}>📷</div>
                      }
                    </td>
                    <td style={{ fontFamily: 'monospace', fontSize: 11, color: 'var(--muted)' }}>{r.id.substring(0, 8)}…</td>
                    <td>
                      {r.reporter?.name
                        ? <div>
                            <div style={{ fontWeight: 600, fontSize: 13 }}>{r.reporter.name}</div>
                            {r.reporter.phone && <div style={{ fontSize: 11, color: 'var(--muted)' }}>📞 {r.reporter.phone}</div>}
                          </div>
                        : <span style={{ color: 'var(--muted)', fontSize: 12 }}>Anonymous</span>
                      }
                    </td>
                    <td style={{ fontSize: 12 }}>
                      {r.latitude !== 0 || r.longitude !== 0
                        ? `${r.latitude?.toFixed(4)}, ${r.longitude?.toFixed(4)}`
                        : <span style={{ color: 'var(--muted)' }}>No GPS</span>}
                    </td>
                    <td><SeverityBadge s={r.severity} /></td>
                    <td><SeverityBadge s={r.priority} /></td>
                    <td>{(r.confidence * 100).toFixed(1)}%</td>
                    <td style={{ fontSize: 12, color: 'var(--muted)' }}>
                      {new Date(r.detected_at).toLocaleDateString()}
                    </td>
                    <td><StatusBadge s={r.status} /></td>
                    <td style={{ fontSize: 13 }}>{r.assigned_worker_name || '—'}</td>
                    <td>
                      <span className={`badge badge-${r.duplicate_status || 'NONE'}`}>
                        {(r.duplicate_status && r.duplicate_status !== 'NONE')
                          ? r.duplicate_status.toLowerCase()
                          : 'unique'}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {/* Pagination */}
        {totalPages > 1 && (
          <div className="pagination" style={{ padding: '16px 0' }}>
            <button className="page-btn" onClick={() => setPage(p => p - 1)} disabled={page <= 1}>‹</button>
            {Array.from({ length: Math.min(totalPages, 7) }, (_, i) => {
              const p = i + 1
              return <button key={p} className={`page-btn${p === page ? ' active' : ''}`} onClick={() => setPage(p)}>{p}</button>
            })}
            <button className="page-btn" onClick={() => setPage(p => p + 1)} disabled={page >= totalPages}>›</button>
          </div>
        )}
      </div>
    </div>
  )
}
