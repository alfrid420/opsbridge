"""Pydantic request/response schemas (the API's public contract)."""
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


# ---- Auth ----
class RegisterRequest(BaseModel):
    org_name: str = Field(..., min_length=1, max_length=200)
    full_name: str = Field(..., min_length=1, max_length=200)
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=8, max_length=128)
    timezone: str = "Asia/Kolkata"


class LoginRequest(BaseModel):
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: "UserOut"


class UserOut(BaseModel):
    id: int
    org_id: int
    team_id: Optional[int]
    email: str
    full_name: str
    role: str
    categories: str

    class Config:
        from_attributes = True


class UserCreate(BaseModel):
    email: str
    full_name: str
    password: str = Field(..., min_length=8)
    role: str = "agent"
    team_id: Optional[int] = None
    categories: str = ""


# ---- Organisation ----
class OrgUpdate(BaseModel):
    name: Optional[str] = None
    timezone: Optional[str] = None
    business_days: Optional[str] = None
    business_start_hour: Optional[int] = None
    business_end_hour: Optional[int] = None
    sla_use_business_hours: Optional[bool] = None
    auto_assign_enabled: Optional[bool] = None


class OrgOut(BaseModel):
    id: int
    name: str
    timezone: str
    business_days: str
    business_start_hour: int
    business_end_hour: int
    sla_use_business_hours: bool
    auto_assign_enabled: bool

    class Config:
        from_attributes = True


class SLAPolicyIn(BaseModel):
    priority: str
    response_minutes: int = Field(..., gt=0)
    resolution_minutes: int = Field(..., gt=0)


class SLAPolicyOut(BaseModel):
    id: int
    org_id: int
    priority: str
    response_minutes: int
    resolution_minutes: int

    class Config:
        from_attributes = True


# ---- Customers ----
class ContactIn(BaseModel):
    name: str
    email: str = ""
    phone: str = ""
    role: str = ""


class ContactOut(BaseModel):
    id: int
    name: str
    email: str
    phone: str
    role: str

    class Config:
        from_attributes = True


class CustomerIn(BaseModel):
    name: str
    company: str = ""
    email: str = ""
    phone: str = ""


class CustomerOut(BaseModel):
    id: int
    org_id: int
    name: str
    company: str
    email: str
    phone: str
    created_at: datetime

    class Config:
        from_attributes = True


class NoteIn(BaseModel):
    body: str = Field(..., min_length=1)


class NoteOut(BaseModel):
    id: int
    author_id: int
    body: str
    created_at: datetime

    class Config:
        from_attributes = True


# ---- Tickets ----
class TicketIn(BaseModel):
    customer_id: int
    title: str = Field(..., min_length=1, max_length=300)
    description: str = ""
    category: str = "general"
    priority: str = "medium"


class TicketUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    category: Optional[str] = None
    priority: Optional[str] = None
    assignee_id: Optional[int] = None


class StatusChange(BaseModel):
    status: str
    note: str = ""


class CommentIn(BaseModel):
    body: str = Field(..., min_length=1)
    is_internal: bool = False


class CommentOut(BaseModel):
    id: int
    author_id: int
    body: str
    is_internal: bool
    created_at: datetime

    class Config:
        from_attributes = True


class HistoryOut(BaseModel):
    id: int
    actor_id: Optional[int]
    action: str
    old_value: str
    new_value: str
    note: str
    created_at: datetime

    class Config:
        from_attributes = True


class TicketOut(BaseModel):
    id: int
    org_id: int
    customer_id: int
    title: str
    description: str
    category: str
    priority: str
    status: str
    assignee_id: Optional[int]
    created_by: int
    created_at: datetime
    first_response_at: Optional[datetime]
    resolved_at: Optional[datetime]
    closed_at: Optional[datetime]
    response_due_at: Optional[datetime]
    resolution_due_at: Optional[datetime]
    escalated: bool
    sla_breached: bool
    sla_status: str = "ok"

    class Config:
        from_attributes = True


# ---- Dashboard / misc ----
class DashboardOut(BaseModel):
    open_tickets: int
    overdue_tickets: int
    escalated_tickets: int
    avg_first_response_minutes: Optional[float]
    avg_resolution_minutes: Optional[float]
    workload: List[dict]


class AuditOut(BaseModel):
    id: int
    actor_id: Optional[int]
    entity_type: str
    entity_id: int
    action: str
    before_json: str
    after_json: str
    created_at: datetime

    class Config:
        from_attributes = True


class NotificationOut(BaseModel):
    id: int
    kind: str
    message: str
    ticket_id: Optional[int]
    is_read: bool
    created_at: datetime

    class Config:
        from_attributes = True


TokenResponse.model_rebuild()
