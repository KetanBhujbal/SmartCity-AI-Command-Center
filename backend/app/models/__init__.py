# models package — import all models so SQLAlchemy metadata is complete
from app.models import (  # noqa: F401
    user,
    pothole_report,
    detection_result,
    status_history,
    worker,
    worker_assignment,
    presence_session,
    notification,
    device_token,
    report_image,
)
