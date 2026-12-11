import React, { useEffect, useState, useCallback } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import {
  fetchReport, updateStatus, confirmDuplicate,
  fetchNearbyWorkers, fetchWorkers, assignWorker, reassignWorker,
  approveCompletion, rejectCompletion,
  overrideAssessment,
} from '../api'

import {
  WASTE_CATEGORIES,
  WASTE_CATEGORY_COLORS,
  wasteCategorySlug,
  getAiPredictedWasteClass,
} from '../wasteConstants'

const STATUS_FLOW = ['pending', 'verified', 'assigned', 'in_progress', 'completed_by_worker', 'resolved']

const DUP_COLORS = {
  NONE:      { bg: 'transparent', border: 'transparent', text: 'var(--muted)' },
  POSSIBLE:  { bg: 'rgba(245,166,35,0.12)', border: '#F5A623', text: '#F5A623' },
  CONFIRMED: { bg: '#FEE2E2', border: '#FECACA', text: '#991B1B' },
  REJECTED:  { bg: '#DCFCE7', border: '#BBF7D0', text: '#166534' },
}

function Badge({ cls, text }) {
  return <span className={`badge badge-${cls}`}>{text}</span>
}

function Toast({ msg, type, onClose }) {
  useEffect(() => { const t = setTimeout(onClose, 4000); return () => clearTimeout(t) }, [onClose])
  return <div className={`toast ${type}`}>{msg}</div>
}

// ── Assign Worker Panel ───────────────────────────────────────────────────────
function formatGpsTimestamp(iso) {
  if (!iso) return ''
  const d = new Date(iso)
  return Number.isNaN(d.getTime()) ? '' : d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })
}

