"""Pytest fixtures: a fresh test DB + TestClient + auth helpers."""
import os
import sys
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Point the app at a throwaway test database BEFORE importing it.
TEST_DB = Path(__file__).resolve().parent.parent / "test.db"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB}"

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app import auth  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Organization, SLAPolicy, User  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _db():
    if TEST_DB.exists():
        TEST_DB.unlink()
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)
    if TEST_DB.exists():
        TEST_DB.unlink()


@pytest.fixture()
def db():
    session = SessionLocal()
    yield session
    session.close()


@pytest.fixture()
def client():
    return TestClient(app)


def make_org(db, name="Test Org", tz="UTC", business_hours=True):
    org = Organization(name=name, timezone=tz, sla_use_business_hours=business_hours)
    db.add(org)
    db.commit()
    db.refresh(org)
    for prio, (resp, reso) in {
        "low": (480, 2880), "medium": (240, 1440),
        "high": (60, 480), "urgent": (30, 240),
    }.items():
        db.add(SLAPolicy(org_id=org.id, priority=prio,
                         response_minutes=resp, resolution_minutes=reso))
    db.commit()
    return org


def make_user(db, org, email, role="agent", password="password123", categories=""):
    # Unique email per call: the test DB is shared across the session,
    # and (org_id, email) is unique.
    local, _, domain = email.partition("@")
    unique_email = f"{local}+{uuid.uuid4().hex[:8]}@{domain}"
    user = User(org_id=org.id, email=unique_email,
                hashed_password=auth.hash_password(password),
                full_name=f"{role.title()} {email}", role=role, categories=categories)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@pytest.fixture()
def org(db):
    return make_org(db, "Acme Test")


@pytest.fixture()
def org2(db):
    return make_org(db, "Other Org")


@pytest.fixture()
def admin(db, org):
    return make_user(db, org, "admin@test.example", "admin")


@pytest.fixture()
def manager(db, org):
    return make_user(db, org, "manager@test.example", "manager")


@pytest.fixture()
def agent(db, org):
    return make_user(db, org, "agent@test.example", "agent", categories="billing,technical")


@pytest.fixture()
def agent2(db, org):
    return make_user(db, org, "agent2@test.example", "agent", categories="technical")


@pytest.fixture()
def viewer(db, org):
    return make_user(db, org, "viewer@test.example", "viewer")


def token_for(user):
    return auth.create_access_token(user.id, user.org_id)


def auth_headers(user):
    return {"Authorization": f"Bearer {token_for(user)}"}
