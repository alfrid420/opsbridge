"""Shared services: audit log, notifications, auto-assignment, SLA checks.

Notifications run as FastAPI BackgroundTasks so they never block an API
request. Email is a logged stub — in production this is where a real
mailer (SMTP / SendGrid) would be called.
"""
import json
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from .models import AuditLog, Notification, Ticket, User


def audit(db: Session, org_id: int, actor_id, entity_type: str, entity_id: int,
          action: str, before=None, after=None):
    """Record who changed what, with before/after values."""
    db.add(AuditLog(
        org_id=org_id, actor_id=actor_id, entity_type=entity_type,
        entity_id=entity_id, action=action,
        before_json=json.dumps(before or {}, default=str),
        after_json=json.dumps(after or {}, default=str),
    ))


def notify(db: Session, org_id: int, user_id: int, kind: str, message: str, ticket_id=None):
    """Store an in-app notification and log an email stub line."""
    db.add(Notification(
        org_id=org_id, user_id=user_id, kind=kind, message=message, ticket_id=ticket_id,
    ))
    # Email stub: in production, send a real email here. Logging keeps the
    # demo honest — nothing claims an email was sent when it was not.
    print(f"[notify] user={user_id} kind={kind} ticket={ticket_id}: {message}")


def auto_assign(db: Session, org, ticket: Ticket):
    """Assign a new ticket to the agent with the fewest open tickets.

    Prefer agents whose `categories` include the ticket's category; if
    nobody matches, fall back to all agents in the org. Returns the
    chosen user, or None if no agent exists.
    """
    agents = (
        db.query(User)
        .filter(User.org_id == org.id, User.role == "agent", User.is_active == True)  # noqa: E712
        .all()
    )
    if not agents:
        return None
    matching = [a for a in agents if ticket.category in _categories_of(a)]
    pool = matching or agents
    # Fewest open tickets wins; ties broken by lowest user id (stable).
    def open_count(u):
        return db.query(Ticket).filter(
            Ticket.assignee_id == u.id, Ticket.status.notin_(["resolved", "closed"]),
        ).count()

    return min(pool, key=lambda u: (open_count(u), u.id))


def _categories_of(user: User):
    return {c.strip().lower() for c in (user.categories or "").split(",") if c.strip()}


def run_sla_checks(db: Session, org) -> list:
    """Find tickets that breached or are near their SLA and act on them.

    - Breached: mark sla_breached, escalate, notify all managers/admins.
    - Warning (80% of window elapsed): notify the assignee once.
    Returns the list of tickets that were escalated. Safe to call often:
    it only notifies again for a ticket that newly crossed a threshold.
    """
    from .sla import sla_status

    now = datetime.now(timezone.utc)
    escalated = []
    tickets = db.query(Ticket).filter(
        Ticket.org_id == org.id, Ticket.status.notin_(["resolved", "closed"]),
    ).all()
    managers = db.query(User).filter(
        User.org_id == org.id, User.role.in_(["admin", "manager"]), User.is_active == True  # noqa: E712
    ).all()
    for ticket in tickets:
        status = sla_status(ticket, now)
        if status == "breached" and not ticket.escalated:
            ticket.escalated = True
            ticket.sla_breached = True
            escalated.append(ticket)
            for m in managers:
                notify(db, org.id, m.id, "sla_warning",
                       f"Ticket #{ticket.id} '{ticket.title}' breached its SLA and was escalated.",
                       ticket_id=ticket.id)
            if ticket.assignee_id:
                notify(db, org.id, ticket.assignee_id, "sla_warning",
                       f"Ticket #{ticket.id} '{ticket.title}' breached its SLA.",
                       ticket_id=ticket.id)
        elif status == "warning" and ticket.assignee_id and not ticket.sla_breached:
            # Only warn once per ticket: check for an existing warning.
            already = db.query(Notification).filter(
                Notification.ticket_id == ticket.id, Notification.kind == "sla_warning",
            ).first()
            if not already:
                notify(db, org.id, ticket.assignee_id, "sla_warning",
                       f"Ticket #{ticket.id} '{ticket.title}' is close to breaching its SLA.",
                       ticket_id=ticket.id)
    db.commit()
    return escalated
