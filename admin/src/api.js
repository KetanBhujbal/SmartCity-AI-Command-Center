/* ── API layer for Pothole Admin Dashboard ──────────────────────────────────
   All HTTP calls go through this module.
   Token stored in localStorage under 'ph_token'.
*/

/** Empty in dev/prod when the admin host proxies /api. Set VITE_API_URL only for a separate API origin. */
export function apiOrigin() {
  return (import.meta.env.VITE_API_URL || '').replace(/\/$/, '')
}

export function apiUrl(path) {
  return `${apiOrigin()}${path}`
}

const BASE = apiUrl('/api/v1')

function token() { return localStorage.getItem('ph_token') }

function authHeaders() {
  return { Authorization: `Bearer ${token()}`, 'Content-Type': 'application/json' }
}

function errorText(detail, status) {
  if (detail == null || detail === '') return `HTTP ${status}`
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    return detail.map(item => {
      if (typeof item === 'string') return item
      const where = Array.isArray(item?.loc) ? item.loc.filter(p => p !== 'body').join('.') : ''
      const msg = item?.msg || JSON.stringify(item)
      return where ? `${where}: ${msg}` : msg
    }).join('\n')
  }
  if (typeof detail === 'object') return detail.msg || detail.message || JSON.stringify(detail)
  return String(detail)
}

async function handle(res) {
  if (res.status === 401) { localStorage.removeItem('ph_token'); window.location.href = '/login'; }
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(errorText(err.detail, res.status))
  }
  if (res.status === 204) return null
  return res.json()
}

// ── Auth ─────────────────────────────────────────────────────────────────────

