import React, { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { fetchMapMarkers } from '../api'
import { WASTE_CATEGORIES, WASTE_CATEGORY_COLORS, escapeHtml } from '../wasteConstants'

const SEV_COLOR = { low: '#15803D', medium: '#D97706', high: '#DC2626' }

export default function MapPage() {
  const mapRef    = useRef(null)
  const leafletRef = useRef(null)
  const markersRef = useRef([])
  const navigate  = useNavigate()
  const [complaintType, setComplaintType] = useState('')
  const [wasteCategory, setWasteCategory] = useState('')
  const [severity, setSeverity]           = useState('')
  const [status, setStatus]               = useState('')
  const [count, setCount]                 = useState(0)
  const [loading, setLoading]             = useState(true)
  const [error, setError]                 = useState('')
  const [fromDate, setFromDate]           = useState('')
  const [toDate, setToDate]               = useState('')
  const boundsRef = useRef([])

  // Init map once
  useEffect(() => {
    if (leafletRef.current) return
    const L = window.L
    if (!L) return

    const map = L.map(mapRef.current, { zoomControl: true })
      .setView([20.5937, 78.9629], 5)

    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '© <a href="https://openstreetmap.org/copyright">OpenStreetMap</a>'
    }).addTo(map)

    leafletRef.current = map
    return () => { map.remove(); leafletRef.current = null }
  }, [])

  // Load / reload markers
  useEffect(() => {
    const map = leafletRef.current
    if (!map) { setLoading(false); return }

    setLoading(true)
    setError('')

    markersRef.current.forEach(m => map.removeLayer(m))
    markersRef.current = []

    fetchMapMarkers({
      complaintType: complaintType || 'ALL',
      wasteCategory: wasteCategory || undefined,
      severity: severity || undefined,
      status: status || undefined,
    })
      .then(data => {
        let rows = data || []
        if (fromDate) rows = rows.filter(r => (r.detected_at || '').slice(0, 10) >= fromDate)
        if (toDate) rows = rows.filter(r => (r.detected_at || '').slice(0, 10) <= toDate)
        setCount(rows.length)
        const realMarkers = rows.filter(r => r.latitude !== 0 || r.longitude !== 0)
        const latLngs = []
        const group = window.L.markerClusterGroup
          ? window.L.markerClusterGroup({ showCoverageOnHover: false, maxClusterRadius: 48 })
          : window.L.layerGroup()

        realMarkers.forEach(r => {
          const isWaste = r.complaint_type === 'WASTE'
          const c = isWaste
            ? (WASTE_CATEGORY_COLORS[r.waste_category] || '#059669')
            : (SEV_COLOR[r.severity] || '#1D4ED8')

          const icon = isWaste
            ? window.L.divIcon({
                html: `<div style="
                  width:22px;height:22px;border-radius:6px;
                  background:${c};
                  border:2px solid #fff;
                  box-shadow:0 1px 4px rgba(15,23,42,0.4);
                  display:flex;align-items:center;justify-content:center;
                  color:#fff;font-size:11px;font-weight:800;
                ">W</div>`,
                className: '',
                iconSize: [22, 22],
                iconAnchor: [11, 11],
                popupAnchor: [0, -14],
              })
            : window.L.divIcon({
                html: `<div style="
                  width:22px;height:22px;border-radius:50% 50% 50% 0;
                  background:${c};transform:rotate(-45deg);
                  border:2px solid #fff;
                  box-shadow:0 1px 4px rgba(15,23,42,0.35);
                "></div>`,
                className: '',
                iconSize: [22, 22],
                iconAnchor: [11, 22],
                popupAnchor: [0, -24],
              })

          const safeId = escapeHtml(r.id)
          const safeImg = r.image_url ? escapeHtml(r.image_url) : ''
          const safeStatus = escapeHtml(String(r.status || '').replace(/_/g, ' '))
          const safeAddr = escapeHtml(r.address || `${Number(r.latitude).toFixed(5)}, ${Number(r.longitude).toFixed(5)}`)
          const confPct = Math.round(((isWaste ? (r.waste_confidence ?? r.confidence) : r.confidence) || 0) * 100)
          const dateStr = r.detected_at ? escapeHtml(new Date(r.detected_at).toLocaleDateString()) : '—'

          const headerHtml = isWaste
            ? `<div style="font-weight:700;margin-bottom:8px;color:#0F172A">WASTE · ${escapeHtml(r.waste_category || 'Unclassified')}</div>`
            : `<div style="font-weight:700;margin-bottom:8px">${escapeHtml(String(r.severity || '').toUpperCase())} severity</div>`

          const bodyRowsHtml = isWaste
            ? `
                <tr><td>Type</td><td style="font-weight:700;text-align:right;color:#065F46">WASTE</td></tr>
                <tr><td>Category</td><td style="color:${c};font-weight:700;text-align:right">${escapeHtml(r.waste_category || '—')}</td></tr>
                <tr><td>Confidence</td><td style="text-align:right;color:#0F172A">${confPct}%</td></tr>
                <tr><td>Location</td><td style="text-align:right;color:#0F172A;max-width:170px">${safeAddr}</td></tr>
                <tr><td>Status</td><td style="text-align:right;color:#0F172A">${safeStatus}</td></tr>
                <tr><td>Date</td><td style="text-align:right;color:#0F172A">${dateStr}</td></tr>
              `
            : `
                <tr><td>Severity</td><td style="color:${c};font-weight:700;text-align:right">${escapeHtml(r.severity)}</td></tr>
                <tr><td>Priority</td><td style="text-align:right;color:#0F172A">${escapeHtml(r.priority)}</td></tr>
                <tr><td>Confidence</td><td style="text-align:right;color:#0F172A">${confPct}%</td></tr>
                <tr><td>Status</td><td style="text-align:right;color:#0F172A">${safeStatus}</td></tr>
                <tr><td>Date</td><td style="text-align:right;color:#0F172A">${dateStr}</td></tr>
                <tr><td>Lat</td><td style="text-align:right;color:#0F172A">${Number(r.latitude).toFixed(5)}</td></tr>
                <tr><td>Lng</td><td style="text-align:right;color:#0F172A">${Number(r.longitude).toFixed(5)}</td></tr>
              `

          const popup = window.L.popup({ maxWidth: 320 }).setContent(`
            <div style="font-family:Source Sans 3,Segoe UI,sans-serif;padding:2px;color:#0F172A">
              ${headerHtml}
              ${safeImg ? `<img src="${safeImg}" alt="" style="width:100%;height:120px;object-fit:cover;border-radius:8px;margin-bottom:8px"/>` : ''}
              <table style="width:100%;font-size:13px;color:#64748B;border-collapse:collapse">
                ${bodyRowsHtml}
              </table>
              <button onclick="window.__navigateToReport('${safeId}')"
                style="width:100%;margin-top:10px;padding:8px;background:#1D4ED8;border:none;
                       border-radius:8px;color:#fff;font-weight:700;cursor:pointer;font-size:13px">
                Open complaint
              </button>
            </div>
          `)

          const marker = window.L.marker([r.latitude, r.longitude], { icon }).bindPopup(popup)
          group.addLayer(marker)
          latLngs.push([r.latitude, r.longitude])
        })

        group.addTo(map)
        markersRef.current = [group]
        boundsRef.current = latLngs
        if (latLngs.length === 1) map.setView(latLngs[0], 14)
        else if (latLngs.length > 1) map.fitBounds(latLngs, { padding: [40, 40] })
      })
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))

    // Expose navigate to popup button
    window.__navigateToReport = (id) => navigate(`/reports/${id}`)
  }, [complaintType, wasteCategory, severity, status, fromDate, toDate, navigate])

  function handleTypeChange(nextType) {
    setComplaintType(nextType)
    if (nextType === 'POTHOLE') {
      setWasteCategory('')
    } else if (nextType === 'WASTE') {
      setSeverity('')
    }
  }

  function handleWasteCatChange(nextCat) {
    setWasteCategory(nextCat)
    if (nextCat && complaintType === 'POTHOLE') {
      setComplaintType('WASTE')
    }
  }

  function clearFilters() {
    setComplaintType('')
    setWasteCategory('')
    setSeverity('')
    setStatus('')
    setFromDate('')
    setToDate('')
  }

  function resetMap() {
    const map = leafletRef.current
    if (!map) return
    const pts = boundsRef.current
    if (pts.length > 1) map.fitBounds(pts, { padding: [40, 40] })
    else if (pts.length === 1) map.setView(pts[0], 14)
    else map.setView([20.5937, 78.9629], 5)
  }

  const hasFilters = Boolean(complaintType || wasteCategory || severity || status || fromDate || toDate)

  return (
    <div>
      {/* Filter bar */}
      <div className="filter-bar" style={{ marginBottom: 16 }}>
        <select aria-label="Complaint Type" value={complaintType} onChange={e => handleTypeChange(e.target.value)}>
          <option value="">All types</option>
          <option value="POTHOLE">Pothole</option>
          <option value="WASTE">Waste</option>
        </select>

        <select
          aria-label="Waste Category"
          value={wasteCategory}
          disabled={complaintType === 'POTHOLE'}
          onChange={e => handleWasteCatChange(e.target.value)}
        >
          <option value="">All waste categories</option>
          {WASTE_CATEGORIES.map(c => <option key={c} value={c}>{c}</option>)}
        </select>

        <select aria-label="Severity" value={severity} disabled={complaintType === 'WASTE'} onChange={e => setSeverity(e.target.value)}>
          <option value="">All Severities</option>
          <option value="low">Low</option>
          <option value="medium">Medium</option>
          <option value="high">High</option>
        </select>

        <select aria-label="Status" value={status} onChange={e => setStatus(e.target.value)}>
          <option value="">All Statuses</option>
          <option value="pending">Pending</option>
          <option value="verified">Verified</option>
          <option value="assigned">Assigned</option>
          <option value="in_progress">In Progress</option>
          <option value="completed_by_worker">Awaiting Verification</option>
          <option value="resolved">Resolved</option>
        </select>

        <label className="sr-only" htmlFor="map-from">From date</label>
        <input id="map-from" type="date" value={fromDate} onChange={e => setFromDate(e.target.value)} />
        <label className="sr-only" htmlFor="map-to">To date</label>
        <input id="map-to" type="date" value={toDate} onChange={e => setToDate(e.target.value)} />
        <button className="btn btn-ghost" type="button" onClick={resetMap}>Fit map</button>
        {hasFilters && (
          <button className="btn btn-ghost" type="button" onClick={clearFilters}>
            Clear
          </button>
        )}
        <span style={{ marginLeft: 'auto', fontSize: 13, color: 'var(--muted)' }}>
          {loading ? 'Loading…' : error ? error : `${count} complaint${count !== 1 ? 's' : ''}`}
        </span>
      </div>

      {/* Legend */}
      <div style={{ display: 'flex', gap: 14, marginBottom: 12, fontSize: 12, flexWrap: 'wrap', alignItems: 'center' }}>
        <span style={{ fontWeight: 700, color: 'var(--muted)' }}>Potholes (pins):</span>
        {Object.entries(SEV_COLOR).map(([l, c]) => (
          <div key={l} style={{ display:'flex', alignItems:'center', gap:6 }}>
            <div style={{ width:12, height:12, borderRadius:'50%', background:c }}/>
            {l.charAt(0).toUpperCase() + l.slice(1)}
          </div>
        ))}
        <span style={{ fontWeight: 700, color: 'var(--muted)', marginLeft: 8 }}>Waste (W):</span>
        {Object.entries(WASTE_CATEGORY_COLORS).map(([l, c]) => (
          <div key={l} style={{ display:'flex', alignItems:'center', gap:6 }}>
            <div style={{ width:12, height:12, borderRadius:3, background:c }}/>
            {l}
          </div>
        ))}
        <span style={{ color:'var(--muted)', marginLeft:'auto' }}>
          Click a marker to view details
        </span>
      </div>

      {/* Map */}
      <div ref={mapRef} id="admin-leaflet-map" />
    </div>
  )
}
