"""Request security: who you are, which org you belong to, what you may do.

Tenant isolation rule: the current user can only ever touch rows whose
org_id matches their own org. Routers enforce this by filtering every
query on org_id, and by returning 404 (not 403) when an object from
another org is requested — so we never confirm that it exists.
"""
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from . import auth
from .database import get_db
from .models import Organization, User

bearer = HTTPBearer(auto_error=False)

# Role hierarchy for permission checks: higher number = more power.
ROLE_RANK = {"viewer": 1, "agent": 2, "manager": 3, "admin": 4}


def get_current_user(
    creds: HTTPAuthorizationCredentials = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    """Decode the JWT and load the user. 401 if missing/invalid/expired."""
    if creds is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    payload = auth.decode_token(creds.credentials)
    if payload is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")
    user = db.query(User).filter(User.id == int(payload["sub"])).first()
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found or inactive")
    return user


def get_current_org(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Organization:
    org = db.query(Organization).filter(Organization.id == user.org_id).first()
    if org is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Organisation not found")
    return org


def require_roles(*roles: str):
    """Dependency factory: only users whose role is in `roles` may proceed."""

    def _check(user: User = Depends(get_current_user)):
        if user.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"This action needs one of these roles: {', '.join(roles)}. Your role is '{user.role}'.",
            )
        return user

    return _check


def can_edit_ticket(user: User, ticket) -> bool:
    """Agents may only work tickets assigned to them (or unassigned).
    Managers and admins may work any ticket in their org."""
    if user.role in ("admin", "manager"):
        return True
    if user.role == "agent":
        return ticket.assignee_id is None or ticket.assignee_id == user.id
    return False


def get_org_ticket_or_404(db: Session, ticket_id: int, org_id: int):
    """Load a ticket belonging to this org, or 404 (hides other orgs)."""
    from .models import Ticket

    ticket = db.query(Ticket).filter(Ticket.id == ticket_id, Ticket.org_id == org_id).first()
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found")
    return ticket


def get_org_customer_or_404(db: Session, customer_id: int, org_id: int):
    """Load a customer belonging to this org, or 404."""
    from .models import Customer

    customer = db.query(Customer).filter(Customer.id == customer_id, Customer.org_id == org_id).first()
    if customer is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found")
    return customer
