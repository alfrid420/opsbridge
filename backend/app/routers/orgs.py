"""Organisation router: settings, SLA policies, audit trail."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import AuditLog, Organization, SLAPolicy, User
from ..schemas import AuditOut, OrgOut, OrgUpdate, SLAPolicyIn, SLAPolicyOut
from ..security import get_current_org, require_roles
from ..services import audit

router = APIRouter(prefix="/api/org", tags=["org"])


@router.get("", response_model=OrgOut)
def get_org(org: Organization = Depends(get_current_org)):
    return OrgOut.model_validate(org)


@router.patch("", response_model=OrgOut)
def update_org(
    payload: OrgUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin")),
):
    """Only the org admin can change org settings."""
    org = db.query(Organization).filter(Organization.id == admin.org_id).first()
    before = OrgOut.model_validate(org).model_dump()
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(org, field, value)
    db.commit()
    db.refresh(org)
    after = OrgOut.model_validate(org).model_dump()
    audit(db, org.id, admin.id, "org", org.id, "org_updated", before=before, after=after)
    db.commit()
    return OrgOut.model_validate(org)


@router.get("/sla", response_model=list[SLAPolicyOut])
def list_sla(db: Session = Depends(get_db), org: Organization = Depends(get_current_org)):
    policies = db.query(SLAPolicy).filter(SLAPolicy.org_id == org.id).order_by(SLAPolicy.priority).all()
    return [SLAPolicyOut.model_validate(p) for p in policies]


@router.put("/sla", response_model=SLAPolicyOut)
def set_sla(
    payload: SLAPolicyIn,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin")),
):
    """Create or update the SLA targets for one priority (admin only)."""
    if payload.priority not in ("low", "medium", "high", "urgent"):
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail=f"Unknown priority '{payload.priority}'")
    policy = db.query(SLAPolicy).filter(
        SLAPolicy.org_id == admin.org_id, SLAPolicy.priority == payload.priority
    ).first()
    before = SLAPolicyOut.model_validate(policy).model_dump() if policy else {}
    if policy is None:
        policy = SLAPolicy(org_id=admin.org_id, priority=payload.priority)
        db.add(policy)
    policy.response_minutes = payload.response_minutes
    policy.resolution_minutes = payload.resolution_minutes
    db.commit()
    db.refresh(policy)
    audit(db, admin.org_id, admin.id, "org", admin.org_id, "sla_updated",
          before=before, after=SLAPolicyOut.model_validate(policy).model_dump())
    db.commit()
    return SLAPolicyOut.model_validate(policy)


@router.get("/audit", response_model=list[AuditOut])
def list_audit(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "manager")),
    limit: int = 100,
):
    """Audit trail for this org only, newest first."""
    rows = (
        db.query(AuditLog)
        .filter(AuditLog.org_id == user.org_id)
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .limit(limit)
        .all()
    )
    return [AuditOut.model_validate(r) for r in rows]
