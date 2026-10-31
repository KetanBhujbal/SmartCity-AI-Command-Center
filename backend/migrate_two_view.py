"""
migrate_two_view.py — Additive migration for two-photo assessment (v2).

Adds new columns to pothole_reports for the dual-view workflow.
Idempotent: safe to run multiple times.
Works with PostgreSQL (production) and SQLite (testing).

Usage:
    cd backend
    python migrate_two_view.py
"""
import logging
import sys
from pathlib import Path

# Make sure we can import app modules
sys.path.insert(0, str(Path(__file__).parent))

from sqlalchemy import text, inspect as sa_inspect
from app.database import engine, SessionLocal

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
log = logging.getLogger(__name__)


def _column_exists(conn, table: str, column: str) -> bool:
    """Check whether a column already exists (dialect-agnostic)."""
    inspector = sa_inspect(conn)
    cols = [c["name"] for c in inspector.get_columns(table)]
    return column in cols


def _add_column_safe(conn, table: str, column: str, col_type: str, default: str = "") -> bool:
    """
    Add a column if it doesn't already exist.
    Returns True when column was added, False when skipped.
    """
    if _column_exists(conn, table, column):
        log.info("  SKIP  %s.%s (already exists)", table, column)
        return False

    default_clause = f" DEFAULT {default}" if default else ""
    ddl = f"ALTER TABLE {table} ADD COLUMN {column} {col_type}{default_clause}"
    conn.execute(text(ddl))
    log.info("  ADD   %s.%s", table, column)
    return True


def run_migration() -> None:
    TABLE = "pothole_reports"

    # Detect dialect so we can use the right type names
    dialect = engine.dialect.name  # 'postgresql' or 'sqlite'
    json_type = "JSON" if dialect == "sqlite" else "JSONB"
    text_type = "TEXT"
    float_type = "FLOAT"
    bool_type = "BOOLEAN"
    varchar32 = "VARCHAR(32)"
    varchar16 = "VARCHAR(16)"
    varchar64 = "VARCHAR(64)"
    varchar512 = "VARCHAR(512)"
    dt_type = "TIMESTAMP WITH TIME ZONE" if dialect == "postgresql" else "DATETIME"

    columns = [
        # (column_name, type, default_for_ALTER_TABLE)
        ("report_type",              "VARCHAR(16)",   "'single'"),
        ("top_view_image_path",      varchar512,      "NULL"),
        ("side_view_image_path",     varchar512,      "NULL"),
        ("top_view_confidence",      float_type,      "NULL"),
        ("side_view_confidence",     float_type,      "NULL"),
        ("top_view_measurements",    json_type,       "NULL"),
        ("side_view_depth_cue",      varchar32,       "NULL"),
        ("combined_severity",        varchar16,       "NULL"),
        ("priority_score",           float_type,      "NULL"),
        ("priority_category",        varchar32,       "NULL"),
        ("assessment_quality",       varchar32,       "NULL"),
        ("assessment_explanation",   text_type,       "NULL"),
        ("manual_review_required",   bool_type,       "FALSE"),
        ("admin_verified_severity",  varchar16,       "NULL"),
        ("admin_override_priority",  float_type,      "NULL"),
        ("admin_override_reason",    text_type,       "NULL"),
        ("admin_override_at",        dt_type,         "NULL"),
        ("model_version_two_view",   varchar64,       "NULL"),
        ("assessment_created_at",    dt_type,         "NULL"),
    ]

    added = 0
    skipped = 0

    with engine.begin() as conn:
        log.info("Running two-view migration on: %s (%s)", TABLE, dialect)

        for col_name, col_type, default in columns:
            was_added = _add_column_safe(conn, TABLE, col_name, col_type, default)
            if was_added:
                added += 1
            else:
                skipped += 1

        # Add partial indexes only for PostgreSQL (SQLite doesn't support them)
        if dialect == "postgresql":
            _create_index_safe(conn, "ix_reports_report_type",    TABLE, ["report_type"])
            _create_index_safe(conn, "ix_reports_manual_review",   TABLE, ["manual_review_required"])
            _create_index_safe(conn, "ix_reports_priority_score",  TABLE, ["priority_score"])

    log.info("Migration complete — %d columns added, %d skipped.", added, skipped)


def _create_index_safe(conn, index_name: str, table: str, columns: list) -> None:
    """Create index if it doesn't exist (PostgreSQL only)."""
    try:
        cols = ", ".join(columns)
        conn.execute(text(
            f"CREATE INDEX IF NOT EXISTS {index_name} ON {table} ({cols})"
        ))
        log.info("  INDEX %s", index_name)
    except Exception as exc:
        log.warning("  Index %s skipped: %s", index_name, exc)


if __name__ == "__main__":
    run_migration()
