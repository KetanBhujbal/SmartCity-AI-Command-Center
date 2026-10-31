"""Additive columns for multi-photo measurement. Safe to run more than once."""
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
        ("length_px", "FLOAT", "NULL"),
        ("width_px", "FLOAT", "NULL"),
        ("area_px", "FLOAT", "NULL"),
        ("length_cm", "FLOAT", "NULL"),
        ("width_cm", "FLOAT", "NULL"),
        ("area_cm2", "FLOAT", "NULL"),
        ("measurement_unit", "VARCHAR(16)", "NULL"),
        ("measurement_method", "VARCHAR(32)", "NULL"),
        ("measurement_confidence", "FLOAT", "NULL"),
        ("depth_cm", "FLOAT", "NULL"),
        ("depth_status", "VARCHAR(32)", "NULL"),
        ("depth_note", "TEXT", "NULL"),
        ("road_type", "VARCHAR(32)", "NULL"),
        ("traffic_importance", "VARCHAR(32)", "NULL"),
        ("severity_factors", json_type, "NULL"),
        ("measurement_warnings", json_type, "NULL"),
        ("photo_requests", json_type, "NULL"),
    ]
    with engine.begin() as conn:
        for name, col_type, default in columns:
            if _column_exists(conn, "pothole_reports", name):
                log.info("  SKIP  pothole_reports.%s", name)
                continue
            conn.execute(text(
                f"ALTER TABLE pothole_reports ADD COLUMN {name} {col_type} DEFAULT {default}"
            ))
            log.info("  ADD   pothole_reports.%s", name)
    log.info("Multi-photo measurement migration complete")


if __name__ == "__main__":
    run_migration()
