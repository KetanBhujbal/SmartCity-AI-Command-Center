"""
Presence schema migration — adds presence_status and last_seen to users and workers,
and creates the presence_sessions table.

Run:
    python migrate_presence.py

This script is idempotent — safe to run multiple times.
Follows the same pattern as migrate_worker.py and migrate_duplicate.py.
"""
import os
import sys
import logging
from pathlib import Path

# Allow importing app config
sys.path.insert(0, str(Path(__file__).parent))

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
log = logging.getLogger(__name__)


def run_presence_migration(database_url: str) -> None:
    """
    Idempotent migration for presence system.
    Adds columns if they don't exist; creates table if not exists.
    """
    if not (database_url or "").strip().lower().startswith("postgres"):
        return

    import psycopg2
    from urllib.parse import urlparse

    parsed = urlparse(database_url)
    conn = psycopg2.connect(
        host=parsed.hostname,
        port=parsed.port or 5432,
        dbname=parsed.path.lstrip("/"),
        user=parsed.username,
        password=parsed.password,
    )
    conn.autocommit = True
    cur = conn.cursor()

    try:
        # ── 1. Create presencestatus enum if not exists ────────────────────────
        log.info("Ensuring presencestatus enum exists…")
        cur.execute("""
            DO $$
            BEGIN
                IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'presencestatus') THEN
                    CREATE TYPE presencestatus AS ENUM ('online', 'offline');
                    RAISE NOTICE 'Created presencestatus enum';
                ELSE
                    RAISE NOTICE 'presencestatus enum already exists';
                END IF;
            END
            $$;
        """)

        # ── 2. Add presence_status to users ───────────────────────────────────
        log.info("Adding presence_status to users…")
        cur.execute("""
            DO $$
            BEGIN
                IF NOT EXISTS (
                    SELECT 1 FROM information_schema.columns
                    WHERE table_name='users' AND column_name='presence_status'
                ) THEN
                    ALTER TABLE users
                    ADD COLUMN presence_status presencestatus NOT NULL DEFAULT 'offline';
                    RAISE NOTICE 'Added presence_status to users';
                ELSE
                    RAISE NOTICE 'presence_status already exists on users';
                END IF;
            END
            $$;
        """)

        # ── 3. Add last_seen to users ──────────────────────────────────────────
        log.info("Adding last_seen to users…")
        cur.execute("""
            DO $$
            BEGIN
                IF NOT EXISTS (
                    SELECT 1 FROM information_schema.columns
                    WHERE table_name='users' AND column_name='last_seen'
                ) THEN
                    ALTER TABLE users ADD COLUMN last_seen TIMESTAMPTZ NULL;
                    RAISE NOTICE 'Added last_seen to users';
                ELSE
                    RAISE NOTICE 'last_seen already exists on users';
                END IF;
            END
            $$;
        """)

        # ── 4. Add presence_status to workers ──────────────────────────────────
        log.info("Adding presence_status to workers…")
        cur.execute("""
            DO $$
            BEGIN
                IF NOT EXISTS (
                    SELECT 1 FROM information_schema.columns
                    WHERE table_name='workers' AND column_name='presence_status'
                ) THEN
                    ALTER TABLE workers
                    ADD COLUMN presence_status presencestatus NOT NULL DEFAULT 'offline';
                    RAISE NOTICE 'Added presence_status to workers';
                ELSE
                    RAISE NOTICE 'presence_status already exists on workers';
                END IF;
            END
            $$;
        """)

        # ── 5. Add last_seen to workers ────────────────────────────────────────
        log.info("Adding last_seen to workers…")
        cur.execute("""
            DO $$
            BEGIN
                IF NOT EXISTS (
                    SELECT 1 FROM information_schema.columns
                    WHERE table_name='workers' AND column_name='last_seen'
                ) THEN
                    ALTER TABLE workers ADD COLUMN last_seen TIMESTAMPTZ NULL;
                    RAISE NOTICE 'Added last_seen to workers';
                ELSE
                    RAISE NOTICE 'last_seen already exists on workers';
                END IF;
            END
            $$;
        """)

        # ── 6. Create sessionrole enum if not exists ───────────────────────────
        log.info("Ensuring sessionrole enum exists…")
        cur.execute("""
            DO $$
            BEGIN
                IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'sessionrole') THEN
                    CREATE TYPE sessionrole AS ENUM ('user', 'worker');
                    RAISE NOTICE 'Created sessionrole enum';
                ELSE
                    RAISE NOTICE 'sessionrole enum already exists';
                END IF;
            END
            $$;
        """)

        # ── 7. Create presence_sessions table ──────────────────────────────────
        log.info("Creating presence_sessions table…")
        cur.execute("""
            CREATE TABLE IF NOT EXISTS presence_sessions (
                session_id  VARCHAR(36) PRIMARY KEY,
                entity_id   VARCHAR(36) NOT NULL,
                role        sessionrole NOT NULL,
                created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                last_seen   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                expires_at  TIMESTAMPTZ NULL,
                revoked_at  TIMESTAMPTZ NULL
            );
        """)
        cur.execute("""
            CREATE INDEX IF NOT EXISTS ix_presence_sessions_entity_role
            ON presence_sessions (entity_id, role);
        """)
        log.info("presence_sessions table ready.")

        log.info("✅ Presence migration completed successfully.")

    except Exception as exc:
        log.error("Migration failed: %s", exc)
        raise
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    # Load DATABASE_URL from .env or environment
    try:
        from dotenv import load_dotenv
        load_dotenv(Path(__file__).parent / ".env")
    except ImportError:
        pass

    db_url = os.environ.get(
        "DATABASE_URL",
        "postgresql://pothole_user:pothole_dev_pass@localhost:5432/pothole_db"
    )
    log.info("Running presence migration on: %s", db_url.split("@")[-1])
    run_presence_migration(db_url)
