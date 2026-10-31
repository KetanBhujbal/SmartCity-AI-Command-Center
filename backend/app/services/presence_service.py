"""
Presence service — core business logic for real-time presence tracking.

Responsibilities:
  - Create / renew sessions on login
  - Record heartbeats (update last_seen using server time only)
  - Mark entities offline on logout or timeout
  - Expire stale sessions (background task)
  - Broadcast presence change events via WebSocket

Design:
  - Server ALWAYS uses server time — never trusts client timestamps.
  - ONLINE = authenticated heartbeat received within PRESENCE_TIMEOUT_SECONDS.
  - OFFLINE = heartbeat timed out OR explicit logout.
  - One active session per entity (old sessions revoked on new login).
"""
import uuid
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional, List

from sqlalchemy.orm import Session
from sqlalchemy import and_

from app.config import get_settings
from app.models.user import User, PresenceStatus
from app.models.worker import Worker, AvailabilityStatus
from app.models.presence_session import PresenceSession, SessionRole

log = logging.getLogger(__name__)
settings = get_settings()


# ── WebSocket connection manager ──────────────────────────────────────────────

class PresenceConnectionManager:
    """
    Manages active WebSocket connections from:
      - Admin dashboard clients (broadcast for presence)
      - User/Worker clients (targeted for notifications)
    Thread-safe for asyncio — all methods must be awaited.
    """

    def __init__(self):
        # Admin dashboard connections — receive broadcast presence events
        self.active_connections: list = []
        # User/worker notification connections — receive targeted notifications
        # { entity_id_str: [websocket, ...] }
        self._user_connections: dict[str, list] = {}
        self._worker_connections: dict[str, list] = {}

    async def connect(self, websocket) -> None:
        await websocket.accept()
        self.active_connections.append(websocket)
        log.info("WebSocket admin connected. Total: %d", len(self.active_connections))

    def disconnect(self, websocket) -> None:
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)
        log.info("WebSocket admin disconnected. Total: %d", len(self.active_connections))

    async def connect_user(self, entity_id: str, websocket) -> None:
        """Register a user/admin WebSocket for targeted notification delivery."""
        await websocket.accept()
        self._user_connections.setdefault(entity_id, []).append(websocket)
        log.info("User WS connected: %s (total for user: %d)",
                 entity_id, len(self._user_connections[entity_id]))

    def disconnect_user(self, entity_id: str, websocket) -> None:
        conns = self._user_connections.get(entity_id, [])
        if websocket in conns:
            conns.remove(websocket)
        if not conns:
            self._user_connections.pop(entity_id, None)

    async def connect_worker(self, entity_id: str, websocket) -> None:
        """Register a worker WebSocket for targeted notification delivery."""
        await websocket.accept()
        self._worker_connections.setdefault(entity_id, []).append(websocket)
        log.info("Worker WS connected: %s", entity_id)

    def disconnect_worker(self, entity_id: str, websocket) -> None:
        conns = self._worker_connections.get(entity_id, [])
        if websocket in conns:
            conns.remove(websocket)
        if not conns:
            self._worker_connections.pop(entity_id, None)

    async def send_to_user(self, entity_id: str, payload: dict) -> None:
        """Send a JSON payload to all WebSocket connections for a user/admin."""
        import json
        conns = self._user_connections.get(entity_id, [])
        dead = []
        for ws in conns:
            try:
                await ws.send_text(json.dumps(payload))
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect_user(entity_id, ws)

    async def send_to_worker(self, entity_id: str, payload: dict) -> None:
        """Send a JSON payload to all WebSocket connections for a worker."""
        import json
        conns = self._worker_connections.get(entity_id, [])
        dead = []
        for ws in conns:
            try:
                await ws.send_text(json.dumps(payload))
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect_worker(entity_id, ws)

    async def broadcast(self, message: dict) -> None:
        """Broadcast a JSON message to all connected admin clients."""
        import json
        dead: list = []
        for ws in self.active_connections:
            try:
                await ws.send_text(json.dumps(message))
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws)


