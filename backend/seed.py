"""Seed demo data for OpsBridge.

Creates TWO organisations so cross-tenant isolation is demonstrable:
  - Acme Corp (timezone Asia/Kolkata) — the main demo org
  - Globex Ltd (timezone Europe/London) — the "other" org

Each org gets one user per role (admin / manager / agent / viewer),
customers, and tickets in every state. All demo users share the password
`demo1234` (8+ chars, demo only — change it before any real use).

Usage:
    PYTHONPATH=backend .venv/bin/python backend/seed.py [--reset]
    --reset  delete all existing data first.
"""
import argparse
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app import auth  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.models import (  # noqa: E402
    Comment,
    Contact,
    Customer,
    Note,
    Organization,
    Team,
    Ticket,
    TicketHistory,
    User,
)
from app.sla import compute_due_times  # noqa: E402
from app.services import auto_assign  # noqa: E402

PASSWORD = "demo1234"


def _user(db, org, team, email, name, role, categories=""):
    u = User(
        org_id=org.id, team_id=team.id if team else None,
        email=email, hashed_password=auth.hash_password(PASSWORD),
        full_name=name, role=role, categories=categories,
    )
    db.add(u)
    db.flush()
    return u


def _ticket(db, org, customer, creator, title, category, priority, status,
            assignee=None, age_hours=5, resolved=False):
    now = datetime.now(timezone.utc)
    created = now - timedelta(hours=age_hours)
    t = Ticket(
        org_id=org.id, customer_id=customer.id, title=title,
        description=f"Demo ticket: {title}.", category=category,
        priority=priority, status=status, assignee_id=assignee.id if assignee else None,
        created_by=creator.id, created_at=created,
    )
    t.response_due_at, t.resolution_due_at = compute_due_times(created, priority, org, db)
    if status in ("resolved", "closed"):
        t.resolved_at = created + timedelta(hours=2)
        t.first_response_at = created + timedelta(minutes=25)
    if status == "closed":
        t.closed_at = created + timedelta(hours=3)
    if status in ("in_progress", "waiting_customer"):
        t.first_response_at = created + timedelta(minutes=40)
    db.add(t)
    db.flush()
    db.add(TicketHistory(ticket_id=t.id, actor_id=creator.id, action="created",
                         new_value="open", note="Seeded demo ticket"))
    if status != "open":
        db.add(TicketHistory(ticket_id=t.id, actor_id=(assignee or creator).id,
                             action="status_change", old_value="open",
                             new_value=status, note="Seeded state"))
    return t


def seed_org(db, name, tz, users_spec, customers_spec, tickets_spec):
    org = Organization(name=name, timezone=tz, business_days="1,2,3,4,5",
                       business_start_hour=9, business_end_hour=18,
                       sla_use_business_hours=True, auto_assign_enabled=True)
    db.add(org)
    db.flush()
    # Default SLA policies.
    from app.config import DEFAULT_SLA_MINUTES
    from app.models import SLAPolicy
    for prio, targets in DEFAULT_SLA_MINUTES.items():
        db.add(SLAPolicy(org_id=org.id, priority=prio,
                         response_minutes=targets["response"],
                         resolution_minutes=targets["resolution"]))
    team = Team(org_id=org.id, name="Support")
    db.add(team)
    db.flush()

    users = {}
    for email, full_name, role, cats in users_spec:
        key = email.split("@")[0]  # e.g. "agent", "agent2", "admin"
        users[key] = _user(db, org, team, email, full_name, role, cats)
    # Also allow lookup by role for the single user of that role.
    for email, full_name, role, cats in users_spec:
        users.setdefault(role, users[email.split("@")[0]])

    customers = {}
    for cname, company, email in customers_spec:
        c = Customer(org_id=org.id, name=cname, company=company, email=email,
                     created_by=users["admin"].id)
        db.add(c)
        db.flush()
        customers[cname] = c
        db.add(Contact(customer_id=c.id, name=f"{cname} (main contact)",
                       email=email, role="Operations Manager"))
        db.add(Note(customer_id=c.id, author_id=users["manager"].id,
                    body=f"Onboarding call with {cname}: wants faster responses on billing issues."))

    for spec in tickets_spec:
        title, cat, prio, status, assignee_role, cust_name, age = spec
        t = _ticket(db, org, customers[cust_name], users["manager"], title, cat, prio,
                    status, assignee=users.get(assignee_role), age_hours=age)
        if assignee_role:
            db.add(Comment(ticket_id=t.id, author_id=users[assignee_role].id,
                           body=f"Looking into this now — update on '{title}'."))
    return org, users


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true", help="Delete all existing data first")
    args = parser.parse_args()

    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        if args.reset:
            for table in reversed(Base.metadata.sorted_tables):
                db.execute(table.delete())
            db.commit()
        if db.query(Organization).count() > 0:
            print("Database already has organisations — use --reset to reseed.")
            return

        # --- Org 1: Acme Corp (main demo org) ---
        acme_users = [
            ("admin@acme.demo", "Asha Admin", "admin", ""),
            ("manager@acme.demo", "Mohan Manager", "manager", ""),
            ("agent@acme.demo", "Anita Agent", "agent", "billing,technical"),
            ("agent2@acme.demo", "Arjun Agent", "agent", "technical"),
            ("viewer@acme.demo", "Vikram Viewer", "viewer", ""),
        ]
        acme_customers = [
            ("Priya Sharma", "Sharma Retail", "priya@sharmaretail.example"),
            ("Rahul Verma", "Verma Logistics", "rahul@vermalogistics.example"),
            ("Sneha Iyer", "Iyer Foods", "sneha@iyerfoods.example"),
        ]
        acme_tickets = [
            ("Invoice total is wrong for March", "billing", "high", "in_progress", "agent", "Priya Sharma", 5),
            ("Cannot log in after password reset", "technical", "urgent", "open", None, "Rahul Verma", 2),
            ("Add a new user to our workspace", "general", "low", "waiting_customer", "agent2", "Sneha Iyer", 26),
            ("Delivery tracking page shows old data", "technical", "medium", "resolved", "agent", "Rahul Verma", 30),
            ("Request: monthly usage report", "general", "low", "closed", "agent2", "Priya Sharma", 50),
            ("Refund not received for order #4410", "billing", "high", "open", None, "Sneha Iyer", 1),
        ]
        seed_org(db, "Acme Corp", "Asia/Kolkata", acme_users, acme_customers, acme_tickets)

        # --- Org 2: Globex Ltd (the "other" tenant) ---
        globex_users = [
            ("admin@globex.demo", "Grace Admin", "admin", ""),
            ("manager@globex.demo", "George Manager", "manager", ""),
            ("agent@globex.demo", "Gina Agent", "agent", "technical"),
            ("viewer@globex.demo", "Victor Viewer", "viewer", ""),
        ]
        globex_customers = [("Oliver Brown", "Brown & Co", "oliver@brownco.example")]
        globex_tickets = [
            ("VPN access for new joiner", "technical", "medium", "open", "agent", "Oliver Brown", 3),
        ]
        seed_org(db, "Globex Ltd", "Europe/London", globex_users, globex_customers, globex_tickets)

        db.commit()
        print("Seeded 2 organisations, 9 users, 4 customers, 7 tickets.")
        print("Demo logins (password for all: demo1234):")
        print("  Acme admin:    admin@acme.demo")
        print("  Acme manager:  manager@acme.demo")
        print("  Acme agent:    agent@acme.demo")
        print("  Acme viewer:   viewer@acme.demo")
        print("  Globex admin:  admin@globex.demo")
    finally:
        db.close()


if __name__ == "__main__":
    main()
