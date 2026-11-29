"""Customer router: CRM profiles, contacts, interaction timeline, search."""
from fastapi import APIRouter, Depends
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Contact, Customer, Note, User
from ..schemas import ContactIn, ContactOut, CustomerIn, CustomerOut, NoteIn, NoteOut
from ..security import get_org_customer_or_404, require_roles
from ..services import audit

router = APIRouter(prefix="/api/customers", tags=["customers"])


@router.get("", response_model=list[CustomerOut])
def list_customers(
    q: str = "",
    skip: int = 0,
    limit: int = 50,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "manager", "agent", "viewer")),
):
    """Searchable, paginated customer list — this org only."""
    query = db.query(Customer).filter(Customer.org_id == user.org_id)
    if q:
        like = f"%{q}%"
        query = query.filter(or_(
            Customer.name.ilike(like), Customer.company.ilike(like), Customer.email.ilike(like),
        ))
    rows = query.order_by(Customer.name).offset(skip).limit(min(limit, 100)).all()
    return [CustomerOut.model_validate(r) for r in rows]


@router.post("", response_model=CustomerOut, status_code=201)
def create_customer(
    payload: CustomerIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "manager", "agent")),
):
    customer = Customer(org_id=user.org_id, created_by=user.id, **payload.model_dump())
    db.add(customer)
    db.commit()
    db.refresh(customer)
    audit(db, user.org_id, user.id, "customer", customer.id, "customer_created",
          after={"name": customer.name, "company": customer.company})
    db.commit()
    return CustomerOut.model_validate(customer)


@router.get("/{customer_id}", response_model=CustomerOut)
def get_customer(
    customer_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "manager", "agent", "viewer")),
):
    return CustomerOut.model_validate(get_org_customer_or_404(db, customer_id, user.org_id))


@router.get("/{customer_id}/contacts", response_model=list[ContactOut])
def list_contacts(
    customer_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "manager", "agent", "viewer")),
):
    customer = get_org_customer_or_404(db, customer_id, user.org_id)
    rows = db.query(Contact).filter(Contact.customer_id == customer.id).all()
    return [ContactOut.model_validate(r) for r in rows]


@router.post("/{customer_id}/contacts", response_model=ContactOut, status_code=201)
def add_contact(
    customer_id: int,
    payload: ContactIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "manager", "agent")),
):
    customer = get_org_customer_or_404(db, customer_id, user.org_id)
    contact = Contact(customer_id=customer.id, **payload.model_dump())
    db.add(contact)
    db.commit()
    db.refresh(contact)
    return ContactOut.model_validate(contact)


@router.get("/{customer_id}/notes", response_model=list[NoteOut])
def list_notes(
    customer_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "manager", "agent", "viewer")),
):
    """Interaction timeline for one customer, newest first."""
    customer = get_org_customer_or_404(db, customer_id, user.org_id)
    rows = (
        db.query(Note)
        .filter(Note.customer_id == customer.id)
        .order_by(Note.created_at.desc(), Note.id.desc())
        .all()
    )
    return [NoteOut.model_validate(r) for r in rows]


@router.post("/{customer_id}/notes", response_model=NoteOut, status_code=201)
def add_note(
    customer_id: int,
    payload: NoteIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "manager", "agent")),
):
    customer = get_org_customer_or_404(db, customer_id, user.org_id)
    note = Note(customer_id=customer.id, author_id=user.id, body=payload.body)
    db.add(note)
    db.commit()
    db.refresh(note)
    return NoteOut.model_validate(note)
