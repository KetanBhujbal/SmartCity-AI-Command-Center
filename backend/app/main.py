"""
FastAPI application entry point — Phase 3 (Presence).

Startup sequence:
1. Create all DB tables (SQLAlchemy metadata.create_all)
2. Run presence migration (idempotent)
3. Run duplicate-detection migration (idempotent)
4. Seed the admin account if it doesn't exist
5. Mount /uploads static directory for serving images
6. Register routers under /api prefix
7. Start background task for stale presence session expiry

API prefix: /api
Docs: /docs (Swagger UI)
WebSocket: /ws/presence?token=<ADMIN_JWT>

Background task:
  Every 30 seconds, expired sessions (last_seen > PRESENCE_TIMEOUT_SECONDS ago)
  are marked OFFLINE and a WebSocket event is broadcast to admin clients.
"""
import asyncio
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import get_settings
from app.database import Base, engine, SessionLocal
from app.models import user, pothole_report, detection_result, status_history, worker, worker_assignment, presence_session, notification, device_token, report_image  # noqa: F401
from app.routers import auth, reports, analytics, users, workers, assignments, presence, notifications, waste, chatbot
from app.services.migration_service import run_duplicate_migration
from app.services.presence_service import manager as ws_manager, expire_stale_sessions
from app.utils.security import hash_password, decode_token

settings = get_settings()
logging.basicConfig(
    level=logging.DEBUG if settings.debug else logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s: %(message)s",
)
log = logging.getLogger(__name__)


# ── Admin seed ────────────────────────────────────────────────────────────────

def _seed_admin() -> None:
    """Create default admin account on first startup."""
    from app.models.user import User, UserRole

    db = SessionLocal()
    try:
        existing = db.query(User).filter(User.email == settings.admin_email).first()
        if not existing:
            admin = User(
                email=settings.admin_email,
                password_hash=hash_password(settings.admin_password),
                full_name=settings.admin_name,
                role=UserRole.admin,
                is_active=True,
            )
            db.add(admin)
            db.commit()
            log.info("Admin account created: %s", settings.admin_email)
        else:
            log.info("Admin account exists: %s", settings.admin_email)
    except Exception as exc:
        log.error("Failed to seed admin account: %s", exc)
    finally:
        db.close()


# ── Background: Stale Presence Expiry ─────────────────────────────────────────

async def _presence_expiry_task() -> None:
    """
    Background task — runs every 30 seconds.
    Marks entities OFFLINE if last_seen is older than PRESENCE_TIMEOUT_SECONDS.
    Broadcasts WebSocket events for any status changes.

    This handles:
      - Force-closed apps (heartbeat stops → timeout)
      - Network disconnects (heartbeat fails → timeout)
      - Device shutdowns (heartbeat stops → timeout)
    """
    log.info(
        "Presence expiry task started (timeout=%ds, check_interval=30s)",
        settings.presence_timeout_seconds,
    )
    while True:
        await asyncio.sleep(30)  # Check every 30 seconds
        db = SessionLocal()
        try:
            expired_events = await expire_stale_sessions(db)
            for event in expired_events:
                await ws_manager.broadcast(event)
                log.info(
                    "Presence timeout: %s (%s) → OFFLINE",
                    event.get("user_id"), event.get("role")
                )
                if event.get("role") == "worker" and event.get("user_id"):
                    from app.models.worker import Worker
                    from app.services import notification_service as ns
                    worker = db.query(Worker).filter(Worker.id == event["user_id"]).first()
                    if worker:
                        ns.notify_admins_worker_offline(db, worker.id, worker.full_name)
        except Exception as exc:
            log.warning("Presence expiry task error: %s", exc)
        finally:
            db.close()


