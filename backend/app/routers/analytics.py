"""
Analytics router — dashboard summary and area grouping.
"""
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from sqlalchemy import func, extract

from app.database import get_db
from app.models.pothole_report import PotholeReport
from app.models.user import User
from app.services.report_service import get_analytics_summary
from app.services.presence_service import get_presence_summary
from app.utils.security import require_admin

router = APIRouter(prefix="/analytics", tags=["Analytics"])


def _normalize_analytics_type(complaint_type: Optional[str]) -> str:
    val = (complaint_type or "POTHOLE").strip().upper()
    if val not in ("POTHOLE", "WASTE", "ALL"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="complaint_type must be POTHOLE, WASTE, or ALL",
        )
    return val


@router.get("/summary")
def summary(
    complaint_type: Optional[str] = Query(
        "POTHOLE",
        description="Scope main counts to POTHOLE (default), WASTE, or ALL",
    ),
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    """
    Dashboard summary — counts by severity, priority, status, waste breakdown,
    and real-time presence. Default main totals remain scoped to POTHOLE so
    waste complaints do not distort pothole metrics.
    """
    scope = _normalize_analytics_type(complaint_type)
    data = get_analytics_summary(db, complaint_type=scope)
    # Merge real-time presence summary
    data.update(get_presence_summary(db))
    return data


@router.get("/recent")
def recent_reports(
    limit: int = 10,
    complaint_type: Optional[str] = Query(
        "POTHOLE",
        description="Filter by POTHOLE (default), WASTE, or ALL",
    ),
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    """Return the N most recent reports for the dashboard recent-activity feed."""
    scope = _normalize_analytics_type(complaint_type)
    query = db.query(PotholeReport)
    if scope != "ALL":
        query = query.filter(PotholeReport.complaint_type == scope)
    reports = query.order_by(PotholeReport.created_at.desc()).limit(limit).all()
    return [
        {
            "id": str(r.id),
            "complaint_type": r.complaint_type or "POTHOLE",
            "waste_category": r.waste_category,
            "waste_confidence": r.waste_confidence,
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
    complaint_type: Optional[str] = Query(
        "POTHOLE",
        description="Filter by POTHOLE (default), WASTE, or ALL",
    ),
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    """Monthly complaint counts — scoped to POTHOLE by default for backward compatibility."""
    scope = _normalize_analytics_type(complaint_type)
    query = db.query(
        extract("year", PotholeReport.created_at).label("year"),
        extract("month", PotholeReport.created_at).label("month"),
        func.count(PotholeReport.id).label("count"),
    )
    if scope != "ALL":
        query = query.filter(PotholeReport.complaint_type == scope)
    rows = query.group_by("year", "month").order_by("year", "month").all()
    return [
        {"year": int(r.year), "month": int(r.month), "count": r.count}
        for r in rows
    ]
