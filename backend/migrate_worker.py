"""
Migration script: adds completed_by_worker to reportstatus enum and creates worker tables.
Run once to fix the HTTP 500 on /analytics/summary.
"""
import sys
from sqlalchemy import text
from app.database import engine, Base

# Import ALL models so Base.metadata knows about them
import app.models.pothole_report   # noqa
import app.models.detection_result # noqa
import app.models.status_history   # noqa
import app.models.user             # noqa
import app.models.worker           # noqa
import app.models.worker_assignment # noqa

def run():
    with engine.connect() as conn:
        # ── 1. Check current reportstatus enum values ─────────────────────────
        result = conn.execute(text(
            "SELECT unnest(enum_range(NULL::reportstatus))::text"
        ))
        current_values = [r[0] for r in result]
        print("Current reportstatus values:", current_values)

        # ── 2. Add completed_by_worker if missing ─────────────────────────────
        if "completed_by_worker" not in current_values:
            print("Adding 'completed_by_worker' to reportstatus enum...")
            conn.execute(text(
                "ALTER TYPE reportstatus ADD VALUE IF NOT EXISTS 'completed_by_worker'"
            ))
            conn.commit()
            print("  [OK] Done")
        else:
            print("  [OK] 'completed_by_worker' already present")

        # ── 3. Check for other missing enum values ────────────────────────────
        for v in ["pending", "verified", "assigned", "in_progress", "resolved"]:
            if v not in current_values:
                print(f"Adding missing value '{v}' to reportstatus enum...")
                conn.execute(text(f"ALTER TYPE reportstatus ADD VALUE IF NOT EXISTS '{v}'"))
                conn.commit()

        print("\nFinal reportstatus values:")
        result = conn.execute(text(
            "SELECT unnest(enum_range(NULL::reportstatus))::text"
        ))
        print(" ", [r[0] for r in result])

    # ── 4. Create any missing tables (workers, worker_assignments, etc.) ──────
    print("\nRunning Base.metadata.create_all() for any missing tables...")
    Base.metadata.create_all(bind=engine, checkfirst=True)
    print("  [OK] All tables ensured")

    print("\n[DONE] Migration complete. Restart uvicorn if it's running.")

if __name__ == "__main__":
    run()