# ── Lifespan ──────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    log.info("Starting Pothole Detection API v%s", settings.app_version)
    from app.services import notification_service
    notification_service.bind_event_loop(asyncio.get_running_loop())

    # Create all tables
    try:
        Base.metadata.create_all(bind=engine)
        log.info("Database tables created/verified OK")
    except SQLAlchemyError as exc:
        log.error("DB table creation failed: %s", exc)
        raise

    # Auto-apply presence migration (idempotent — safe every start)
    try:
        from migrate_presence import run_presence_migration
        run_presence_migration(settings.database_url)
    except Exception as exc:
        log.warning("Presence migration failed (non-fatal): %s", exc)

    # Auto-apply duplicate-detection schema migration (idempotent — safe every start)
    try:
        run_duplicate_migration(settings.database_url)
    except Exception as exc:
        log.warning("Duplicate migration failed (non-fatal): %s", exc)

    # Auto-apply two-view assessment schema migration (idempotent — safe every start)
    try:
        import sys as _sys
        from pathlib import Path as _Path
        _backend_dir = _Path(__file__).resolve().parents[1]
        if str(_backend_dir) not in _sys.path:
            _sys.path.insert(0, str(_backend_dir))
        from migrate_two_view import run_migration as _run_two_view_migration
        _run_two_view_migration()
        log.info("Two-view migration completed OK")
    except Exception as exc:
        log.warning("Two-view migration failed (non-fatal): %s", exc)

    try:
        from migrate_multi_photo import run_migration as _run_multi_photo_migration
        _run_multi_photo_migration()
        log.info("Multi-photo measurement migration completed OK")
    except Exception as exc:
        log.warning("Multi-photo migration failed (non-fatal): %s", exc)

    try:
        from migrate_fcm import run_migration as _run_fcm_migration
        _run_fcm_migration()
        log.info("FCM notification migration completed OK")
    except Exception as exc:
        log.warning("FCM notification migration failed (non-fatal): %s", exc)

    try:
        from migrate_waste import run_migration as _run_waste_migration
        _run_waste_migration()
        log.info("Waste complaint migration completed OK")
    except Exception as exc:
        log.warning("Waste complaint migration failed (non-fatal): %s", exc)

    try:
        from migrate_worker_specialization_gps import run_migration as _run_worker_spec_migration
        _run_worker_spec_migration()
        log.info("Worker specialization & GPS migration completed OK")
    except Exception as exc:
        log.warning("Worker specialization & GPS migration failed (non-fatal): %s", exc)

    try:
        from app.services.waste_inference import load_waste_model
        load_waste_model()
    except Exception as exc:
        log.warning("Waste model startup preload failed (non-fatal): %s", exc)

    _seed_admin()

    # Ensure uploads directory exists
    Path(settings.upload_dir).mkdir(parents=True, exist_ok=True)
    log.info("Upload directory ready: %s", settings.upload_dir)

    # Start background presence expiry task
    expiry_task = asyncio.create_task(_presence_expiry_task())
    log.info("Presence expiry background task started")

    yield

    # Cleanup
    expiry_task.cancel()
    try:
        await expiry_task
    except asyncio.CancelledError:
        pass
    log.info("Shutting down Pothole Detection API")


# ── App ───────────────────────────────────────────────────────────────────────

app = FastAPI(
    title="AI-Based Road Pothole Detection API",
    version=settings.app_version,
    description="""
## Pothole Detection REST API

Backend for the AI-Based Road Pothole Detection, Severity Assessment and
Geographical Mapping System (B.Tech Course Project).

### Authentication
- **Admin endpoints** (PUT status, DELETE, user management): Bearer JWT token
- **Report submission** (POST /api/reports): No auth required
- **Read endpoints** (GET /api/reports): No auth required for Phase 2

### Presence System
- **Heartbeat**: `POST /api/v1/presence/heartbeat` every ~25 seconds
- **Timeout**: Entities marked OFFLINE after 60 seconds without heartbeat
- **WebSocket**: `ws://<host>/ws/presence?token=<ADMIN_JWT>` for real-time updates

### Getting a token
```
POST /api/auth/login
Form: username=admin@pothole.local  password=Admin@1234
```

### Severity vs Confidence
> ⚠️ **AI confidence ≠ pothole severity**
> - *Confidence*: how certain the model is it detected a pothole
> - *Severity*: how physically large/bad the pothole is (rule-based on bounding box area)
""",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
    contact={
        "name": "Pothole Detection System",
        "email": "admin@pothole.local",
    },
    license_info={"name": "MIT"},
)