# Singleton manager — imported by routers and main.py
manager = PresenceConnectionManager()



# ── Helper: now() ─────────────────────────────────────────────────────────────

def _now() -> datetime:
    """Return current UTC time. Always use server time — never client time."""
    return datetime.now(timezone.utc)


def _timeout_threshold() -> datetime:
    """Return the earliest last_seen time that is still considered ONLINE."""
    return _now() - timedelta(seconds=settings.presence_timeout_seconds)


# ── Session management ────────────────────────────────────────────────────────

def _revoke_existing_sessions(db: Session, entity_id: str, role: SessionRole) -> None:
    """Revoke all existing active sessions for this entity."""
    now = _now()
    db.query(PresenceSession).filter(
        and_(
            PresenceSession.entity_id == entity_id,
            PresenceSession.role == role,
            PresenceSession.revoked_at.is_(None),
        )
    ).update({"revoked_at": now}, synchronize_session="fetch")


def create_or_renew_session(
    db: Session,
    entity_id: uuid.UUID,
    role: str,
    expires_at: Optional[datetime] = None,
) -> PresenceSession:
    """
    Called on successful login.
    1. Revokes any previous active sessions for this entity.
    2. Creates a new PresenceSession.
    3. Sets presence_status = ONLINE, last_seen = now() on the entity.
    """
    entity_id_str = str(entity_id)
    session_role = SessionRole.user if role in ("user", "admin") else SessionRole.worker
    now = _now()

    # Revoke old sessions
    _revoke_existing_sessions(db, entity_id_str, session_role)

    # Create new session
    session = PresenceSession(
        session_id=uuid.uuid4(),
        entity_id=entity_id_str,
        role=session_role,
        created_at=now,
        last_seen=now,
        expires_at=expires_at,
        revoked_at=None,
    )
    db.add(session)

    # Update entity presence
    _set_entity_online(db, entity_id, role, now)

    db.commit()
    db.refresh(session)
    log.info("Presence session created for %s (%s)", entity_id_str, role)
    return session


# ── Heartbeat ─────────────────────────────────────────────────────────────────

def record_heartbeat(
    db: Session,
    entity_id: uuid.UUID,
    role: str,
) -> datetime:
    """
    Called by POST /presence/heartbeat.
    Updates last_seen using SERVER time only — never trusts client timestamps.
    Marks entity as ONLINE.
    Returns the server-side last_seen timestamp.
    """
    entity_id_str = str(entity_id)
    session_role = SessionRole.user if role in ("user", "admin") else SessionRole.worker
    now = _now()

    # Update the active session's last_seen
    updated = db.query(PresenceSession).filter(
        and_(
            PresenceSession.entity_id == entity_id_str,
            PresenceSession.role == session_role,
            PresenceSession.revoked_at.is_(None),
        )
    ).update({"last_seen": now}, synchronize_session="fetch")

    if updated == 0:
        # Session was missing — recreate it (e.g. after server restart)
        session = PresenceSession(
            session_id=uuid.uuid4(),
            entity_id=entity_id_str,
            role=session_role,
            created_at=now,
            last_seen=now,
            revoked_at=None,
        )
        db.add(session)

    # Ensure entity is marked online
    _set_entity_online(db, entity_id, role, now)
    db.commit()
    return now


# ── Offline ───────────────────────────────────────────────────────────────────

def mark_offline(
    db: Session,
    entity_id: uuid.UUID,
    role: str,
) -> None:
    """
    Called on explicit logout.
    Revokes the active session and sets presence_status = OFFLINE.
    """
    entity_id_str = str(entity_id)
    session_role = SessionRole.user if role in ("user", "admin") else SessionRole.worker

    _revoke_existing_sessions(db, entity_id_str, session_role)
    _set_entity_offline(db, entity_id, role)
    db.commit()
    log.info("Entity %s (%s) marked OFFLINE (explicit logout)", entity_id_str, role)


# ── Stale session expiry (background task) ────────────────────────────────────

