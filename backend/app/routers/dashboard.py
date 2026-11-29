"""Dashboard router: KPIs computed live from this org's tickets."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Ticket, User
from ..schemas import DashboardOut
from ..security import require_roles
from ..sla import sla_status

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("", response_model=DashboardOut)
def dashboard(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "manager", "agent", "viewer")),
):
    now = datetime.now(timezone.utc)
    tickets = db.query(Ticket).filter(Ticket.org_id == user.org_id).all()
    open_tickets = [t for t in tickets if t.status not in ("resolved", "closed")]
    overdue = [t for t in open_tickets if sla_status(t, now) == "breached"]
    escalated = [t for t in tickets if t.escalated and t.status not in ("resolved", "closed")]

    def _avg_minutes(pairs):
        if not pairs:
            return None
        total = sum((b - a).total_seconds() / 60 for a, b in pairs)
        return round(total / len(pairs), 1)

    first_response = [(t.created_at, t.first_response_at) for t in tickets if t.first_response_at]
    resolutions = [(t.created_at, t.resolved_at) for t in tickets if t.resolved_at]

    # Workload: open tickets per assignee in this org.
    workload_rows = (
        db.query(User.full_name, func.count(Ticket.id))
        .join(Ticket, Ticket.assignee_id == User.id)
        .filter(Ticket.org_id == user.org_id, Ticket.status.notin_(["resolved", "closed"]))
        .group_by(User.id, User.full_name)
        .order_by(func.count(Ticket.id).desc())
        .all()
    )
    workload = [{"name": name, "open_tickets": count} for name, count in workload_rows]

    return DashboardOut(
        open_tickets=len(open_tickets),
        overdue_tickets=len(overdue),
        escalated_tickets=len(escalated),
        avg_first_response_minutes=_avg_minutes(first_response),
        avg_resolution_minutes=_avg_minutes(resolutions),
        workload=workload,
    )
