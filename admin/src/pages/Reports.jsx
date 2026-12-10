import React, { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { fetchReports } from '../api'
import { WASTE_CATEGORIES, wasteCategorySlug } from '../wasteConstants'

const SEV_OPTIONS    = ['', 'low', 'medium', 'high']
const STATUS_OPTIONS = ['', 'pending', 'verified', 'assigned', 'in_progress', 'completed_by_worker', 'resolved']

function SeverityBadge({ s }) {
  return <span className={`badge badge-${s}`}>{s}</span>
}
function StatusBadge({ s }) {
  return <span className={`badge badge-${s}`}>{s?.replaceAll('_', ' ')}</span>
}
function TypeBadge({ type }) {
  const isWaste = type === 'WASTE'
  return (
    <span className={`badge ${isWaste ? 'badge-type-waste' : 'badge-type-pothole'}`}>
      {isWaste ? 'WASTE' : 'POTHOLE'}
    </span>
  )
}
function WasteCategoryBadge({ category }) {
  if (!category) return <span style={{ color: 'var(--muted)' }}>—</span>
  return (
    <span className={`badge badge-waste-${wasteCategorySlug(category)}`}>
      {category}
    </span>
  )
}

export default function Reports() {
  const navigate = useNavigate()
  const [data, setData]                   = useState(null)
  const [loading, setLoading]             = useState(true)
  const [error, setError]                 = useState('')
  const [page, setPage]                   = useState(1)
  const [complaintType, setComplaintType] = useState('')
  const [wasteCategory, setWasteCategory] = useState('')
  const [severity, setSeverity]           = useState('')
  const [status, setStatus]               = useState('')
  const [priority, setPriority]           = useState('')
  const [sort, setSort]                   = useState('latest')
  const [query, setQuery]                 = useState('')
  const [search, setSearch]               = useState('')

  const PAGE_SIZE = 20
  const isWasteOnly = complaintType === 'WASTE'
  const isPotholeOnly = complaintType === 'POTHOLE'

  useEffect(() => {
    setLoading(true)
    setError('')
    fetchReports({
      page,
      pageSize: PAGE_SIZE,
      complaintType: complaintType || undefined,
      wasteCategory: wasteCategory || undefined,
      severity: severity || undefined,
      status: status || undefined,
      priority: priority || undefined,
      search: search || undefined,
      sort,
    })
      .then(d => setData(d))
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }, [page, complaintType, wasteCategory, severity, status, priority, search, sort])

  const totalPages = data ? Math.ceil(data.total / PAGE_SIZE) : 1
  const hasFilters = Boolean(complaintType || wasteCategory || severity || status || priority || search || sort !== 'latest')

  function handleTypeChange(nextType) {
    setComplaintType(nextType)
    if (nextType === 'POTHOLE') {
      setWasteCategory('')
    } else if (nextType === 'WASTE') {
      setSeverity('')
      setPriority('')
    }
    setPage(1)
  }

  function handleWasteCategoryChange(nextCategory) {
    setWasteCategory(nextCategory)
    if (nextCategory && complaintType === 'POTHOLE') {
      setComplaintType('WASTE')
    }
    setPage(1)
  }

  function resetFilters() {
    setComplaintType('')
    setWasteCategory('')
    setSeverity('')
    setPriority('')
    setStatus('')
    setQuery('')
    setSearch('')
    setSort('latest')
    setPage(1)
  }

  return (
    <div>
      {/* Filter bar */}
      <form className="filter-bar" onSubmit={e => { e.preventDefault(); setPage(1); setSearch(query.trim()) }}>
        <label className="sr-only" htmlFor="report-search">Search complaints</label>
        <input id="report-search" className="search" type="search" value={query}
          placeholder="Search complaint ID, address, or waste category"
          onChange={e => setQuery(e.target.value)} />

        <select aria-label="Complaint Type" value={complaintType} onChange={e => handleTypeChange(e.target.value)}>
          <option value="">All types</option>
          <option value="POTHOLE">Pothole</option>
          <option value="WASTE">Waste</option>
        </select>

        <select
          aria-label="Waste Category"
          value={wasteCategory}
          disabled={isPotholeOnly}
          onChange={e => handleWasteCategoryChange(e.target.value)}
        >
          <option value="">All waste categories</option>
          {WASTE_CATEGORIES.map(c => <option key={c} value={c}>{c}</option>)}
        </select>

        <select aria-label="Severity" value={severity} disabled={isWasteOnly}
          onChange={e => { setSeverity(e.target.value); setPage(1) }}>
          <option value="">All severities</option>
          {SEV_OPTIONS.filter(Boolean).map(o => <option key={o} value={o}>{o.charAt(0).toUpperCase() + o.slice(1)}</option>)}
        </select>

        <select aria-label="Priority" value={priority} disabled={isWasteOnly}
          onChange={e => { setPriority(e.target.value); setPage(1) }}>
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
        {hasFilters && (
          <button className="btn btn-ghost" type="button" onClick={resetFilters}>
            Reset filters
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
                  <th>Type</th>
                  <th>Reporter</th>
                  <th>Location</th>
                  <th>{isWasteOnly ? 'Waste Category' : isPotholeOnly ? 'Severity' : 'Severity / Category'}</th>
                  {!isWasteOnly && <th>Priority</th>}
                  <th>Confidence</th>
                  <th>{isWasteOnly ? 'Submitted' : 'Date'}</th>
                  <th>Status</th>
                  <th>Worker</th>
                  <th>Duplicate</th>
                </tr>
              </thead>
              <tbody>
                {(!data || data.items.length === 0) && (
                  <tr>
                    <td colSpan={isWasteOnly ? 11 : 12} style={{ textAlign: 'center', color: 'var(--muted)', padding: 40 }}>
                      No reports match the current filters
                    </td>
                  </tr>
                )}
                {data?.items.map(r => {
                  const isWaste = r.complaint_type === 'WASTE'
                  const conf = isWaste ? (r.waste_confidence ?? r.confidence ?? 0) : (r.confidence ?? 0)
                  const dateVal = isWaste ? (r.created_at || r.detected_at) : (r.detected_at || r.created_at)
                  return (
                    <tr key={r.id} onClick={() => navigate(`/reports/${r.id}`)}>
                      <td>
                        {r.image_url
                          ? <img className="thumb" src={r.image_url} alt={isWaste ? 'waste' : 'pothole'}
                              onError={e => { e.target.style.display = 'none' }} />
                          : <div className="thumb" style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 18 }}>📷</div>
                        }
                      </td>
                      <td style={{ fontFamily: 'monospace', fontSize: 11, color: 'var(--muted)' }}>{r.id.substring(0, 8)}…</td>
                      <td><TypeBadge type={r.complaint_type} /></td>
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
                        {r.address
                          ? <span title={r.address}>{r.address.length > 34 ? `${r.address.slice(0, 34)}…` : r.address}</span>
                          : (r.latitude !== 0 || r.longitude !== 0)
                            ? `${r.latitude?.toFixed(4)}, ${r.longitude?.toFixed(4)}`
                            : <span style={{ color: 'var(--muted)' }}>No GPS</span>}
                      </td>
                      <td>
                        {isWaste ? (
                          <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
                            <WasteCategoryBadge category={r.waste_category} />
                            {r.waste_manual_override && (
                              <span className="badge badge-manual" title="Confirmed or adjusted by reporter">Manual</span>
                            )}
                          </div>
                        ) : (
                          <SeverityBadge s={r.severity} />
                        )}
                      </td>
                      {!isWasteOnly && (
                        <td>
                          {isWaste
                            ? <span style={{ color: 'var(--muted)' }}>—</span>
                            : <SeverityBadge s={r.priority} />}
                        </td>
                      )}
                      <td>{(conf * 100).toFixed(1)}%</td>
                      <td style={{ fontSize: 12, color: 'var(--muted)' }}>
                        {dateVal ? new Date(dateVal).toLocaleDateString() : '—'}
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
                  )
                })}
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