export async function login(email, password) {
  const body = new URLSearchParams({ username: email, password })
  const res = await fetch(`${BASE}/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    body,
  })
  const data = await handle(res)
  localStorage.setItem('ph_token', data.access_token)
  return data
}

export async function fetchMe() {
  return handle(await fetch(`${BASE}/auth/me`, { headers: authHeaders() }))
}

export async function fetchUsers() {
  return handle(await fetch(`${BASE}/users/`, { headers: authHeaders() }))
}

export function logout() { localStorage.removeItem('ph_token'); window.location.href = '/login' }
export function isLoggedIn() { return !!token() }

// ── Analytics ─────────────────────────────────────────────────────────────────

export async function fetchSummary(complaintType = 'POTHOLE') {
  const params = new URLSearchParams()
  if (complaintType) params.set('complaint_type', complaintType)
  return handle(await fetch(`${BASE}/analytics/summary?${params}`, { headers: authHeaders() }))
}

export async function fetchRecent(limit = 10, complaintType = 'POTHOLE') {
  const params = new URLSearchParams({ limit })
  if (complaintType) params.set('complaint_type', complaintType)
  return handle(await fetch(`${BASE}/analytics/recent?${params}`, { headers: authHeaders() }))
}

export async function fetchByMonth(complaintType = 'POTHOLE') {
  const params = new URLSearchParams()
  if (complaintType) params.set('complaint_type', complaintType)
  return handle(await fetch(`${BASE}/analytics/by-month?${params}`, { headers: authHeaders() }))
}

export async function fetchWorkerPerformance() {
  return handle(await fetch(`${BASE}/workers/performance`, { headers: authHeaders() }))
}

export async function fetchUnreadCount() {
  return handle(await fetch(`${BASE}/notifications/unread-count`, { headers: authHeaders() }))
}

// ── Reports ───────────────────────────────────────────────────────────────────

export async function fetchReports({
  page = 1,
  pageSize = 20,
  severity,
  status,
  priority,
  complaintType,
  wasteCategory,
  search,
  sort,
} = {}) {
  const params = new URLSearchParams({ page, page_size: pageSize })
  if (severity)      params.set('severity', severity)
  if (status)        params.set('status', status)
  if (priority)      params.set('priority', priority)
  if (complaintType) params.set('complaint_type', complaintType)
  if (wasteCategory) params.set('waste_category', wasteCategory)
  if (search)        params.set('search', search)
  if (sort)          params.set('sort', sort)
  return handle(await fetch(`${BASE}/reports/?${params}`, { headers: authHeaders() }))
}

export async function fetchReport(id) {
  return handle(await fetch(`${BASE}/reports/${id}`, { headers: authHeaders() }))
}

export async function updateStatus(id, status, reason = '') {
  return handle(await fetch(`${BASE}/reports/${id}/status`, {
    method: 'PUT',
    headers: authHeaders(),
    body: JSON.stringify({ status, reason }),
  }))
}

export async function fetchMapMarkers(severityOrOpts, status) {
  const opts = (severityOrOpts && typeof severityOrOpts === 'object')
    ? severityOrOpts
    : { severity: severityOrOpts, status }
  const params = new URLSearchParams()
  if (opts.severity)      params.set('severity', opts.severity)
  if (opts.status)        params.set('status', opts.status)
  if (opts.complaintType) params.set('complaint_type', opts.complaintType)
  if (opts.wasteCategory) params.set('waste_category', opts.wasteCategory)
  return handle(await fetch(`${BASE}/reports/map?${params}`, { headers: authHeaders() }))
}

export async function deleteReport(id) {
  return handle(await fetch(`${BASE}/reports/${id}`, {
    method: 'DELETE',
    headers: authHeaders(),
  }))
}

// ── Duplicate management ──────────────────────────────────────────────────────

export async function confirmDuplicate(id, action, reason = '') {
  return handle(await fetch(`${BASE}/reports/${id}/duplicate`, {
    method: 'PUT',
    headers: authHeaders(),
    body: JSON.stringify({ action, reason }),
  }))
}

// ── Workers ───────────────────────────────────────────────────────────────────

export async function fetchWorkers(workerType = '') {
  const qs = workerType ? `?worker_type=${encodeURIComponent(workerType)}` : ''
  return handle(await fetch(`${BASE}/workers/${qs}`, { headers: authHeaders() }))
}

export async function fetchWorker(id) {
  return handle(await fetch(`${BASE}/workers/${id}`, { headers: authHeaders() }))
}

export async function createWorker(data) {
  return handle(await fetch(`${BASE}/workers/`, {
    method: 'POST',
    headers: authHeaders(),
    body: JSON.stringify(data),
  }))
}

export async function updateWorker(id, data) {
  return handle(await fetch(`${BASE}/workers/${id}`, {
    method: 'PUT',
    headers: authHeaders(),
    body: JSON.stringify(data),
  }))
}

export async function deactivateWorker(id) {
  return handle(await fetch(`${BASE}/workers/${id}`, {
    method: 'DELETE',
    headers: authHeaders(),
  }))
}

export async function activateWorker(id) {
  return handle(await fetch(`${BASE}/workers/${id}/activate`, {
    method: 'PATCH',
    headers: authHeaders(),
  }))
}

export async function resetWorkerPassword(id, newPassword) {
  return handle(await fetch(`${BASE}/workers/${id}/reset-password`, {
    method: 'POST',
    headers: authHeaders(),
    body: JSON.stringify({ new_password: newPassword }),
  }))
}

export async function fetchWorkerStats(id) {
  return handle(await fetch(`${BASE}/workers/${id}/stats`, { headers: authHeaders() }))
}

export async function fetchWorkerAssignments(id) {
  return handle(await fetch(`${BASE}/workers/${id}/assignments`, { headers: authHeaders() }))
}

export async function fetchNearbyWorkers(reportId, limit = 10) {
  const params = new URLSearchParams({ limit: String(limit) })
  return handle(await fetch(`${BASE}/workers/nearby/${reportId}?${params}`, { headers: authHeaders() }))
}

// ── Assignments ───────────────────────────────────────────────────────────────

export async function assignWorker(complaintId, workerId, note = '') {
  return handle(await fetch(`${BASE}/assignments/`, {
    method: 'POST',
    headers: authHeaders(),
    body: JSON.stringify({
      complaint_id: complaintId,
      worker_id: workerId,
      note,
    }),
  }))
}

export async function reassignWorker(reportId, newWorkerId, reason = '') {
  return handle(await fetch(`${BASE}/assignments/reassign/${reportId}`, {
    method: 'POST',
    headers: authHeaders(),
    body: JSON.stringify({
      new_worker_id: newWorkerId,
      reason,
    }),
  }))
}

export async function approveCompletion(assignmentId) {
  return handle(await fetch(`${BASE}/assignments/${assignmentId}/approve`, {
    method: 'PATCH',
    headers: authHeaders(),
  }))
}

export async function rejectCompletion(assignmentId, reason) {
  return handle(await fetch(`${BASE}/assignments/${assignmentId}/reject`, {
    method: 'PATCH',
    headers: authHeaders(),
    body: JSON.stringify({ reason }),
  }))
}

// ── Presence ──────────────────────────────────────────────────────────────────

/**
 * Fetch all users with their current presence status (admin only).
 * @returns {Promise<Array>} list of { id, full_name, email, role, presence_status, last_seen, is_active }
 */
export async function fetchPresenceUsers() {
  return handle(await fetch(`${BASE}/admin/presence/users`, { headers: authHeaders() }))
}

/**
 * Fetch all workers with their presence + availability status (admin only).
 * @returns {Promise<Array>} list of { id, worker_id, full_name, area, presence_status, availability_status, last_seen, active_jobs, is_active }
 */
export async function fetchPresenceWorkers() {
  return handle(await fetch(`${BASE}/admin/presence/workers`, { headers: authHeaders() }))
}

/**
 * Create a WebSocket connection to receive real-time presence updates.
 *
 * Usage:
 *   const ws = createPresenceWebSocket()
 *   ws.onmessage = (e) => { const data = JSON.parse(e.data); ... }
 *   ws.onclose = () => { ... reconnect logic ... }
 *
 * Message format (type === "presence_update"):
 *   { type, user_id, role, status, availability_status, last_seen }
 *
 * @returns {WebSocket} raw WebSocket instance
 */
export function createPresenceWebSocket() {
  const t = token()
  if (!t) return null
  const origin = apiOrigin() || window.location.origin
  const url = new URL(origin)
  const proto = url.protocol === 'https:' ? 'wss:' : 'ws:'
  return new WebSocket(`${proto}//${url.host}/ws/presence?token=${encodeURIComponent(t)}`)
}

// ── Two-view assessment override ──────────────────────────────────────────────

/**
 * Admin override for AI-assessed severity and/or priority score.
 *
 * Keeps the original AI values; records admin decision separately.
 * Raises HTTP 422 if severity value is invalid.
 *
 * @param {string} reportId   UUID of the report
 * @param {object} payload    { severity?, priority_score?, reason }
 * @returns {Promise}         Updated ReportDetailResponse
 */
export async function overrideAssessment(reportId, payload) {
  const res = await fetch(`${BASE}/reports/${reportId}/override`, {
    method: 'PUT',
    headers: authHeaders(),
    body: JSON.stringify(payload),
  })
  return handle(res)
}
