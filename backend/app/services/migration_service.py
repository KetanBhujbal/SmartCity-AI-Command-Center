"""
Migration service — runs idempotent schema migrations automatically on startup.

The duplicate-detection columns are added here so you never need to run
`migrate_duplicate.py` manually again. Every statement uses IF NOT EXISTS /
ADD COLUMN IF NOT EXISTS, so it is safe to run on every backend start.
"""
import logging
from sqlalchemy import create_engine, text

log = logging.getLogger(__name__)

# PostgreSQL enum type + duplicate columns (idempotent)
DUPLICATE_MIGRATION_STEPS = [
    # Step 1: Create PostgreSQL enum type for duplicate_status
    """
    DO $$
    BEGIN
        IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'duplicatestatus') THEN
            CREATE TYPE duplicatestatus AS ENUM ('NONE', 'POSSIBLE', 'CONFIRMED', 'REJECTED');
        END IF;
    END$$
    """,
    # Step 2: Add each column individually (safe to re-run)
    "ALTER TABLE pothole_reports ADD COLUMN IF NOT EXISTS image_hash VARCHAR(64)",
    "ALTER TABLE pothole_reports ADD COLUMN IF NOT EXISTS duplicate_status duplicatestatus NOT NULL DEFAULT 'NONE'",
    "ALTER TABLE pothole_reports ADD COLUMN IF NOT EXISTS duplicate_of VARCHAR(36)",
    "ALTER TABLE pothole_reports ADD COLUMN IF NOT EXISTS duplicate_similarity FLOAT",
    "ALTER TABLE pothole_reports ADD COLUMN IF NOT EXISTS duplicate_distance_meters FLOAT",
    "ALTER TABLE pothole_reports ADD COLUMN IF NOT EXISTS duplicate_check_performed BOOLEAN NOT NULL DEFAULT FALSE",
    "ALTER TABLE pothole_reports ADD COLUMN IF NOT EXISTS user_confirmed_submission BOOLEAN NOT NULL DEFAULT FALSE",
]


def run_duplicate_migration(database_url: str) -> None:
    """
    Apply the duplicate-detection schema migration.

    Idempotent — safe to call on every backend startup. Uses IF NOT EXISTS
    so already-migrated databases are left untouched.
    """
    engine = create_engine(database_url)
    applied = 0
    for stmt in DUPLICATE_MIGRATION_STEPS:
        label = stmt.strip()[:70].replace("\n", " ")
        try:
            with engine.connect() as conn:
                conn.execute(text(stmt))
                conn.commit()
            applied += 1
            log.info("Migration OK: %s", label)
        except Exception as e:
            msg = str(e).split("\n")[0][:90]
            log.warning("Migration SKIP (%s): %s", msg, label[:40])
    log.info("Duplicate migration complete (%d steps applied).", applied)