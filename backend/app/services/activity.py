"""Activity logging."""
from sqlalchemy.orm import Session
from app.models import ActivityLog

def log_activity(
    db: Session,
    kind: str,
    message: str,
    level: str = "info",
    tenant_id: str = None,
    buyer_id: str = None,
    ref: str = None,
) -> ActivityLog:
    row = ActivityLog(
        tenant_id=tenant_id,
        buyer_id=buyer_id,
        kind=kind,
        level=level,
        message=message,
        ref=ref,
    )
    db.add(row)
    db.flush()
    return row
