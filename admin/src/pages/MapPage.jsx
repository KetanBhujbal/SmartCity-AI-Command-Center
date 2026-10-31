import React, { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { fetchMapMarkers } from '../api'

const SEV_COLOR = { low: '#15803D', medium: '#D97706', high: '#DC2626' }

export default function MapPage() {
  const mapRef    = useRef(null)
  const leafletRef = useRef(null)
  const markersRef = useRef([])
  const navigate  = useNavigate()
  const [severity, setSeverity] = useState('')
  const [status, setStatus]     = useState('')
  const [count, setCount]       = useState(0)
  const [loading, setLoading]   = useState(true)
  const [error, setError]       = useState('')
  const [fromDate, setFromDate] = useState('')
  const [toDate, setToDate] = useState('')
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

    fetchMapMarkers(severity || undefined, status || undefined)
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
          const c = SEV_COLOR[r.severity] || '#1D4ED8'
          const icon = window.L.divIcon({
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

          const popup = window.L.popup({ maxWidth: 320 }).setContent(`
            <div style="font-family:Source Sans 3,Segoe UI,sans-serif;padding:2px;color:#0F172A">
              <div style="font-weight:700;margin-bottom:8px">${String(r.severity || '').toUpperCase()} severity</div>
              ${r.image_url ? `<img src="${r.image_url}" alt="" style="width:100%;height:120px;object-fit:cover;border-radius:8px;margin-bottom:8px"/>` : ''}
              <table style="width:100%;font-size:13px;color:#64748B;border-collapse:collapse">
                <tr><td>Severity</td><td style="color:${c};font-weight:700;text-align:right">${r.severity}</td></tr>
                <tr><td>Priority</td><td style="text-align:right;color:#0F172A">${r.priority}</td></tr>
                <tr><td>Confidence</td><td style="text-align:right;color:#0F172A">${Math.round((r.confidence || 0) * 100)}%</td></tr>
                <tr><td>Status</td><td style="text-align:right;color:#0F172A">${r.status}</td></tr>
                <tr><td>Date</td><td style="text-align:right;color:#0F172A">${r.detected_at ? new Date(r.detected_at).toLocaleDateString() : '—'}</td></tr>
                <tr><td>Lat</td><td style="text-align:right;color:#0F172A">${Number(r.latitude).toFixed(5)}</td></tr>
                <tr><td>Lng</td><td style="text-align:right;color:#0F172A">${Number(r.longitude).toFixed(5)}</td></tr>
              </table>
              <button onclick="window.__navigateToReport('${r.id}')"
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
  }, [severity, status, fromDate, toDate, navigate])

  function resetMap() {
    const map = leafletRef.current
    if (!map) return
    const pts = boundsRef.current
    if (pts.length > 1) map.fitBounds(pts, { padding: [40, 40] })
    else if (pts.length === 1) map.setView(pts[0], 14)
    else map.setView([20.5937, 78.9629], 5)
  }

  return (
    <div>
      {/* Filter bar */}
      <div className="filter-bar" style={{ marginBottom: 16 }}>
        <select value={severity} onChange={e => setSeverity(e.target.value)}>
          <option value="">All Severities</option>
          <option value="low">Low</option>
          <option value="medium">Medium</option>
          <option value="high">High</option>
        </select>
        <select value={status} onChange={e => setStatus(e.target.value)}>
          <option value="">All Statuses</option>
          <option value="pending">Pending</option>
          <option value="verified">Verified</option>
          <option value="assigned">Assigned</option>
          <option value="in_progress">In Progress</option>
          <option value="resolved">Resolved</option>
        </select>
        <label className="sr-only" htmlFor="map-from">From date</label>
        <input id="map-from" type="date" value={fromDate} onChange={e => setFromDate(e.target.value)} />
        <label className="sr-only" htmlFor="map-to">To date</label>
        <input id="map-to" type="date" value={toDate} onChange={e => setToDate(e.target.value)} />
        <button className="btn btn-ghost" type="button" onClick={resetMap}>Fit map</button>
        {(severity || status || fromDate || toDate) && (
          <button className="btn btn-ghost" type="button" onClick={() => { setSeverity(''); setStatus(''); setFromDate(''); setToDate('') }}>
            Clear
          </button>
        )}
        <span style={{ marginLeft: 'auto', fontSize: 13, color: 'var(--muted)' }}>
          {loading ? 'Loading…' : error ? error : `${count} reports`}
        </span>
      </div>

      {/* Legend */}
      <div style={{ display: 'flex', gap: 16, marginBottom: 12, fontSize: 12 }}>
        {Object.entries(SEV_COLOR).map(([l, c]) => (
          <div key={l} style={{ display:'flex', alignItems:'center', gap:6 }}>
            <div style={{ width:12, height:12, borderRadius:'50%', background:c }}/>
            {l.charAt(0).toUpperCase() + l.slice(1)}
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
