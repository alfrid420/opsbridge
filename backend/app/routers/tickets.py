"""Ticket router: lifecycle, comments, history, CSV export, escalation.

Notifications: the in-app notification row is stored synchronously (one
INSERT); the "email" is a logged stub that runs as a FastAPI
BackgroundTask so a slow mailer can never block an API request.
"""
import csv
import io
from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from fastapi.responses import PlainTextResponse
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Comment, Customer, Ticket, TicketHistory, User
from ..schemas import (
    CommentIn,
    CommentOut,
    HistoryOut,
    StatusChange,
    TicketIn,
    TicketOut,
    TicketUpdate,
)
from ..security import can_edit_ticket, get_org_customer_or_404, get_org_ticket_or_404, require_roles
from ..services import audit, auto_assign, notify, run_sla_checks
from ..sla import compute_due_times, sla_status
from ..state_machine import InvalidTransitionError, validate_transition

router = APIRouter(prefix="/api/tickets", tags=["tickets"])


def _email_stub(background: BackgroundTasks, to_user_id: int, message: str):
    """Pretend to send an email, in the background (never blocks a request)."""
    def _send():
        print(f"[email-stub] to user {to_user_id}: {message}")

    background.add_task(_send)


def _ticket_out(ticket: Ticket, now: datetime) -> TicketOut:
    data = TicketOut.model_validate(ticket)
    data.sla_status = sla_status(ticket, now)
    return data


@router.get("", response_model=list[TicketOut])
def list_tickets(
    status_filter: str = Query("", alias="status"),
    priority: str = "",
    category: str = "",
    assignee_id: int = 0,
    q: str = "",
    sort: str = "-created_at",
    skip: int = 0,
    limit: int = 50,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "manager", "agent", "viewer")),
):
    """Filtered, sorted, paginated ticket list — this org only."""
    query = db.query(Ticket).filter(Ticket.org_id == user.org_id)
    if status_filter:
        query = query.filter(Ticket.status == status_filter)
    if priority:
        query = query.filter(Ticket.priority == priority)
    if category:
        query = query.filter(Ticket.category == category)
    if assignee_id:
        query = query.filter(Ticket.assignee_id == assignee_id)
    if q:
        like = f"%{q}%"
        query = query.filter(or_(Ticket.title.ilike(like), Ticket.description.ilike(like)))
    if sort == "created_at":
        query = query.order_by(Ticket.created_at, Ticket.id)
    elif sort == "priority":
        query = query.order_by(Ticket.priority, Ticket.created_at.desc())
    else:
        query = query.order_by(Ticket.created_at.desc(), Ticket.id.desc())
    rows = query.offset(skip).limit(min(limit, 100)).all()
    now = datetime.now(timezone.utc)
    return [_ticket_out(t, now) for t in rows]


@router.post("", response_model=TicketOut, status_code=status.HTTP_201_CREATED)
def create_ticket(
    payload: TicketIn,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "manager", "agent")),
):
    customer = get_org_customer_or_404(db, payload.customer_id, user.org_id)
    if payload.priority not in ("low", "medium", "high", "urgent"):
        raise HTTPException(status_code=400, detail=f"Unknown priority '{payload.priority}'")
    org = user.org
    now = datetime.now(timezone.utc)
    ticket = Ticket(
        org_id=user.org_id, customer_id=customer.id, title=payload.title,
        description=payload.description, category=payload.category.lower(),
        priority=payload.priority, status="open", created_by=user.id,
        created_at=now,
    )
    ticket.response_due_at, ticket.resolution_due_at = compute_due_times(now, payload.priority, org, db)
    db.add(ticket)
    db.flush()
    # Workflow rule: auto-assign to the least-loaded matching agent.
    if org.auto_assign_enabled:
        assignee = auto_assign(db, org, ticket)
        if assignee is not None:
            ticket.assignee_id = assignee.id
    db.add(TicketHistory(ticket_id=ticket.id, actor_id=user.id, action="created",
                         new_value="open", note=f"Ticket created for {customer.name}"))
    audit(db, user.org_id, user.id, "ticket", ticket.id, "ticket_created",
          after={"title": ticket.title, "priority": ticket.priority, "status": "open"})
    db.commit()
    db.refresh(ticket)
    if ticket.assignee_id:
        notify(db, user.org_id, ticket.assignee_id, "assignment",
               f"You were assigned ticket #{ticket.id} '{ticket.title}'.", ticket_id=ticket.id)
        _email_stub(background, ticket.assignee_id,
                    f"You were assigned ticket #{ticket.id} '{ticket.title}'.")
        db.commit()
    return _ticket_out(ticket, now)


