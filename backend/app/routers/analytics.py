"""
Analytics router — dashboard summary and area grouping.
"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func, extract

from app.database import get_db
from app.models.pothole_report import PotholeReport
from app.models.user import User
from app.services.report_service import get_analytics_summary
from app.services.presence_service import get_presence_summary
from app.utils.security import require_admin

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get("/summary")
def summary(
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    """
    Dashboard summary — counts by severity, priority, status, and real-time presence.
    Used by the admin dashboard widget row.
    Presence data (users_online, workers_online, etc.) comes from actual backend state.
    """
    data = get_analytics_summary(db)
    # Merge real-time presence summary
    data.update(get_presence_summary(db))
    return data


@router.get("/recent")
def recent_reports(
    limit: int = 10,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    """Return the N most recent reports for the dashboard recent-activity feed."""
    reports = (
        db.query(PotholeReport)
        .order_by(PotholeReport.created_at.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": str(r.id),
            "severity": r.severity.value,
            "priority": r.priority.value,
            "status": r.status.value,
            "confidence": r.confidence,
            "latitude": r.latitude,
            "longitude": r.longitude,
            "address": r.address,
            "created_at": r.created_at.isoformat(),
        }
        for r in reports
    ]


@router.get("/by-month")
def by_month(
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    """Monthly pothole report counts — useful for trend charts."""
    rows = (
        db.query(
            extract("year", PotholeReport.created_at).label("year"),
            extract("month", PotholeReport.created_at).label("month"),
            func.count(PotholeReport.id).label("count"),
        )
        .group_by("year", "month")
        .order_by("year", "month")
        .all()
    )
    return [
        {"year": int(r.year), "month": int(r.month), "count": r.count}
        for r in rows
    ]