async def expire_stale_sessions(db: Session) -> List[dict]:
    """
    Background task — runs every ~30 seconds.
    Marks ONLINE entities OFFLINE if their last_seen is older than the timeout.
    Returns list of expired entities for WebSocket broadcast.
    """
    threshold = _timeout_threshold()
    expired: List[dict] = []

    # Find stale sessions (active and last_seen expired)
    stale_sessions = db.query(PresenceSession).filter(
        and_(
            PresenceSession.revoked_at.is_(None),
            PresenceSession.last_seen < threshold,
        )
    ).all()

    now = _now()
    for sess in stale_sessions:
        # Revoke session
        sess.revoked_at = now

        # Mark entity offline
        try:
            if sess.role == SessionRole.user:
                entity_uuid = uuid.UUID(sess.entity_id)
                user = db.query(User).filter(User.id == entity_uuid).first()
                if user and user.presence_status == PresenceStatus.online:
                    user.presence_status = PresenceStatus.offline
                    expired.append({
                        "type": "presence_update",
                        "user_id": sess.entity_id,
                        "role": "user",
                        "status": "offline",
                        "availability_status": None,
                        "last_seen": user.last_seen.isoformat() if user.last_seen else None,
                    })
            elif sess.role == SessionRole.worker:
                entity_uuid = uuid.UUID(sess.entity_id)
                worker = db.query(Worker).filter(Worker.id == entity_uuid).first()
                if worker and worker.presence_status == PresenceStatus.online:
                    worker.presence_status = PresenceStatus.offline
                    expired.append({
                        "type": "presence_update",
                        "user_id": sess.entity_id,
                        "role": "worker",
                        "status": "offline",
                        "availability_status": worker.availability_status.value,
                        "last_seen": worker.last_seen.isoformat() if worker.last_seen else None,
                    })
        except Exception as e:
            log.warning("Error expiring entity %s: %s", sess.entity_id, e)

    if stale_sessions:
        db.commit()
        log.info("Expired %d stale presence sessions", len(stale_sessions))

    return expired


# ── Presence summary ──────────────────────────────────────────────────────────

def get_presence_summary(db: Session) -> dict:
    """Return counts for admin dashboard: users online, workers online/available/busy."""
    users_online = db.query(User).filter(
        User.presence_status == PresenceStatus.online
    ).count()

    workers_online = db.query(Worker).filter(
        Worker.presence_status == PresenceStatus.online,
        Worker.is_active == True,
    ).count()

    workers_available = db.query(Worker).filter(
        Worker.presence_status == PresenceStatus.online,
        Worker.availability_status == AvailabilityStatus.available,
        Worker.is_active == True,
    ).count()

    workers_busy = db.query(Worker).filter(
        Worker.presence_status == PresenceStatus.online,
        Worker.availability_status == AvailabilityStatus.busy,
        Worker.is_active == True,
    ).count()

    return {
        "users_online": users_online,
        "workers_online": workers_online,
        "workers_available": workers_available,
        "workers_busy": workers_busy,
    }


# ── Private helpers ───────────────────────────────────────────────────────────

def _set_entity_online(db: Session, entity_id: uuid.UUID, role: str, now: datetime) -> None:
    if role in ("user", "admin"):
        db.query(User).filter(User.id == entity_id).update(
            {"presence_status": PresenceStatus.online, "last_seen": now},
            synchronize_session="fetch",
        )
    else:
        db.query(Worker).filter(Worker.id == entity_id).update(
            {"presence_status": PresenceStatus.online, "last_seen": now},
            synchronize_session="fetch",
        )


def _set_entity_offline(db: Session, entity_id: uuid.UUID, role: str) -> None:
    if role in ("user", "admin"):
        db.query(User).filter(User.id == entity_id).update(
            {"presence_status": PresenceStatus.offline},
            synchronize_session="fetch",
        )
    else:
        db.query(Worker).filter(Worker.id == entity_id).update(
            {"presence_status": PresenceStatus.offline},
            synchronize_session="fetch",
        )
