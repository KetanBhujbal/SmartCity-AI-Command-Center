/**
 * usePresenceWebSocket — React hook for real-time presence updates.
 *
 * Opens a WebSocket connection to /ws/presence and maintains a local
 * presence map that is updated whenever the backend pushes events.
 *
 * Features:
 *   - Auto-reconnects with exponential backoff (up to 30s)
 *   - Falls back to polling every 30s if WebSocket is unavailable
 *   - Merges WebSocket updates into the presence map non-destructively
 *   - Exposes helpers: isOnline(userId), getWorkerStatus(workerId)
 *
 * Usage:
 *   const { presenceMap, connected } = usePresenceWebSocket()
 *   // presenceMap: { [userId]: { role, status, availability_status, last_seen } }
 */
import { useState, useEffect, useRef, useCallback } from 'react'
import { createPresenceWebSocket, fetchPresenceUsers, fetchPresenceWorkers } from './api'

const RECONNECT_BASE_MS  = 1_000   // 1s initial backoff
const RECONNECT_MAX_MS   = 30_000  // 30s max backoff
const POLL_INTERVAL_MS   = 30_000  // 30s polling fallback

export default function usePresenceWebSocket(active = true) {
  const [presenceMap, setPresenceMap] = useState({})  // { userId -> event }
  const [connected, setConnected]     = useState(false)
  const [wsAvailable, setWsAvailable] = useState(true)

  const wsRef          = useRef(null)
  const reconnectDelay = useRef(RECONNECT_BASE_MS)
  const reconnectTimer = useRef(null)
  const unmounted      = useRef(false)

  // ── Merge a single event into the map ────────────────────────────────────

  const mergeEvent = useCallback((event) => {
    if (!event || !event.user_id) return
    setPresenceMap(prev => ({
      ...prev,
      [event.user_id]: {
        role:                event.role,
        status:              event.status,
        availability_status: event.availability_status,
        last_seen:           event.last_seen,
        updatedAt:           Date.now(),
      },
    }))
  }, [])

  // ── Connect ───────────────────────────────────────────────────────────────

  const connect = useCallback(() => {
    if (unmounted.current) return

    const ws = createPresenceWebSocket()
    if (!ws) {
      // Not logged in
      setWsAvailable(false)
      return
    }
    wsRef.current = ws

    ws.onopen = () => {
      if (unmounted.current) return
      setConnected(true)
      setWsAvailable(true)
      reconnectDelay.current = RECONNECT_BASE_MS  // reset backoff on success
    }

    ws.onmessage = (event) => {
      if (unmounted.current) return
      try {
        const data = JSON.parse(event.data)
        if (data.type === 'presence_update') {
          mergeEvent(data)
        }
        // Ignore "connected", "keepalive", "pong" messages
      } catch (e) {
        // Ignore parse errors (e.g. plain "pong" string)
      }
    }

    ws.onerror = () => {
      setConnected(false)
      setWsAvailable(false)
    }

    ws.onclose = (e) => {
      if (unmounted.current) return
      setConnected(false)
      // Reconnect with exponential backoff
      const delay = reconnectDelay.current
      reconnectDelay.current = Math.min(delay * 2, RECONNECT_MAX_MS)
      reconnectTimer.current = setTimeout(() => {
        if (!unmounted.current) connect()
      }, delay)
    }

    // Send ping every 30s to keep connection alive
    const pingInterval = setInterval(() => {
      if (ws.readyState === WebSocket.OPEN) {
        ws.send('ping')
      }
    }, 30_000)

    // Store cleanup handle on ws for later
    ws._pingInterval = pingInterval
  }, [mergeEvent])

  // ── Cleanup ───────────────────────────────────────────────────────────────

  const cleanup = useCallback(() => {
    if (reconnectTimer.current) {
      clearTimeout(reconnectTimer.current)
      reconnectTimer.current = null
    }
    if (wsRef.current) {
      if (wsRef.current._pingInterval) {
        clearInterval(wsRef.current._pingInterval)
      }
      wsRef.current.onclose = null  // prevent reconnect on manual close
      wsRef.current.close()
      wsRef.current = null
    }
  }, [])

  // ── Mount / unmount ───────────────────────────────────────────────────────

  useEffect(() => {
    if (!active) return  // Not logged in — skip WebSocket entirely
    unmounted.current = false
    connect()
    return () => {
      unmounted.current = true
      cleanup()
    }
  }, [active, connect, cleanup])

  // ── Polling fallback ──────────────────────────────────────────────────────
  // When WebSocket is unavailable, poll /admin/presence/users + /workers every 30s
  // and rebuild the presence map from REST responses.

  useEffect(() => {
    if (!active) return           // Not logged in — skip polling
    if (wsAvailable) return  // WebSocket is working — no need to poll

    const pollOnce = async () => {
      try {
        const [users, workers] = await Promise.all([
          fetchPresenceUsers(),
          fetchPresenceWorkers(),
        ])
        const newMap = {}
        for (const u of (users || [])) {
          newMap[u.id] = {
            role: u.role,
            status: u.presence_status,
            availability_status: null,
            last_seen: u.last_seen,
            updatedAt: Date.now(),
          }
        }
        for (const w of (workers || [])) {
          newMap[w.id] = {
            role: 'worker',
            status: w.presence_status,
            availability_status: w.availability_status,
            last_seen: w.last_seen,
            updatedAt: Date.now(),
          }
        }
        setPresenceMap(newMap)
      } catch (e) {
        // Silent — network error during polling
      }
    }

    pollOnce()  // Poll immediately on fallback activation
    const intervalId = setInterval(pollOnce, POLL_INTERVAL_MS)
    return () => clearInterval(intervalId)
  }, [wsAvailable])

  // ── Helpers ───────────────────────────────────────────────────────────────

  /**
   * Returns true if the entity (user or worker) with this UUID is online.
   * Falls back to false if not in the presence map.
   */
  const isOnline = useCallback((entityId) => {
    return presenceMap[entityId]?.status === 'online'
  }, [presenceMap])

  /**
   * Returns { status, availability_status, last_seen } for a worker.
   */
  const getWorkerStatus = useCallback((workerId) => {
    return presenceMap[workerId] || { status: 'offline', availability_status: null, last_seen: null }
  }, [presenceMap])

  return { presenceMap, connected, wsAvailable, isOnline, getWorkerStatus }
}