function AssignWorkerPanel({ reportId, reportStatus, isWaste, assignment, onAssigned }) {
  const assignmentId = assignment?.assignment_id
  const afterImageUrl = assignment?.after_image_url
  const completionNotes = assignment?.completion_notes
  const [nearbyMeta, setNearbyMeta] = useState(null)
  const [workers, setWorkers]       = useState([])
  const [loading, setLoading]       = useState(false)
  const [assigning, setAssigning]   = useState(null)
  const [loaded, setLoaded]         = useState(false)
  const [loadError, setLoadError]   = useState('')
  const [rejectReason, setRejectReason] = useState('')
  const [showRejectInput, setShowRejectInput] = useState(null)

  const canAssign = ['verified', 'assigned'].includes(reportStatus)
  const domainLabel = isWaste ? 'WASTE' : 'POTHOLE'

  const loadWorkers = useCallback(() => {
    setLoading(true)
    setLoadError('')
    fetchNearbyWorkers(reportId, 10)
      .then(res => {
        if (Array.isArray(res)) {
          setWorkers(res)
          setNearbyMeta(null)
        } else {
          setNearbyMeta(res)
          setWorkers(res?.workers || [])
        }
        setLoaded(true)
      })
      .catch(err => {
        setLoadError(err?.message || 'Failed to load eligible workers')
      })
      .finally(() => setLoading(false))
  }, [reportId])

  useEffect(() => {
    if (canAssign) {
      loadWorkers()
    }
  }, [canAssign, loadWorkers])

  async function handleAssign(workerId) {
    setAssigning(workerId)
    try {
      if (reportStatus === 'assigned') {
        await reassignWorker(reportId, workerId)
      } else {
        await assignWorker(reportId, workerId)
      }
      onAssigned()
    } catch (e) {
      alert(e.message)
      loadWorkers()
    } finally {
      setAssigning(null)
    }
  }

  async function handleApprove(id) {
    try {
      await approveCompletion(id)
      onAssigned()
    } catch (e) { alert(e?.detail || e?.message || 'Failed to approve') }
  }

  async function handleReject(id) {
    if (!rejectReason.trim()) return
    try {
      await rejectCompletion(id, rejectReason)
      setShowRejectInput(null)
      setRejectReason('')
      onAssigned()
    } catch (e) { alert(e?.detail || e?.message || 'Failed to reject') }
  }

  return (
    <div className="card" style={{ marginTop: 16 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10, flexWrap: 'wrap', gap: 8 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
          <div className="card-title" style={{ marginBottom: 0 }}>👷 Top 10 Nearest Eligible Workers</div>
          <span className="badge" style={{
            background: isWaste ? 'rgba(16,185,129,0.14)' : 'rgba(37,99,235,0.14)',
            color: isWaste ? '#34d399' : '#60a5fa',
            border: `1px solid ${isWaste ? 'rgba(16,185,129,0.35)' : 'rgba(59,130,246,0.35)'}`,
          }}>
            {domainLabel}
          </span>
        </div>
        {canAssign && (
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
            {loaded && (
              <span style={{
                fontSize: 12, fontWeight: 600, padding: '3px 9px', borderRadius: 999,
                background: 'var(--surface-2)', border: '1px solid var(--border)', color: 'var(--text)',
              }}>
                {workers.length} {workers.length === 1 ? 'worker' : 'workers'} shown
                {nearbyMeta?.total_eligible != null && nearbyMeta.total_eligible > workers.length
                  ? ` of ${nearbyMeta.total_eligible} eligible`
                  : ` (max ${nearbyMeta?.max_workers ?? 10})`}
              </span>
            )}
            <button
              type="button"
              onClick={loadWorkers}
              disabled={loading}
              style={{ padding: '7px 14px', borderRadius: 8, border: 'none', background: 'var(--primary)', color: '#fff', cursor: 'pointer', fontWeight: 600, fontSize: 12 }}>
              {loading ? 'Refreshing…' : '↻ Refresh Workers'}
            </button>
          </div>
        )}
      </div>

      {canAssign && (
        <>
          {loadError && (
            <div style={{ color: 'var(--high)', fontSize: 12, marginBottom: 10 }}>⚠ {loadError}</div>
          )}

          {loaded && (
            <>
              <p style={{ fontSize: 12, color: 'var(--muted)', marginTop: 0, marginBottom: 10 }}>
                Automatically ranked top {nearbyMeta?.max_workers ?? 10} online, active, available{' '}
                <strong>{domainLabel}</strong> workers with fresh GPS sorted by nearest distance, then lowest workload.{' '}
                <span style={{ opacity: 0.88 }}>
                  {nearbyMeta?.distance_note || 'Straight-line Haversine distance (not driving distance or travel time).'}
                </span>
              </p>
              {workers.length === 0 ? (
                <div style={{
                  padding: '14px 16px',
                  borderRadius: 10,
                  background: 'rgba(245,158,11,0.08)',
                  border: '1px solid rgba(245,158,11,0.3)',
                  color: 'var(--text)',
                  fontSize: 13,
                }}>
                  <div style={{ fontWeight: 600, marginBottom: 4 }}>
                    No eligible {domainLabel} workers available
                  </div>
                  <div style={{ fontSize: 12, color: 'var(--muted)' }}>
                    {nearbyMeta?.message || 'No online, available workers with matching specialization, free capacity, and fresh GPS were found. Click Refresh Workers after a worker updates GPS.'}
                  </div>
                </div>
              ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                  {workers.map((w, i) => {
                    const rank = w.rank ?? (i + 1)
                    const gpsTime = formatGpsTimestamp(w.location_updated_at)
                    return (
                      <div key={w.id} style={{
                        display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12,
                        padding: '12px 14px', borderRadius: 10, flexWrap: 'wrap',
                        background: rank === 1 ? 'rgba(34,197,94,0.08)' : 'var(--surface-2)',
                        border: `1px solid ${rank === 1 ? 'rgba(34,197,94,0.35)' : 'var(--border)'}`,
                      }}>
                        <div>
                          <div style={{ fontWeight: 600, fontSize: 14, display: 'flex', alignItems: 'center', flexWrap: 'wrap', gap: 6 }}>
                            <span style={{
                              fontSize: 11, fontWeight: 700, padding: '2px 7px', borderRadius: 999,
                              background: rank === 1 ? 'rgba(34,197,94,0.22)' : 'rgba(148,163,184,0.18)',
                              color: rank === 1 ? '#16a34a' : 'var(--text)',
                            }}>
                              #{rank}
                            </span>
                            {rank === 1 && (
                              <span style={{ fontSize: 10, background: 'var(--low)', color: '#fff', borderRadius: 4, padding: '2px 7px', fontWeight: 700 }}>
                                ★ Recommended Nearest
                              </span>
                            )}
                            <span>{w.full_name}</span>
                            <span style={{ fontFamily: 'monospace', fontSize: 11, color: 'var(--muted)' }}>{w.worker_id}</span>
                            <span style={{
                              fontSize: 10, fontWeight: 700, padding: '1px 6px', borderRadius: 4,
                              background: w.worker_type === 'WASTE' ? 'rgba(16,185,129,0.14)' : 'rgba(37,99,235,0.14)',
                              color: w.worker_type === 'WASTE' ? '#34d399' : '#60a5fa',
                            }}>
                              {w.worker_type}
                            </span>
                          </div>
                          <div style={{ fontSize: 12, color: 'var(--muted)', marginTop: 4 }}>
                            📍 {w.area} &nbsp;·&nbsp;
                            📏 <strong>{w.distance_km} km</strong> (Haversine straight-line) &nbsp;·&nbsp;
                            🔧 {w.active_jobs}/{w.max_workload ?? 5} workload &nbsp;·&nbsp;
                            🛰️ {w.location_age_seconds != null ? `${w.location_age_seconds}s ago` : 'recent'}
                            {gpsTime ? ` (${gpsTime})` : ''}
                            {w.location_accuracy_m != null ? ` ±${Math.round(w.location_accuracy_m)}m` : ''}
                          </div>
                        </div>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                          <span style={{
                            fontSize: 11, padding: '3px 8px', borderRadius: 20,
                            background: 'rgba(59,130,246,0.16)', color: '#60a5fa', fontWeight: 600,
                          }}>
                            {w.presence_status || 'online'}
                          </span>
                          <span style={{
                            fontSize: 11, padding: '3px 8px', borderRadius: 20,
                            background: 'rgba(34,197,94,0.2)', color: '#16a34a', fontWeight: 600,
                          }}>
                            {w.availability_status}
                          </span>
                          <button
                            type="button"
                            onClick={() => handleAssign(w.id)}
                            disabled={assigning === w.id}
                            style={{
                              padding: '7px 16px', borderRadius: 8, border: 'none',
                              background: 'var(--primary)', color: '#fff', fontWeight: 600,
                              cursor: 'pointer', fontSize: 12, opacity: assigning === w.id ? 0.6 : 1,
                            }}>
                            {assigning === w.id ? '…' : (reportStatus === 'assigned' ? 'Reassign' : 'Assign')}
                          </button>
                        </div>
                      </div>
                    )
                  })}
                </div>
              )}
            </>
          )}
        </>
      )}

      {reportStatus === 'completed_by_worker' && (
        <div style={{ marginTop: 8 }}>
          <p style={{ fontSize: 13, color: '#0ea5e9', fontWeight: 600, marginTop: 0 }}>
            🔍 Worker has marked this as completed. Please verify the {isWaste ? 'cleanup' : 'repair'}.
          </p>

          {/* Before / After image comparison */}
          {afterImageUrl && (
            <div style={{ marginBottom: 14 }}>
              <div style={{ fontSize: 12, color: 'var(--muted)', marginBottom: 6, fontWeight: 600 }}>📸 After-{isWaste ? 'Cleanup' : 'Repair'} Photo (uploaded by worker)</div>
              <img
                src={afterImageUrl}
                alt="After repair"
                style={{ width: '100%', maxHeight: 240, objectFit: 'cover', borderRadius: 10, border: '1px solid var(--border)' }}
                onError={e => { e.target.style.display = 'none' }}
              />
            </div>
          )}
          {!afterImageUrl && (
            <div style={{ fontSize: 12, color: 'var(--muted)', marginBottom: 10 }}>⚠ Worker did not upload an after-repair photo.</div>
          )}

          {/* Completion notes */}
          {completionNotes && (
            <div style={{ fontSize: 13, color: 'var(--text)', background: 'var(--surface-2)', borderRadius: 8, padding: '8px 12px', marginBottom: 12 }}>
              📝 <strong>Worker notes:</strong> {completionNotes}
            </div>
          )}

          <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
            <button
              onClick={() => handleApprove(assignmentId)}
              style={{ padding: '9px 20px', borderRadius: 8, border: 'none', background: 'var(--low)', color: '#fff', fontWeight: 600, cursor: 'pointer' }}>
              ✅ Approve {isWaste ? 'Cleanup' : 'Repair'} → Resolved
            </button>
            <button
              onClick={() => setShowRejectInput('reject')}
              style={{ padding: '9px 20px', borderRadius: 8, border: '1px solid var(--high)', background: 'none', color: 'var(--high)', fontWeight: 600, cursor: 'pointer' }}>
              ❌ Reject — Rework Required
            </button>
          </div>
          {showRejectInput === 'reject' && (
            <div style={{ marginTop: 12 }}>
              <textarea
                rows={2}
                placeholder={isWaste ? 'Reason for rejection (e.g. Waste not cleared…)' : 'Reason for rejection (e.g. Pothole still visible…)'}
                value={rejectReason}
                onChange={e => setRejectReason(e.target.value)}
                style={{ width: '100%', background: 'var(--surface-2)', border: '1px solid var(--border)', borderRadius: 8, padding: 10, color: 'var(--text)', boxSizing: 'border-box' }}
              />
              <button
                onClick={() => handleReject(assignmentId)}
                style={{ marginTop: 8, padding: '8px 18px', borderRadius: 8, border: 'none', background: 'var(--high)', color: '#fff', fontWeight: 600, cursor: 'pointer' }}>
                Send Rejection
              </button>
            </div>
          )}
        </div>
      )}

      {!canAssign && reportStatus !== 'completed_by_worker' && (
        <div style={{ color: 'var(--muted)', fontSize: 13 }}>
          {reportStatus === 'pending' && 'Verify this report first before assigning a worker.'}
          {reportStatus === 'in_progress' && 'Worker is currently working on this complaint.'}
          {reportStatus === 'resolved' && '✔ This complaint is resolved.'}
        </div>
      )}
    </div>
  )
}

function MeasurementPanel({ r }) {
  const factors = Array.isArray(r.severity_factors) ? r.severity_factors : []
  const warnings = Array.isArray(r.measurement_warnings) ? r.measurement_warnings : []
  const requests = Array.isArray(r.photo_requests) ? r.photo_requests : []
  const extras = Array.isArray(r.images) ? r.images.filter(img => img.view_role === 'extra') : []
  const size = r.measurement_unit === 'cm' && r.length_cm != null
    ? `${r.length_cm} cm × ${r.width_cm} cm (${r.area_cm2} cm²)`
    : r.length_px != null
      ? `${Math.round(r.length_px)} × ${Math.round(r.width_px)} px (not centimetres)`
      : 'Unknown'
  return (
    <div style={{ marginBottom: 14 }}>
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10, marginBottom: 10 }}>
        <div>
          <div style={{ fontSize: 11, color: 'var(--muted)' }}>Length × width</div>
          <div style={{ fontSize: 13, color: 'var(--text)' }}>{size}</div>
        </div>
        <div>
          <div style={{ fontSize: 11, color: 'var(--muted)' }}>Depth</div>
          <div style={{ fontSize: 13, color: 'var(--text)' }}>
            {r.depth_cm != null ? `${r.depth_cm} cm (reference scale)` : (r.depth_note || 'Unknown / Requires Additional Measurement')}
          </div>
        </div>
      </div>
      {r.measurement_confidence != null && (
        <div style={{ fontSize: 11, color: 'var(--muted)', marginBottom: 8 }}>
          Measurement confidence: {(r.measurement_confidence * 100).toFixed(0)}%
          {r.measurement_method ? ` · ${r.measurement_method}` : ''}
          {r.road_type ? ` · road ${r.road_type}` : ''}
          {r.traffic_importance ? ` · traffic ${r.traffic_importance}` : ''}
        </div>
      )}
      {factors.length > 0 && (
        <div style={{ fontSize: 12, color: 'var(--muted)', marginBottom: 8 }}>
          {factors.map((factor, i) => (
            <div key={i}><strong style={{ color: 'var(--text)' }}>{factor.factor}:</strong> {factor.value} — {factor.effect}</div>
          ))}
        </div>
      )}
      {warnings.map((warning, i) => (
        <div key={i} style={{ fontSize: 12, color: '#92400E', marginBottom: 4 }}>{warning}</div>
      ))}
      {requests.map((request, i) => (
        <div key={i} style={{ fontSize: 12, color: '#94A3B8', marginBottom: 4 }}>
          Another {request.view} photo: {request.reason}
        </div>
      ))}
      {extras.length > 0 && (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: 8, marginTop: 8 }}>
          {extras.map((img, i) => (
            <div key={img.image_url || i}>
              <div style={{ fontSize: 11, color: 'var(--muted)', marginBottom: 4 }}>EXTRA ANGLE</div>
              <img src={img.image_url} alt="Extra angle"
                style={{ width: '100%', height: 90, objectFit: 'cover', borderRadius: 8 }}
                onError={e => { e.target.style.display = 'none' }} />
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

// ── Dual Assessment Panel ─────────────────────────────────────────────────────
function DualAssessmentPanel({ r, onOverrideSuccess }) {
  const isDual = r.report_type === 'dual' || r.top_view_image_path
  const [overrideSeverity, setOverrideSeverity] = useState('')
  const [overridePriority, setOverridePriority] = useState('')
  const [overrideReason, setOverrideReason]     = useState('')
  const [saving, setSaving] = useState(false)

  if (!isDual) return null

  const ca = {
    severity:          r.combined_severity,
    priority_score:    r.priority_score,
    priority_category: r.priority_category,
    quality:           r.assessment_quality,
    explanation:       r.assessment_explanation,
    manual_review:     r.manual_review_required,
  }

  const severityColor = s => ({ HIGH: '#DC2626', MEDIUM: '#B45309', LOW: '#15803D' }[s] || 'var(--muted)')

  async function handleOverride() {
    if (!overrideReason.trim()) { alert('Please enter an override reason.'); return }
    if (!overrideSeverity && overridePriority === '') { alert('Set at least one of severity or priority score.'); return }
    setSaving(true)
    try {
      const payload = { reason: overrideReason }
      if (overrideSeverity) payload.severity = overrideSeverity
      if (overridePriority !== '') payload.priority_score = parseFloat(overridePriority)
      await overrideAssessment(r.id, payload)
      onOverrideSuccess()
    } catch (e) {
      alert(e.message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="card" style={{ marginTop: 16 }}>
      <div className="card-title">📸📐 Two-View Assessment</div>

      {/* Disclaimer */}
      <div style={{ fontSize: 12, color: 'var(--muted)', background: 'var(--surface2)', borderRadius: 8, padding: '8px 12px', marginBottom: 14, lineHeight: 1.6 }}>
        Confidence is detection certainty, not severity.
        Centimetres appear only when a ruler or camera calibration was supplied.
        Depth stays “Unknown / Requires Additional Measurement” unless a side-view reference scale was supplied.
      </div>

      {/* Combined result row */}
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 10, marginBottom: 14 }}>
        <div>
          <div style={{ fontSize: 11, color: 'var(--muted)' }}>Combined Severity</div>
          <div style={{ fontSize: 20, fontWeight: 700, color: severityColor(ca.severity) }}>
            {ca.severity || '—'}
          </div>
          {r.admin_verified_severity && (
            <div style={{ fontSize: 11, color: '#15803D', marginTop: 2 }}>Admin: {r.admin_verified_severity}</div>
          )}
        </div>
        <div>
          <div style={{ fontSize: 11, color: 'var(--muted)' }}>Priority Score</div>
          <div style={{ fontSize: 20, fontWeight: 700, color: 'var(--text)' }}>
            {ca.priority_score != null ? ca.priority_score.toFixed(0) : '—'}
          </div>
          {r.admin_override_priority != null && (
            <div style={{ fontSize: 11, color: '#15803D', marginTop: 2 }}>Admin: {r.admin_override_priority.toFixed(0)}</div>
          )}
        </div>
        <div>
          <div style={{ fontSize: 11, color: 'var(--muted)' }}>Category</div>
          <div style={{ fontSize: 13, fontWeight: 600, color: 'var(--text)', marginTop: 4 }}>
            {ca.priority_category || '—'}
          </div>
        </div>
      </div>

      {/* Quality + manual review flags */}
      <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap', marginBottom: 10 }}>
        {ca.quality && (
          <span style={{ fontSize: 12, color: 'var(--muted)' }}>Quality: <strong style={{ color: 'var(--text)' }}>{ca.quality}</strong></span>
        )}
        {ca.manual_review && (
          <span style={{ fontSize: 12, background: '#FFF7ED', color: '#92400E', borderRadius: 6, padding: '2px 10px' }}>⚠ Needs Manual Review</span>
        )}
        {r.model_version_two_view && (
          <span style={{ fontSize: 11, color: '#64748b' }}>Model: {r.model_version_two_view}</span>
        )}
      </div>

      <MeasurementPanel r={r} />

      {/* AI explanation */}
      {ca.explanation && (
        <div style={{ fontSize: 12, color: 'var(--muted)', lineHeight: 1.6, marginBottom: 14, borderLeft: '2px solid var(--border)', paddingLeft: 10 }}>
          {ca.explanation}
        </div>
      )}

      {/* View images side-by-side */}
      {(r.top_view_image_path || r.side_view_image_path) && (
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8, marginBottom: 14 }}>
          <div>
            <div style={{ fontSize: 11, color: 'var(--muted)', marginBottom: 4 }}>📷 TOP VIEW</div>
            {r.top_view_image_path
              ? <img src={r.top_view_image_path} alt="Top view"
                  style={{ width: '100%', height: 140, objectFit: 'cover', borderRadius: 8, border: '1px solid var(--border)' }}
                  onError={e => { e.target.style.display = 'none' }} />
              : <div style={{ height: 140, display: 'flex', alignItems: 'center', justifyContent: 'center', color: 'var(--muted)', background: 'var(--surface-2)', borderRadius: 8 }}>N/A</div>
            }
            {r.top_view_confidence != null && (
              <div style={{ fontSize: 11, color: 'var(--muted)', marginTop: 4 }}>Conf: {(r.top_view_confidence * 100).toFixed(0)}%</div>
            )}
          </div>
          <div>
            <div style={{ fontSize: 11, color: 'var(--muted)', marginBottom: 4 }}>📐 SIDE VIEW</div>
            {r.side_view_image_path
              ? <img src={r.side_view_image_path} alt="Side view"
                  style={{ width: '100%', height: 140, objectFit: 'cover', borderRadius: 8, border: '1px solid var(--border)' }}
                  onError={e => { e.target.style.display = 'none' }} />
              : <div style={{ height: 140, display: 'flex', alignItems: 'center', justifyContent: 'center', color: 'var(--muted)', background: 'var(--surface-2)', borderRadius: 8 }}>N/A</div>
            }
            <div style={{ fontSize: 11, color: 'var(--muted)', marginTop: 4 }}>
              {r.depth_note || 'Depth: Unknown / Requires Additional Measurement'}
            </div>
            {r.side_view_confidence != null && (
              <div style={{ fontSize: 11, color: 'var(--muted)' }}>Conf: {(r.side_view_confidence * 100).toFixed(0)}%</div>
            )}
          </div>
        </div>
      )}

      {/* Admin override form */}
      <div style={{ borderTop: '1px solid var(--border)', paddingTop: 14, marginTop: 4 }}>
        <div style={{ fontSize: 13, fontWeight: 600, color: 'var(--text)', marginBottom: 10 }}>🔧 Admin Override</div>
        <div style={{ fontSize: 11, color: '#64748b', marginBottom: 10 }}>
          Original AI values are preserved. Your override is recorded separately in the audit trail.
        </div>
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10, marginBottom: 10 }}>
          <div className="form-group" style={{ marginBottom: 0 }}>
            <label style={{ fontSize: 12 }}>Override Severity</label>
            <select value={overrideSeverity} onChange={e => setOverrideSeverity(e.target.value)}>
              <option value="">— keep AI value —</option>
              <option value="LOW">LOW</option>
              <option value="MEDIUM">MEDIUM</option>
              <option value="HIGH">HIGH</option>
            </select>
          </div>
          <div className="form-group" style={{ marginBottom: 0 }}>
            <label style={{ fontSize: 12 }}>Override Priority Score (0–100)</label>
            <input type="number" min="0" max="100" step="0.5"
              placeholder="— keep AI value —"
              value={overridePriority}
              onChange={e => setOverridePriority(e.target.value)} />
          </div>
        </div>
        <div className="form-group">
          <label style={{ fontSize: 12 }}>Override Reason (required)</label>
          <textarea rows={2}
            placeholder="Explain why you are overriding the AI assessment…"
            value={overrideReason}
            onChange={e => setOverrideReason(e.target.value)} />
        </div>
        <button className="btn btn-primary" onClick={handleOverride}
          disabled={saving || !overrideReason.trim()}
          style={{ width: '100%', justifyContent: 'center' }}>
          {saving ? 'Saving…' : '💾 Save Override'}
        </button>
        {r.admin_override_reason && (
          <div style={{ marginTop: 10, fontSize: 12, color: '#15803D', background: '#F0FDF4', borderRadius: 8, padding: '8px 12px' }}>
            ✓ Previous override: "{r.admin_override_reason}"
          </div>
        )}
      </div>
    </div>
  )
}

// ── Waste Classification Panel (read-only audit view) ─────────────────────────
function WasteClassificationPanel({ r }) {
  const probs = r.waste_probabilities && typeof r.waste_probabilities === 'object'
    ? r.waste_probabilities
    : null
  const aiPrediction = getAiPredictedWasteClass(probs)
  const confValue = r.waste_confidence != null ? r.waste_confidence : r.confidence
  const confPct = confValue != null ? (confValue * 100).toFixed(1) : '—'
  const isManual = Boolean(r.waste_manual_override)
  const confirmedCategory = r.waste_category || 'Unclassified'
  const aiDiffers = Boolean(aiPrediction && confirmedCategory && aiPrediction.category !== confirmedCategory)
  const isLowConf = confValue != null && confValue < 0.60

  return (
    <div className="card" style={{ marginBottom: 16 }}>
      <div className="card-title" style={{ justifyContent: 'space-between', flexWrap: 'wrap' }}>
        <span>🗑 Waste Classification</span>
        <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
          <span className="badge badge-type-waste">WASTE</span>
          {isManual ? (
            <span className="badge badge-manual">Manual Override / User Confirmed</span>
          ) : (
            <span className="badge badge-low">AI Accepted</span>
          )}
        </div>
      </div>

      {/* Distinct comparison: User-Confirmed Category vs AI Prediction */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 12, marginBottom: 16 }}>
        <div style={{
          padding: 12,
          borderRadius: 10,
          background: 'var(--surface2)',
          border: '1px solid var(--border)',
        }}>
          <div style={{ fontSize: 11, color: 'var(--muted)', fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.04em' }}>
            User-Confirmed Category
          </div>
          <div style={{ marginTop: 8, display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
            <span className={`badge badge-waste-${wasteCategorySlug(confirmedCategory)}`} style={{ fontSize: 13, padding: '4px 10px' }}>
              {confirmedCategory}
            </span>
          </div>
          <div style={{ fontSize: 12, color: 'var(--muted)', marginTop: 6 }}>
            {isManual
              ? (aiDiffers
                  ? `Reporter overrode AI prediction (${aiPrediction.category}) — preserved read-only.`
                  : 'Reporter manually confirmed this category.')
              : 'Citizen confirmed the AI prediction.'}
          </div>
        </div>

        <div style={{
          padding: 12,
          borderRadius: 10,
          background: 'var(--surface2)',
          border: '1px solid var(--border)',
        }}>
          <div style={{ fontSize: 11, color: 'var(--muted)', fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.04em' }}>
            AI Model Prediction
          </div>
          <div style={{ marginTop: 8, display: 'flex', alignItems: 'baseline', gap: 8, flexWrap: 'wrap' }}>
            <strong style={{ fontSize: 16, color: 'var(--text)' }}>
              {aiPrediction ? aiPrediction.category : confirmedCategory}
            </strong>
            <span style={{ fontSize: 14, fontWeight: 700, color: isLowConf ? 'var(--medium)' : 'var(--accent-text)' }}>
              {confPct}% confidence
            </span>
          </div>
          <div style={{ fontSize: 12, color: 'var(--muted)', marginTop: 6 }}>
            {isLowConf
              ? 'Below 60% confidence threshold — manual confirmation required.'
              : 'Above 60% confidence threshold.'}
          </div>
        </div>
      </div>

      {/* Class probability breakdown */}
      {probs ? (
        <div>
          <div style={{ fontSize: 12, fontWeight: 700, color: 'var(--muted)', marginBottom: 10 }}>
            Class Probability Breakdown
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            {WASTE_CATEGORIES.map(cat => {
              const raw = Number(probs[cat] ?? 0)
              const pct = Number.isFinite(raw) ? Math.max(0, Math.min(100, raw * 100)) : 0
              const isConfirmedCat = cat === confirmedCategory
              const isAiCat = aiPrediction?.category === cat
              const barColor = WASTE_CATEGORY_COLORS[cat] || 'var(--primary)'
              return (
                <div key={cat}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: 13, marginBottom: 4, gap: 8 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
                      <strong style={{ color: 'var(--text)' }}>{cat}</strong>
                      {isAiCat && (
                        <span className="badge badge-verified" style={{ fontSize: 10 }}>AI Top</span>
                      )}
                      {isConfirmedCat && (
                        <span className="badge badge-low" style={{ fontSize: 10 }}>User Confirmed</span>
                      )}
                    </div>
                    <span style={{ fontFamily: 'monospace', fontSize: 12, fontWeight: 700, color: 'var(--text)' }}>
                      {pct.toFixed(1)}%
                    </span>
                  </div>
                  <div className="prob-bar-track">
                    <div className="prob-bar-fill" style={{ width: `${pct.toFixed(1)}%`, background: barColor }} />
                  </div>
                </div>
              )
            })}
          </div>
        </div>
      ) : (
        <div style={{ fontSize: 12, color: 'var(--muted)' }}>
          Detailed per-class probabilities are not stored for this report.
        </div>
      )}
    </div>
  )
}

function resolveAssignedWorkerLabel(r, workers = []) {
  if (r.assignment?.worker_name) {
    return `${r.assignment.worker_name}${r.assignment.worker_id ? ` (${r.assignment.worker_id})` : ''}`
  }
  if (r.assigned_worker_name) {
    return r.assigned_worker_name
  }
  if (r.status !== 'resolved') {
    return 'Unassigned'
  }

  const history = Array.isArray(r.status_history) ? [...r.status_history].reverse() : []
  for (const h of history) {
    const reason = h?.reason || ''
    const pkMatch = reason.match(/worker_id=([0-9a-fA-F-]{36})\)/)
    if (pkMatch) {
      const w = workers.find(item => item.id === pkMatch[1])
      if (w?.full_name) {
        return `${w.full_name}${w.worker_id ? ` (${w.worker_id})` : ''}`
      }
    }
    const codeMatch = reason.match(/Assigned to worker\s+([^\s)]+)/i)
    if (codeMatch) {
      const code = codeMatch[1]
      const w = workers.find(item => item.worker_id === code || item.id === code)
      if (w?.full_name) {
        return `${w.full_name}${w.worker_id ? ` (${w.worker_id})` : ''}`
      }
    }
  }
  return 'Completed (see history)'
}

// ── Main component ─────────────────────────────────────────────────────────────
export default function ReportDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [report, setReport]   = useState(null)
  const [workers, setWorkers] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError]     = useState('')
  const [newStatus, setNewStatus] = useState('')
  const [reason, setReason]   = useState('')
  const [updating, setUpdating] = useState(false)
  const [dupUpdating, setDupUpdating] = useState(false)
  const [toast, setToast]     = useState(null)

  const loadReport = useCallback(async () => {
    try {
      const r = await fetchReport(id)
      if (r.status === 'resolved' && !r.assignment?.worker_name && !r.assigned_worker_name) {
        const wList = await fetchWorkers().catch(() => [])
        setWorkers(Array.isArray(wList) ? wList : [])
      }
      setReport(r)
      setNewStatus(r.status)
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }, [id])

  useEffect(() => { loadReport() }, [loadReport])

  async function handleStatusUpdate() {
    if (newStatus === report.status) return
    setUpdating(true)
    try {
      await updateStatus(id, newStatus, reason)
      setReport(prev => ({ ...prev, status: newStatus }))
      setToast({ msg: `Status updated to ${newStatus.replace(/_/g, ' ')}`, type: 'success' })
      setReason('')
    } catch (e) {
      setToast({ msg: e.message, type: 'error' })
    } finally {
      setUpdating(false)
    }
  }

  async function handleDuplicateAction(action) {
    setDupUpdating(true)
    try {
      const updated = await confirmDuplicate(id, action)
      setReport(prev => ({ ...prev, duplicate_status: updated.duplicate_status }))
      const label = action === 'confirm' ? 'Confirmed as duplicate' : 'Marked as valid report'
      setToast({ msg: `✓ ${label}`, type: 'success' })
    } catch (e) {
      setToast({ msg: e.message, type: 'error' })
    } finally {
      setDupUpdating(false)
    }
  }

  if (loading) return <div className="spinner-wrap"><div className="spinner"/></div>
  if (error)   return <div className="empty"><div className="empty-icon">⚠</div><p>{error}</p></div>
  if (!report) return null

  const r = report
  const isWaste   = r.complaint_type === 'WASTE'
  const dupStatus = r.duplicate_status || 'NONE'
  const dupColor  = DUP_COLORS[dupStatus] || DUP_COLORS.NONE
  const hasDup    = dupStatus !== 'NONE'
  const assignedWorkerLabel = resolveAssignedWorkerLabel(r, workers)

  return (
    <div>
      {toast && <Toast msg={toast.msg} type={toast.type} onClose={() => setToast(null)} />}

      {/* Back + ID + Type badge */}
      <div style={{ marginBottom: 20, display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
        <button className="btn btn-ghost" onClick={() => navigate(-1)}>← Back</button>
        <span className={`badge ${isWaste ? 'badge-type-waste' : 'badge-type-pothole'}`}>
          {isWaste ? 'WASTE' : 'POTHOLE'}
        </span>
        {isWaste && r.waste_category && (
          <span className={`badge badge-waste-${wasteCategorySlug(r.waste_category)}`}>
            {r.waste_category}
          </span>
        )}
        <span style={{ fontFamily: 'monospace', fontSize: 13, color: 'var(--muted)' }}>{r.id}</span>
      </div>

      {/* ── Duplicate Banner ── */}
      {hasDup && (
        <div style={{
          marginBottom: 20,
          padding: '16px 20px',
          borderRadius: 12,
          border: `1.5px solid ${dupColor.border}`,
          background: dupColor.bg,
        }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 10 }}>
            <span style={{ fontSize: 20 }}>
              {dupStatus === 'CONFIRMED' ? '🔴' : dupStatus === 'REJECTED' ? '✅' : '⚠️'}
            </span>
            <strong style={{ color: dupColor.text, fontSize: 15 }}>
              {dupStatus === 'POSSIBLE'  && (isWaste ? 'Possible Duplicate Waste Complaint' : 'Possible Duplicate Pothole')}
              {dupStatus === 'CONFIRMED' && 'Confirmed Duplicate'}
              {dupStatus === 'REJECTED'  && 'Marked as Valid Report'}
            </strong>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '6px 20px', marginBottom: 12 }}>
            {r.duplicate_of && (
              <div className="detail-row">
                <span className="detail-key">Existing Complaint</span>
                <span className="detail-val" style={{ fontFamily: 'monospace', fontSize: 12 }}>
                  {r.duplicate_of.substring(0, 8)}…
                </span>
              </div>
            )}
            {r.duplicate_similarity != null && (
              <div className="detail-row">
                <span className="detail-key">Image Similarity</span>
                <span className="detail-val" style={{ color: dupColor.text, fontWeight: 600 }}>
                  {r.duplicate_similarity.toFixed(1)}%
                </span>
              </div>
            )}
            {r.duplicate_distance_meters != null && (
              <div className="detail-row">
                <span className="detail-key">Distance</span>
                <span className="detail-val">{r.duplicate_distance_meters.toFixed(1)} m</span>
              </div>
            )}
            <div className="detail-row">
              <span className="detail-key">User Choice</span>
              <span className="detail-val">
                {r.user_confirmed_submission ? '⚡ Submit Anyway' : 'Normal Submit'}
              </span>
            </div>
          </div>

          {dupStatus === 'POSSIBLE' && (
            <div style={{ display: 'flex', gap: 10, marginTop: 4 }}>
              <button
                className="btn btn-primary"
                style={{ background: '#15803D', borderColor: '#15803D', fontSize: 13 }}
                disabled={dupUpdating}
                onClick={() => handleDuplicateAction('reject')}
              >
                ✓ Mark as Valid Report
              </button>
              <button
                className="btn btn-ghost"
                style={{ borderColor: '#DC2626', color: '#DC2626', fontSize: 13 }}
                disabled={dupUpdating}
                onClick={() => handleDuplicateAction('confirm')}
              >
                🔴 Confirm Duplicate
              </button>
            </div>
          )}
        </div>
      )}

      <div className="detail-grid">

        {/* ── Left column ──────────────────────────────────── */}
        <div>
          {/* Image */}
          <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
            {r.image_url
              ? <img className="detail-image" src={r.image_url} alt={isWaste ? 'waste complaint' : 'pothole'}
                  style={{ width: '100%', maxHeight: 300, objectFit: 'cover', display: 'block' }}
                  onError={e => { e.target.style.display = 'none' }} />
              : <div style={{ height: 200, display: 'flex', alignItems: 'center',
                  justifyContent: 'center', fontSize: 40, color: 'var(--muted)' }}>📷</div>
            }
          </div>

          {/* Status update */}
          <div className="card" style={{ marginTop: 16 }}>
            <div className="card-title">🔄 Update Status</div>
            <div className="form-group">
              <label>New Status</label>
              <select value={newStatus} onChange={e => setNewStatus(e.target.value)}>
                {STATUS_FLOW.map(s => (
                  <option key={s} value={s}>
                    {s.replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase())}
                  </option>
                ))}
              </select>
            </div>
            <div className="form-group">
              <label>Reason (optional)</label>
              <textarea rows={2} value={reason} onChange={e => setReason(e.target.value)}
                placeholder="Admin note for this status change…" />
            </div>
            <button className="btn btn-primary" onClick={handleStatusUpdate}
              disabled={updating || newStatus === report.status}
              style={{ width: '100%', justifyContent: 'center' }}>
              {updating ? 'Updating…' : 'Update Status'}
            </button>
          </div>

          {/* Worker Assignment Panel */}
          <AssignWorkerPanel
            reportId={r.id}
            reportStatus={r.status}
            isWaste={isWaste}
            assignment={r.assignment}
            onAssigned={() => { setLoading(true); loadReport(); setToast({ msg: 'Assignment updated!', type: 'success' }) }}
          />

          {/* Before / After comparison (shown whenever worker uploaded an after-photo) */}
          {r.assignment?.after_image_url && (
            <div className="card" style={{ marginTop: 16, padding: 0, overflow: 'hidden' }}>
              <div style={{ padding: '12px 16px 8px', fontWeight: 600, fontSize: 13 }}>🔄 Before vs After</div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 2 }}>
                <div>
                  <div style={{ fontSize: 11, color: 'var(--muted)', padding: '0 8px 4px', textAlign: 'center' }}>BEFORE</div>
                  {r.image_url
                    ? <img src={r.image_url} alt="Before" style={{ width: '100%', height: 160, objectFit: 'cover', display: 'block' }} />
                    : <div style={{ height: 160, display: 'flex', alignItems: 'center', justifyContent: 'center', color: 'var(--muted)' }}>📷</div>
                  }
                </div>
                <div>
                  <div style={{ fontSize: 11, color: 'var(--muted)', padding: '0 8px 4px', textAlign: 'center' }}>AFTER</div>
                  <img src={r.assignment.after_image_url} alt="After" style={{ width: '100%', height: 160, objectFit: 'cover', display: 'block' }}
                    onError={e => { e.target.style.display = 'none' }} />
                </div>
              </div>
            </div>
          )}

        </div>{/* ── end left column ── */}

        {/* ── Right column ─────────────────────────────────── */}
        <div>

          {/* Reporter Info card */}
          <div className="card" style={{
            marginBottom: 16,
            background: r.reporter?.name ? 'var(--primary-s)' : undefined,
            border: r.reporter?.name ? '1px solid #BFDBFE' : undefined
          }}>
            <div className="card-title">👤 Reporter Info</div>
            {r.reporter?.name ? (
              <>
                <div className="detail-row">
                  <span className="detail-key">Name</span>
                  <span className="detail-val" style={{ fontWeight: 600 }}>{r.reporter.name}</span>
                </div>
                {r.reporter.email && (
                  <div className="detail-row">
                    <span className="detail-key">Email</span>
                    <span className="detail-val">
                      <a href={`mailto:${r.reporter.email}`} style={{ color: 'var(--primary)' }}>
                        {r.reporter.email}
                      </a>
                    </span>
                  </div>
                )}
                {r.reporter.phone && (
                  <div className="detail-row">
                    <span className="detail-key">Mobile</span>
                    <span className="detail-val">
                      <a href={`tel:${r.reporter.phone}`} style={{ color: 'var(--primary)' }}>
                        📞 {r.reporter.phone}
                      </a>
                    </span>
                  </div>
                )}
              </>
            ) : (
              <div style={{ color: 'var(--muted)', fontSize: 13 }}>
                Anonymous submission — user not logged in
              </div>
            )}
          </div>

          {/* Waste Classification Panel (WASTE complaints only) */}
          {isWaste && <WasteClassificationPanel r={r} />}

          {/* Report Details card */}
          <div className="card">
            <div className="card-title">{isWaste ? '📄 Waste Complaint Details' : '📄 Report Details'}</div>

            <div className="detail-row">
              <span className="detail-key">{isWaste ? 'Complaint ID' : 'Pothole ID'}</span>
              <span className="detail-val" style={{ fontFamily: 'monospace', fontSize: 12 }}>{r.id}</span>
            </div>
            <div className="detail-row">
              <span className="detail-key">Complaint Type</span>
              <span className="detail-val">
                <span className={`badge ${isWaste ? 'badge-type-waste' : 'badge-type-pothole'}`}>
                  {isWaste ? 'WASTE' : 'POTHOLE'}
                </span>
              </span>
            </div>
            {isWaste ? (
              <>
                <div className="detail-row">
                  <span className="detail-key">Waste Category</span>
                  <span className="detail-val">
                    <span className={`badge badge-waste-${wasteCategorySlug(r.waste_category)}`}>
                      {r.waste_category || 'Unclassified'}
                    </span>
                  </span>
                </div>
                <div className="detail-row">
                  <span className="detail-key">Manual Override</span>
                  <span className="detail-val">
                    {r.waste_manual_override ? 'Yes (User confirmed / corrected)' : 'No (AI accepted)'}
                  </span>
                </div>
                <div className="detail-row">
                  <span className="detail-key">Classification Confidence</span>
                  <span className="detail-val">
                    {(((r.waste_confidence ?? r.confidence) || 0) * 100).toFixed(1)}%
                  </span>
                </div>
              </>
            ) : (
              <>
                <div className="detail-row">
                  <span className="detail-key">Severity</span>
                  <span className="detail-val"><Badge cls={r.severity} text={r.severity} /></span>
                </div>
                <div className="detail-row">
                  <span className="detail-key">Priority</span>
                  <span className="detail-val"><Badge cls={r.priority} text={r.priority} /></span>
                </div>
                <div className="detail-row">
                  <span className="detail-key">Confidence</span>
                  <span className="detail-val">{(r.confidence * 100).toFixed(1)}%</span>
                </div>
              </>
            )}
            <div className="detail-row">
              <span className="detail-key">Status</span>
              <span className="detail-val">
                <Badge cls={r.status} text={r.status?.replace(/_/g, ' ')} />
              </span>
            </div>
            <div className="detail-row">
              <span className="detail-key">Assigned Worker</span>
              <span className="detail-val">{assignedWorkerLabel}</span>
            </div>
            {r.assignment?.completion_notes && (
              <div className="detail-row">
                <span className="detail-key">Worker Notes</span>
                <span className="detail-val">{r.assignment.completion_notes}</span>
              </div>
            )}
            <div className="detail-row">
              <span className="detail-key">Dup. Status</span>
              <span className="detail-val" style={{ color: dupColor.text, fontWeight: dupStatus !== 'NONE' ? 600 : 400 }}>
                {dupStatus}
              </span>
            </div>
            {!isWaste && (
              <div className="detail-row">
                <span className="detail-key">Detected At</span>
                <span className="detail-val" style={{ fontSize: 12 }}>
                  {new Date(r.detected_at).toLocaleString()}
                </span>
              </div>
            )}
            <div className="detail-row">
              <span className="detail-key">{isWaste ? 'Submitted At' : 'Created At'}</span>
              <span className="detail-val" style={{ fontSize: 12 }}>
                {new Date(r.created_at).toLocaleString()}
              </span>
            </div>

            {/* GPS */}
            {(r.latitude !== 0 || r.longitude !== 0) && (
              <>
                <div className="detail-row">
                  <span className="detail-key">Latitude</span>
                  <span className="detail-val">{r.latitude?.toFixed(6)}</span>
                </div>
                <div className="detail-row">
                  <span className="detail-key">Longitude</span>
                  <span className="detail-val">{r.longitude?.toFixed(6)}</span>
                </div>
                {r.address && (
                  <div className="detail-row">
                    <span className="detail-key">Address</span>
                    <span className="detail-val" style={{ fontSize: 12 }}>{r.address}</span>
                  </div>
                )}
                <div className="detail-row">
                  <span className="detail-key">Map</span>
                  <span className="detail-val">
                    <a href={`https://maps.google.com/?q=${r.latitude},${r.longitude}`}
                      target="_blank" rel="noreferrer" style={{ color: 'var(--primary)' }}>
                      Open in Google Maps ↗
                    </a>
                  </span>
                </div>
              </>
            )}

            {!isWaste && (
              <>
                <div className="detail-row">
                  <span className="detail-key">Pothole Area</span>
                  <span className="detail-val">{(r.pothole_area_ratio * 100).toFixed(2)}% of frame</span>
                </div>
                <div className="detail-row">
                  <span className="detail-key">Image Size</span>
                  <span className="detail-val">{r.image_width} × {r.image_height} px</span>
                </div>
              </>
            )}

            {r.notes && (
              <div className="detail-row">
                <span className="detail-key">Notes</span>
                <span className="detail-val">{r.notes}</span>
              </div>
            )}

            {/* Status history */}
            {r.status_history?.length > 0 && (
              <div style={{ marginTop: 16 }}>
                <div className="card-title" style={{ fontSize: 13, marginBottom: 8 }}>
                  🕐 Status History
                </div>
                {r.status_history.map((h, i) => (
                  <div key={i} style={{
                    fontSize: 12, padding: '6px 0',
                    borderBottom: '1px solid var(--border)', color: 'var(--muted)'
                  }}>
                    <Badge cls={h.from_status} text={h.from_status} />
                    {' → '}
                    <Badge cls={h.to_status} text={h.to_status} />
                    {h.reason && <span style={{ marginLeft: 8 }}>"{h.reason}"</span>}
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Two-view assessment panel (pothole complaints only) */}
          {!isWaste && (
            <DualAssessmentPanel
              r={r}
              onOverrideSuccess={() => {
                setToast({ msg: '✓ Assessment override saved', type: 'success' })
                loadReport()
              }}
            />
          )}

        </div>
      </div>
    </div>
  )
}
