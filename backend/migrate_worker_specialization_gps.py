"""
Phase 9 additive idempotent migration: worker_type specialization & live GPS metadata on workers.

Existing workers retain NULL worker_type ("Unclassified") unless explicitly configured
by an administrator, preserving accounts, mixed-history workers, credentials, and history.
"""
import logging
from sqlalchemy import inspect, text

from app.database import engine

log = logging.getLogger("migrate_worker_specialization_gps")


def run_migration(target_engine=None) -> None:
    eng = target_engine or engine
    insp = inspect(eng)
    if not insp.has_table("workers"):
        log.info("workers table does not exist yet — skipping (will be created by metadata)")
        return

    existing_cols = {c["name"] for c in insp.get_columns("workers")}
    dialect = eng.dialect.name

    with eng.begin() as conn:
        if "worker_type" not in existing_cols:
            conn.execute(text("ALTER TABLE workers ADD COLUMN worker_type VARCHAR(16)"))
            log.info("Added workers.worker_type")

        if "location_updated_at" not in existing_cols:
            col_type = "TIMESTAMP WITH TIME ZONE" if dialect == "postgresql" else "DATETIME"
            conn.execute(text(f"ALTER TABLE workers ADD COLUMN location_updated_at {col_type}"))
            log.info("Added workers.location_updated_at")

        if "location_accuracy_m" not in existing_cols:
            col_type = "DOUBLE PRECISION" if dialect == "postgresql" else "FLOAT"
            conn.execute(text(f"ALTER TABLE workers ADD COLUMN location_accuracy_m {col_type}"))
            log.info("Added workers.location_accuracy_m")

        conn.execute(
            text("CREATE INDEX IF NOT EXISTS ix_workers_worker_type ON workers (worker_type)")
        )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run_migration()