@router.get("/export/csv", response_class=PlainTextResponse)
def export_csv(
    status_filter: str = Query("", alias="status"),
    priority: str = "",
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "manager", "agent", "viewer")),
):
    """CSV export of this org's tickets (permission-checked, filtered)."""
    query = db.query(Ticket).filter(Ticket.org_id == user.org_id)
    if status_filter:
        query = query.filter(Ticket.status == status_filter)
    if priority:
        query = query.filter(Ticket.priority == priority)
    rows = query.order_by(Ticket.created_at.desc()).all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id", "title", "customer_id", "category", "priority", "status",
                     "assignee_id", "created_at", "response_due_at", "resolution_due_at",
                     "escalated", "sla_breached"])
    for t in rows:
        writer.writerow([t.id, t.title, t.customer_id, t.category, t.priority, t.status,
                         t.assignee_id or "", t.created_at.isoformat() if t.created_at else "",
                         t.response_due_at.isoformat() if t.response_due_at else "",
                         t.resolution_due_at.isoformat() if t.resolution_due_at else "",
                         t.escalated, t.sla_breached])
    return PlainTextResponse(buf.getvalue(), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=tickets.csv"})


@router.get("/{ticket_id}", response_model=TicketOut)
def get_ticket(
    ticket_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "manager", "agent", "viewer")),
):
    ticket = get_org_ticket_or_404(db, ticket_id, user.org_id)
    return _ticket_out(ticket, datetime.now(timezone.utc))


@router.patch("/{ticket_id}", response_model=TicketOut)
def update_ticket(
    ticket_id: int,
    payload: TicketUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "manager", "agent")),
):
    ticket = get_org_ticket_or_404(db, ticket_id, user.org_id)
    if not can_edit_ticket(user, ticket):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail="Agents can only edit tickets assigned to them (or unassigned)")
    before = {"title": ticket.title, "priority": ticket.priority, "assignee_id": ticket.assignee_id}
    changes = payload.model_dump(exclude_unset=True)
    if "assignee_id" in changes and user.role == "agent":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail="Only managers and admins can assign tickets")
    if "assignee_id" in changes and changes["assignee_id"] is not None:
        assignee = db.query(User).filter(
            User.id == changes["assignee_id"], User.org_id == user.org_id).first()
        if assignee is None:
            raise HTTPException(status_code=400, detail="Assignee not found in your organisation")
    for field, value in changes.items():
        setattr(ticket, field, value)
    if "priority" in changes:
        # Priority changed: recompute SLA due times from creation.
        ticket.response_due_at, ticket.resolution_due_at = compute_due_times(
            ticket.created_at, ticket.priority, user.org, db)
    db.commit()
    db.refresh(ticket)
    after = {"title": ticket.title, "priority": ticket.priority, "assignee_id": ticket.assignee_id}
    audit(db, user.org_id, user.id, "ticket", ticket.id, "ticket_updated", before=before, after=after)
    db.commit()
    return _ticket_out(ticket, datetime.now(timezone.utc))


