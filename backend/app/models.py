"""SQLAlchemy models for OpsBridge.

Every record that belongs to a tenant carries org_id, and every query in
the routers filters by the current user's org_id. That is the whole
tenant-isolation mechanism: there is no code path that reads another
organisation's rows.
"""
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from .database import Base


def _utcnow():
    return datetime.now(timezone.utc)


class Organization(Base):
    __tablename__ = "organizations"

    id = Column(Integer, primary_key=True)
    name = Column(String(200), nullable=False)
    # IANA timezone name, e.g. "Asia/Kolkata". All timestamps are stored
    # in UTC; this is only used to display/plan SLA due times.
    timezone = Column(String(100), default="UTC")
    # Business hours used by the SLA engine when sla_use_business_hours
    # is on. Days are ISO weekday numbers (1=Mon .. 7=Sun), comma separated.
    business_days = Column(String(50), default="1,2,3,4,5")
    business_start_hour = Column(Integer, default=9)
    business_end_hour = Column(Integer, default=18)
    sla_use_business_hours = Column(Boolean, default=True)
    auto_assign_enabled = Column(Boolean, default=True)
    created_at = Column(DateTime, default=_utcnow)

    users = relationship("User", back_populates="org")
    customers = relationship("Customer", back_populates="org")
    tickets = relationship("Ticket", back_populates="org")
    sla_policies = relationship("SLAPolicy", back_populates="org")


class SLAPolicy(Base):
    """Response/resolution targets (minutes) for one priority in one org."""

    __tablename__ = "sla_policies"
    __table_args__ = (UniqueConstraint("org_id", "priority"),)

    id = Column(Integer, primary_key=True)
    org_id = Column(Integer, ForeignKey("organizations.id"), nullable=False)
    priority = Column(String(20), nullable=False)  # low/medium/high/urgent
    response_minutes = Column(Integer, nullable=False)
    resolution_minutes = Column(Integer, nullable=False)

    org = relationship("Organization", back_populates="sla_policies")


class Team(Base):
    __tablename__ = "teams"

    id = Column(Integer, primary_key=True)
    org_id = Column(Integer, ForeignKey("organizations.id"), nullable=False)
    name = Column(String(200), nullable=False)

    org = relationship("Organization")
    members = relationship("User", back_populates="team")


class User(Base):
    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("org_id", "email"),)

    id = Column(Integer, primary_key=True)
    org_id = Column(Integer, ForeignKey("organizations.id"), nullable=False)
    team_id = Column(Integer, ForeignKey("teams.id"), nullable=True)
    email = Column(String(255), nullable=False)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(200), nullable=False)
    # admin | manager | agent | viewer (read-only)
    role = Column(String(20), nullable=False, default="agent")
    # Categories this agent handles, comma separated, e.g. "billing,technical".
    # Used by auto-assignment to prefer a matching agent.
    categories = Column(String(500), default="")
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=_utcnow)

    org = relationship("Organization", back_populates="users")
    team = relationship("Team", back_populates="members")


class Customer(Base):
    __tablename__ = "customers"

    id = Column(Integer, primary_key=True)
    org_id = Column(Integer, ForeignKey("organizations.id"), nullable=False)
    name = Column(String(200), nullable=False)
    company = Column(String(200), default="")
    email = Column(String(255), default="")
    phone = Column(String(50), default="")
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, default=_utcnow)

    org = relationship("Organization", back_populates="customers")
    contacts = relationship("Contact", back_populates="customer")
    notes = relationship("Note", back_populates="customer")
    tickets = relationship("Ticket", back_populates="customer")


class Contact(Base):
    __tablename__ = "contacts"

    id = Column(Integer, primary_key=True)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False)
    name = Column(String(200), nullable=False)
    email = Column(String(255), default="")
    phone = Column(String(50), default="")
    role = Column(String(100), default="")

    customer = relationship("Customer", back_populates="contacts")


class Note(Base):
    """One entry on a customer's interaction timeline."""

    __tablename__ = "notes"

    id = Column(Integer, primary_key=True)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False)
    author_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    body = Column(Text, nullable=False)
    created_at = Column(DateTime, default=_utcnow)

    customer = relationship("Customer", back_populates="notes")


class Ticket(Base):
    __tablename__ = "tickets"

    id = Column(Integer, primary_key=True)
    org_id = Column(Integer, ForeignKey("organizations.id"), nullable=False)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False)
    title = Column(String(300), nullable=False)
    description = Column(Text, default="")
    category = Column(String(100), default="general")
    priority = Column(String(20), nullable=False, default="medium")
    # open | in_progress | waiting_customer | resolved | closed
    status = Column(String(30), nullable=False, default="open")
    assignee_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, default=_utcnow)
    first_response_at = Column(DateTime, nullable=True)
    resolved_at = Column(DateTime, nullable=True)
    closed_at = Column(DateTime, nullable=True)
    response_due_at = Column(DateTime, nullable=True)
    resolution_due_at = Column(DateTime, nullable=True)
    escalated = Column(Boolean, default=False)
    sla_breached = Column(Boolean, default=False)

    org = relationship("Organization", back_populates="tickets")
    customer = relationship("Customer", back_populates="tickets")
    assignee = relationship("User", foreign_keys=[assignee_id])
    comments = relationship("Comment", back_populates="ticket")
    history = relationship("TicketHistory", back_populates="ticket")


class Comment(Base):
    __tablename__ = "comments"

    id = Column(Integer, primary_key=True)
    ticket_id = Column(Integer, ForeignKey("tickets.id"), nullable=False)
    author_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    body = Column(Text, nullable=False)
    is_internal = Column(Boolean, default=False)
    created_at = Column(DateTime, default=_utcnow)

    ticket = relationship("Ticket", back_populates="comments")


class TicketHistory(Base):
    """Every status change, assignment and escalation, preserved forever."""

    __tablename__ = "ticket_history"

    id = Column(Integer, primary_key=True)
    ticket_id = Column(Integer, ForeignKey("tickets.id"), nullable=False)
    actor_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    action = Column(String(50), nullable=False)  # created/status_change/assignment/comment/escalation
    old_value = Column(String(200), default="")
    new_value = Column(String(200), default="")
    note = Column(Text, default="")
    created_at = Column(DateTime, default=_utcnow)

    ticket = relationship("Ticket", back_populates="history")


class AuditLog(Base):
    """Who changed what, when — with before/after values for key actions."""

    __tablename__ = "audit_log"

    id = Column(Integer, primary_key=True)
    org_id = Column(Integer, ForeignKey("organizations.id"), nullable=False)
    actor_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    entity_type = Column(String(50), nullable=False)  # ticket/customer/user/org
    entity_id = Column(Integer, nullable=False)
    action = Column(String(100), nullable=False)
    before_json = Column(Text, default="")
    after_json = Column(Text, default="")
    created_at = Column(DateTime, default=_utcnow)


class Notification(Base):
    """In-app notification for one user. Email is a logged stub (see
    services.notify); nothing here ever blocks an API request."""

    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True)
    org_id = Column(Integer, ForeignKey("organizations.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    kind = Column(String(50), nullable=False)  # assignment/sla_warning/status_change
    message = Column(Text, nullable=False)
    ticket_id = Column(Integer, ForeignKey("tickets.id"), nullable=True)
    is_read = Column(Boolean, default=False)
    created_at = Column(DateTime, default=_utcnow)