# ── CORS ──────────────────────────────────────────────────────────────────────
_cors = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors or ["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Static uploads ────────────────────────────────────────────────────────────
Path(settings.upload_dir).mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=settings.upload_dir), name="uploads")

# ── Admin dashboard static files ───────────────────────────────────────────────
_static_dir = Path(__file__).parent.parent / "static"
_static_dir.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=str(_static_dir)), name="static")

# ── Global exception handlers ─────────────────────────────────────────────────

@app.exception_handler(SQLAlchemyError)
async def db_exception_handler(request: Request, exc: SQLAlchemyError):
    log.error("Database error on %s %s: %s", request.method, request.url, exc)
    return JSONResponse(
        status_code=500,
        content={
            "error": "database_error",
            "message": "A database error occurred. Please try again.",
            "path": str(request.url),
        },
    )


@app.exception_handler(Exception)
async def generic_exception_handler(request: Request, exc: Exception):
    # Do not swallow FastAPI/Starlette HTTP errors (401/404/422).
    if isinstance(exc, (HTTPException, StarletteHTTPException, RequestValidationError)):
        raise exc
    log.error("Unhandled error on %s %s: %s", request.method, request.url, exc, exc_info=True)
    return JSONResponse(
        status_code=500,
        content={
            "error": "internal_server_error",
            "message": "An unexpected error occurred.",
            "path": str(request.url),
        },
    )


# ── WebSocket: Real-time Presence for Admin Dashboard ─────────────────────────

@app.websocket("/ws/presence")
async def websocket_presence(
    websocket: WebSocket,
    token: str = Query(..., description="Admin JWT token for authentication"),
):
    """
    WebSocket endpoint for real-time presence updates.
    Admin clients connect with their JWT token as a query parameter.
    Events are pushed when any user/worker goes ONLINE or OFFLINE.

    Event format:
    {
        "type": "presence_update",
        "user_id": "<uuid>",
        "role": "user" | "worker",
        "status": "online" | "offline",
        "availability_status": "available" | "busy" | null,
        "last_seen": "<ISO timestamp>" | null
    }

    Connect: ws://<host>/ws/presence?token=<ADMIN_JWT>
    Fallback: Poll GET /admin/presence/users and /admin/presence/workers every 30s
    """
    # Validate the token is a valid admin token
    db = SessionLocal()
    try:
        payload = decode_token(token)
        role_claim = payload.get("role", "")
        if role_claim not in ("admin",):
            # Also check actual user role in DB
            from app.models.user import User, UserRole
            import uuid as _uuid
            uid = _uuid.UUID(str(payload.get("sub", "")))
            admin_user = db.query(User).filter(User.id == uid, User.is_active == True).first()
            if not admin_user or admin_user.role != UserRole.admin:
                await websocket.close(code=4001, reason="Admin authentication required")
                return
    except Exception:
        await websocket.close(code=4001, reason="Invalid token")
        return
    finally:
        db.close()

    await ws_manager.connect(websocket)
    try:
        # Send a welcome/ping message
        await websocket.send_json({
            "type": "connected",
            "message": "Presence WebSocket connected",
            "timeout_seconds": settings.presence_timeout_seconds,
            "heartbeat_interval_seconds": settings.heartbeat_interval_seconds,
        })
        # Keep connection alive — receive pings from client
        while True:
            try:
                data = await asyncio.wait_for(websocket.receive_text(), timeout=60.0)
                # Echo ping back as pong
                if data == "ping":
                    await websocket.send_text("pong")
            except asyncio.TimeoutError:
                # Send keepalive
                await websocket.send_json({"type": "keepalive"})
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
    except Exception as exc:
        log.warning("WebSocket error: %s", exc)
        ws_manager.disconnect(websocket)


# ── Routers ───────────────────────────────────────────────────────────────────

