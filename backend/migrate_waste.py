"""
migrate_waste.py — Additive, idempotent migration for waste complaint support.

Adds waste metadata columns to pothole_reports while preserving all existing
pothole rows with complaint_type='POTHOLE'. Works with PostgreSQL and SQLite.

Usage:
    cd backend
    python migrate_waste.py
"""
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from sqlalchemy import inspect as sa_inspect, text
from app.database import engine

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
log = logging.getLogger(__name__)


def _column_exists(conn, table: str, column: str) -> bool:
    inspector = sa_inspect(conn)
    if table not in inspector.get_table_names():
        return False
    return column in [c["name"] for c in inspector.get_columns(table)]


def _add_column_safe(conn, table: str, column: str, col_type: str, default: str = "") -> bool:
    if _column_exists(conn, table, column):
        log.info("  SKIP  %s.%s (already exists)", table, column)
        return False
    default_clause = f" DEFAULT {default}" if default else ""
    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {col_type}{default_clause}"))
    log.info("  ADD   %s.%s", table, column)
    return True


def run_migration(target_engine=None) -> None:
    db_engine = target_engine or engine
    table = "pothole_reports"
    dialect = db_engine.dialect.name
    json_type = "JSON" if dialect == "sqlite" else "JSONB"

    with db_engine.begin() as conn:
        inspector = sa_inspect(conn)
        if table not in inspector.get_table_names():
            log.info("Table %s does not exist yet — skipping migrate_waste", table)
            return

        _add_column_safe(conn, table, "complaint_type", "VARCHAR(16) NOT NULL", "'POTHOLE'")
        _add_column_safe(conn, table, "waste_category", "VARCHAR(32)", "NULL")
        _add_column_safe(conn, table, "waste_confidence", "FLOAT", "NULL")
        _add_column_safe(conn, table, "waste_probabilities", json_type, "NULL")
        _add_column_safe(conn, table, "waste_manual_override", "BOOLEAN NOT NULL", "FALSE")

        # Backfill any NULL values defensively on legacy rows
        conn.execute(text(
            "UPDATE pothole_reports SET complaint_type = 'POTHOLE' WHERE complaint_type IS NULL"
        ))
        conn.execute(text(
            "UPDATE pothole_reports SET waste_manual_override = FALSE WHERE waste_manual_override IS NULL"
        ))

        conn.execute(text(
            "CREATE INDEX IF NOT EXISTS ix_reports_complaint_type ON pothole_reports (complaint_type)"
        ))
        conn.execute(text(
            "CREATE INDEX IF NOT EXISTS ix_reports_waste_category ON pothole_reports (waste_category)"
        ))

    log.info("Waste complaint migration complete")


if __name__ == "__main__":
    run_migration()
