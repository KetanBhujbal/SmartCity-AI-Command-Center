"""
Migration: Add duplicate detection columns to pothole_reports.
Handles PostgreSQL correctly — creates the enum type first,
then adds each column in its own transaction.
"""
import sys
from sqlalchemy import create_engine, text

# Import settings to get the DB URL
sys.path.insert(0, '.')
from app.config import get_settings

settings = get_settings()
engine = create_engine(settings.database_url)

def run():
    steps = [
        # Step 1: Create PostgreSQL enum type for duplicate_status
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'duplicatestatus') THEN
                CREATE TYPE duplicatestatus AS ENUM ('NONE', 'POSSIBLE', 'CONFIRMED', 'REJECTED');
            END IF;
        END$$
        """,
        # Step 2: Add each column individually
        "ALTER TABLE pothole_reports ADD COLUMN IF NOT EXISTS image_hash VARCHAR(64)",
        "ALTER TABLE pothole_reports ADD COLUMN IF NOT EXISTS duplicate_status duplicatestatus NOT NULL DEFAULT 'NONE'",
        "ALTER TABLE pothole_reports ADD COLUMN IF NOT EXISTS duplicate_of VARCHAR(36)",
        "ALTER TABLE pothole_reports ADD COLUMN IF NOT EXISTS duplicate_similarity FLOAT",
        "ALTER TABLE pothole_reports ADD COLUMN IF NOT EXISTS duplicate_distance_meters FLOAT",
        "ALTER TABLE pothole_reports ADD COLUMN IF NOT EXISTS duplicate_check_performed BOOLEAN NOT NULL DEFAULT FALSE",
        "ALTER TABLE pothole_reports ADD COLUMN IF NOT EXISTS user_confirmed_submission BOOLEAN NOT NULL DEFAULT FALSE",
    ]

    for stmt in steps:
        label = stmt.strip()[:70].replace('\n', ' ')
        with engine.connect() as conn:
            try:
                conn.execute(text(stmt))
                conn.commit()
                print(f"OK: {label}")
            except Exception as e:
                msg = str(e).split('\n')[0][:90]
                print(f"SKIP ({msg}): {label[:40]}")

    print("\nMigration complete.")

if __name__ == "__main__":
    run()