prefix = settings.api_prefix or "/api/v1"
for pfx in dict.fromkeys([prefix, "/api/v1", "/api"]):
    app.include_router(auth.router,          prefix=pfx)
    app.include_router(reports.router,       prefix=pfx)
    app.include_router(analytics.router,     prefix=pfx)
    app.include_router(users.router,         prefix=pfx)
    app.include_router(workers.router,       prefix=pfx)
    app.include_router(assignments.router,   prefix=pfx)
    app.include_router(presence.router,      prefix=pfx)
    app.include_router(notifications.router, prefix=pfx)
    app.include_router(waste.router,         prefix=pfx)
    app.include_router(chatbot.router,       prefix=pfx)


# ── WebSocket: Notifications for Users & Workers ──────────────────────────────

@app.websocket("/ws/notifications")
async def websocket_notifications(
    websocket: WebSocket,
    token: str = Query(..., description="User/Worker JWT token"),
):
    """
    WebSocket endpoint for real-time notification delivery to users and workers.
    Connect with a valid JWT token — identity is derived server-side.

    Events pushed to this connection:
      { "event": "notification", "notification_id": "...", "title": "...", ... }

    Client → Server: send "ping" to get "pong" keepalive.

    Connect: ws://<host>/ws/notifications?token=<JWT>
    """
    db = SessionLocal()
    entity_id_str = None
    role = None
    try:
        payload = decode_token(token)
        if payload is None:
            await websocket.close(code=4001, reason="Invalid token")
            return
        role = payload.get("role", "user")
        sub  = payload.get("sub")
        if not sub:
            await websocket.close(code=4001, reason="Token missing subject")
            return
        entity_id_str = str(sub)
    except Exception:
        await websocket.close(code=4001, reason="Token error")
        return
    finally:
        db.close()

    # Register connection
    if role == "worker":
        await ws_manager.connect_worker(entity_id_str, websocket)
    else:
        await ws_manager.connect_user(entity_id_str, websocket)

    try:
        await websocket.send_json({
            "event": "connected",
            "message": "Notification WebSocket connected",
            "role": role,
        })
        while True:
            try:
                data = await asyncio.wait_for(websocket.receive_text(), timeout=90.0)
                if data == "ping":
                    await websocket.send_text("pong")
            except asyncio.TimeoutError:
                await websocket.send_json({"event": "keepalive"})
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        log.warning("Notification WS error: %s", exc)
    finally:
        if role == "worker":
            ws_manager.disconnect_worker(entity_id_str, websocket)
        else:
            ws_manager.disconnect_user(entity_id_str, websocket)


@app.get("/health", tags=["System"], summary="Health check")
def health():
    """Returns API status, version, and database connectivity."""
    db_ok = False
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        db_ok = True
    except Exception as exc:
        log.warning("Health DB check failed: %s", exc)
    return {
        "status": "ok" if db_ok else "degraded",
        "version": settings.app_version,
        "env": settings.app_env,
        "api_prefix": settings.api_prefix,
        "database": "ok" if db_ok else "error",
        "docs": "/docs",
        "presence": {
            "timeout_seconds": settings.presence_timeout_seconds,
            "heartbeat_interval_seconds": settings.heartbeat_interval_seconds,
        },
    }


@app.get("/admin", tags=["Admin"], summary="Admin map dashboard", include_in_schema=False)
def admin_dashboard():
    """Serve the Leaflet + OpenStreetMap admin dashboard."""
    html_path = Path(__file__).parent.parent / "static" / "admin.html"
    if not html_path.exists():
        return JSONResponse(status_code=404, content={"error": "admin.html not found"})
    return FileResponse(str(html_path), media_type="text/html")


@app.get("/", tags=["System"], summary="API root", include_in_schema=False)
def root():
    return {
        "name": "Pothole Detection API",
        "version": settings.app_version,
        "docs": "/docs",
        "health": "/health",
        "admin": "/admin",
        "reports": f"{settings.api_prefix}/reports",
        "presence_ws": "/ws/presence?token=<ADMIN_JWT>",
        "notifications_ws": "/ws/notifications?token=<USER_OR_WORKER_JWT>",
    }
