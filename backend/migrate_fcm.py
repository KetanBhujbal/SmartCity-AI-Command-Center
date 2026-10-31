"""Additive FCM delivery columns and the worker-admin notification type."""
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from sqlalchemy import text, inspect as sa_inspect
from app.database import engine

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
log = logging.getLogger(__name__)


def _column_exists(conn, table: str, column: str) -> bool:
    inspector = sa_inspect(conn)
    if table not in inspector.get_table_names():
        return False
    return column in [c["name"] for c in inspector.get_columns(table)]


def run_migration() -> None:
    dialect = engine.dialect.name
    json_type = "JSON" if dialect == "sqlite" else "JSONB"
    columns = [
        ("event_key", "VARCHAR(255)", "NULL"),
        ("push_status", "VARCHAR(32)", "NULL"),
        ("push_accepted", "INTEGER", "0"),
        ("push_failed", "INTEGER", "0"),
        ("fcm_message_names", json_type, "NULL"),
        ("push_detail", "TEXT", "NULL"),
    ]
    with engine.begin() as conn:
        for name, col_type, default in columns:
            if _column_exists(conn, "notifications", name):
                log.info("  SKIP  notifications.%s", name)
                continue
            conn.execute(text(
                f"ALTER TABLE notifications ADD COLUMN {name} {col_type} DEFAULT {default}"
            ))
            log.info("  ADD   notifications.%s", name)
        if dialect == "postgresql":
            conn.execute(text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_notifications_event_key "
                "ON notifications (event_key) WHERE event_key IS NOT NULL"
            ))
    if dialect == "postgresql":
        # Enum values must be added outside the column transaction.
        try:
            with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
                conn.execute(text(
                    "ALTER TYPE notificationtype ADD VALUE IF NOT EXISTS 'WORKER_ADMIN_UPDATE'"
                ))
        except Exception as exc:
            log.info("  ENUM  WORKER_ADMIN_UPDATE skipped: %s", exc)
    log.info("FCM notification migration complete")


if __name__ == "__main__":
    run_migration()