@router.post("/{ticket_id}/status", response_model=TicketOut)
def change_status(
    ticket_id: int,
    payload: StatusChange,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "manager", "agent")),
):
    """Move a ticket through the state machine. Invalid moves are rejected."""
    ticket = get_org_ticket_or_404(db, ticket_id, user.org_id)
    if not can_edit_ticket(user, ticket):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail="Agents can only edit tickets assigned to them (or unassigned)")
    try:
        validate_transition(ticket.status, payload.status)
    except InvalidTransitionError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))
    old_status = ticket.status
    now = datetime.now(timezone.utc)
    ticket.status = payload.status
    if payload.status == "resolved" and ticket.resolved_at is None:
        ticket.resolved_at = now
    if payload.status == "closed":
        ticket.closed_at = now
        if ticket.resolved_at is None:
            ticket.resolved_at = now
    if payload.status == "open":  # reopen: clear resolution markers
        ticket.resolved_at = None
        ticket.closed_at = None
        ticket.escalated = False
        ticket.sla_breached = False
    db.add(TicketHistory(ticket_id=ticket.id, actor_id=user.id, action="status_change",
                         old_value=old_status, new_value=payload.status, note=payload.note))
    audit(db, user.org_id, user.id, "ticket", ticket.id, "status_change",
          before={"status": old_status}, after={"status": payload.status})
    db.commit()
    db.refresh(ticket)
    # Notify the assignee (if someone else moved it) and the creator.
    watchers = {ticket.assignee_id, ticket.created_by} - {user.id, None}
    for watcher_id in watchers:
        notify(db, user.org_id, watcher_id, "status_change",
               f"Ticket #{ticket.id} '{ticket.title}' moved from {old_status} to {payload.status}.",
               ticket_id=ticket.id)
        _email_stub(background, watcher_id,
                    f"Ticket #{ticket.id} moved from {old_status} to {payload.status}.")
    db.commit()
    return _ticket_out(ticket, now)


@router.get("/{ticket_id}/comments", response_model=list[CommentOut])
def list_comments(
    ticket_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "manager", "agent", "viewer")),
):
    ticket = get_org_ticket_or_404(db, ticket_id, user.org_id)
    rows = db.query(Comment).filter(Comment.ticket_id == ticket.id).order_by(Comment.created_at, Comment.id).all()
    return [CommentOut.model_validate(r) for r in rows]


@router.post("/{ticket_id}/comments", response_model=CommentOut, status_code=status.HTTP_201_CREATED)
def add_comment(
    ticket_id: int,
    payload: CommentIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "manager", "agent")),
):
    ticket = get_org_ticket_or_404(db, ticket_id, user.org_id)
    if not can_edit_ticket(user, ticket):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail="Agents can only comment on tickets assigned to them (or unassigned)")
    comment = Comment(ticket_id=ticket.id, author_id=user.id, body=payload.body,
                      is_internal=payload.is_internal)
    db.add(comment)
    # First response: the first comment (or status move) by staff, not the
    # customer. Customers never comment via this API, so any comment counts.
    if ticket.first_response_at is None and user.role in ("admin", "manager", "agent"):
        ticket.first_response_at = datetime.now(timezone.utc)
    db.add(TicketHistory(ticket_id=ticket.id, actor_id=user.id, action="comment",
                         new_value="comment", note=payload.body[:200]))
    db.commit()
    db.refresh(comment)
    return CommentOut.model_validate(comment)


@router.get("/{ticket_id}/history", response_model=list[HistoryOut])
def list_history(
    ticket_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "manager", "agent", "viewer")),
):
    ticket = get_org_ticket_or_404(db, ticket_id, user.org_id)
    rows = (
        db.query(TicketHistory)
        .filter(TicketHistory.ticket_id == ticket.id)
        .order_by(TicketHistory.created_at, TicketHistory.id)
        .all()
    )
    return [HistoryOut.model_validate(r) for r in rows]


@router.post("/escalate/run", response_model=dict)
def run_escalation(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "manager")),
):
    """Run the SLA check now: breach + escalate, warn near-breach tickets."""
    escalated = run_sla_checks(db, user.org)
    return {"escalated_ticket_ids": [t.id for t in escalated]}


@router.delete("/{ticket_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_ticket(
    ticket_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin")),
):
    ticket = get_org_ticket_or_404(db, ticket_id, user.org_id)
    db.query(Comment).filter(Comment.ticket_id == ticket.id).delete()
    db.query(TicketHistory).filter(TicketHistory.ticket_id == ticket.id).delete()
    audit(db, user.org_id, user.id, "ticket", ticket.id, "ticket_deleted",
          before={"title": ticket.title, "status": ticket.status})
    db.delete(ticket)
    db.commit()
    return None
