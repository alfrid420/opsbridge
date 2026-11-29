"""Auth router: register (creates org + first admin), login, me."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from .. import auth, config
from ..database import get_db
from ..models import Organization, SLAPolicy, User
from ..schemas import LoginRequest, RegisterRequest, TokenResponse, UserCreate, UserOut
from ..security import get_current_user, require_roles
from ..services import audit

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _seed_sla_policies(db: Session, org_id: int):
    for priority, targets in config.DEFAULT_SLA_MINUTES.items():
        db.add(SLAPolicy(
            org_id=org_id, priority=priority,
            response_minutes=targets["response"], resolution_minutes=targets["resolution"],
        ))


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    """Create a new organisation and its first admin user."""
    org = Organization(name=payload.org_name, timezone=payload.timezone)
    db.add(org)
    db.flush()  # get org.id before creating the user
    _seed_sla_policies(db, org.id)
    user = User(
        org_id=org.id, email=payload.email.lower().strip(),
        hashed_password=auth.hash_password(payload.password),
        full_name=payload.full_name, role="admin",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    audit(db, org.id, user.id, "org", org.id, "org_created", after={"name": org.name})
    audit(db, org.id, user.id, "user", user.id, "user_created", after={"email": user.email, "role": "admin"})
    db.commit()
    token = auth.create_access_token(user.id, org.id)
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.lower().strip()).first()
    if user is None or not auth.verify_password(payload.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account is inactive")
    token = auth.create_access_token(user.id, user.org_id)
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return UserOut.model_validate(user)


@router.post("/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin")),
):
    """Only an org admin can add users to their own org."""
    if payload.role not in ("admin", "manager", "agent", "viewer"):
        raise HTTPException(status_code=400, detail=f"Unknown role '{payload.role}'")
    existing = db.query(User).filter(
        User.org_id == admin.org_id, User.email == payload.email.lower().strip()
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail="A user with this email already exists in your organisation")
    user = User(
        org_id=admin.org_id, email=payload.email.lower().strip(),
        hashed_password=auth.hash_password(payload.password),
        full_name=payload.full_name, role=payload.role,
        team_id=payload.team_id, categories=payload.categories,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    audit(db, admin.org_id, admin.id, "user", user.id, "user_created",
          after={"email": user.email, "role": user.role})
    db.commit()
    return UserOut.model_validate(user)


@router.get("/users", response_model=list[UserOut])
def list_users(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "manager")),
):
    """Admins and managers see everyone in their own org — never other orgs."""
    users = db.query(User).filter(User.org_id == user.org_id).order_by(User.full_name).all()
    return [UserOut.model_validate(u) for u in users]
