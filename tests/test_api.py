"""Integration tests: auth, customers, tickets, comments, CSV, dashboard."""
from conftest import auth_headers, make_user
from app.models import Customer


def _customer(db, org, admin, name="Priya Sharma"):
    c = Customer(org_id=org.id, name=name, company="Sharma Retail",
                 email="priya@example.com", created_by=admin.id)
    db.add(c)
    db.commit()
    db.refresh(c)
    return c


def test_register_creates_org_and_admin(client):
    r = client.post("/api/auth/register", json={
        "org_name": "New Org", "full_name": "First Admin",
        "email": "first@neworg.example", "password": "password123",
    })
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["user"]["role"] == "admin"
    assert body["access_token"]
    # The new admin can fetch their org.
    r2 = client.get("/api/org", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert r2.status_code == 200
    assert r2.json()["name"] == "New Org"


def test_login_wrong_password_fails(client, admin):
    # admin fixture email is randomised; log in via the register flow instead.
    r = client.post("/api/auth/register", json={
        "org_name": "Login Org", "full_name": "Lena Login",
        "email": "lena@loginorg.example", "password": "password123",
    })
    assert r.status_code == 201
    r2 = client.post("/api/auth/login", json={
        "email": "lena@loginorg.example", "password": "wrongpassword",
    })
    assert r2.status_code == 401
    r3 = client.post("/api/auth/login", json={
        "email": "lena@loginorg.example", "password": "password123",
    })
    assert r3.status_code == 200
    assert r3.json()["access_token"]


def test_create_and_list_tickets(client, db, org, admin, agent):
    customer = _customer(db, org, admin)
    r = client.post("/api/tickets", json={
        "customer_id": customer.id, "title": "Invoice wrong",
        "description": "March invoice total is off.", "category": "billing",
        "priority": "high",
    }, headers=auth_headers(admin))
    assert r.status_code == 201, r.text
    ticket = r.json()
    assert ticket["status"] == "open"
    assert ticket["response_due_at"] is not None
    assert ticket["resolution_due_at"] is not None
    # Auto-assignment: the billing-category agent should get it.
    assert ticket["assignee_id"] == agent.id

    r2 = client.get("/api/tickets", headers=auth_headers(admin))
    assert r2.status_code == 200
    assert len(r2.json()) == 1
    assert r2.json()[0]["title"] == "Invoice wrong"


def test_ticket_filters_and_pagination(client, db, org, admin, agent):
    customer = _customer(db, org, admin)
    for i, prio in enumerate(["low", "high", "urgent"]):
        client.post("/api/tickets", json={
            "customer_id": customer.id, "title": f"Ticket {i}",
            "category": "general", "priority": prio,
        }, headers=auth_headers(admin))
    r = client.get("/api/tickets?priority=high", headers=auth_headers(admin))
    assert len(r.json()) == 1
    r = client.get("/api/tickets?limit=2", headers=auth_headers(admin))
    assert len(r.json()) == 2
    r = client.get("/api/tickets?q=Ticket 1", headers=auth_headers(admin))
    assert len(r.json()) == 1
    assert r.json()[0]["title"] == "Ticket 1"


def test_status_change_and_history(client, db, org, admin, agent):
    customer = _customer(db, org, admin)
    ticket = client.post("/api/tickets", json={
        "customer_id": customer.id, "title": "Login fails",
        "category": "technical", "priority": "medium",
    }, headers=auth_headers(admin)).json()
    tid = ticket["id"]
    # Valid move.
    r = client.post(f"/api/tickets/{tid}/status", json={"status": "in_progress"},
                    headers=auth_headers(agent))
    assert r.status_code == 200
    assert r.json()["status"] == "in_progress"
    # Invalid move: in_progress -> open is not allowed.
    r = client.post(f"/api/tickets/{tid}/status", json={"status": "open"},
                    headers=auth_headers(agent))
    assert r.status_code == 422
    assert "in_progress" in r.json()["detail"]
    # History preserved.
    r = client.get(f"/api/tickets/{tid}/history", headers=auth_headers(admin))
    actions = [h["action"] for h in r.json()]
    assert "created" in actions and "status_change" in actions


def test_reopen_flow(client, db, org, admin, agent):
    customer = _customer(db, org, admin)
    ticket = client.post("/api/tickets", json={
        "customer_id": customer.id, "title": "Reopen me",
        "category": "general", "priority": "low",
    }, headers=auth_headers(admin)).json()
    tid = ticket["id"]
    client.post(f"/api/tickets/{tid}/status", json={"status": "resolved"},
                headers=auth_headers(admin))
    r = client.post(f"/api/tickets/{tid}/status", json={"status": "open", "note": "not fixed"},
                    headers=auth_headers(admin))
    assert r.status_code == 200
    assert r.json()["status"] == "open"
    assert r.json()["resolved_at"] is None


def test_comment_sets_first_response(client, db, org, admin, agent):
    customer = _customer(db, org, admin)
    ticket = client.post("/api/tickets", json={
        "customer_id": customer.id, "title": "Need help",
        "category": "general", "priority": "medium",
    }, headers=auth_headers(admin)).json()
    tid = ticket["id"]
    assert ticket["first_response_at"] is None
    r = client.post(f"/api/tickets/{tid}/comments",
                    json={"body": "On it, checking now."}, headers=auth_headers(agent))
    assert r.status_code == 201
    r = client.get(f"/api/tickets/{tid}", headers=auth_headers(admin))
    assert r.json()["first_response_at"] is not None


def test_csv_export(client, db, org, admin):
    customer = _customer(db, org, admin)
    client.post("/api/tickets", json={
        "customer_id": customer.id, "title": "Export me",
        "category": "general", "priority": "low",
    }, headers=auth_headers(admin))
    r = client.get("/api/tickets/export/csv", headers=auth_headers(admin))
    assert r.status_code == 200
    assert "Export me" in r.text
    assert r.text.startswith("id,title,customer_id")
    assert "attachment" in r.headers.get("content-disposition", "")


def test_dashboard_counts(client, db, org, admin):
    customer = _customer(db, org, admin)
    client.post("/api/tickets", json={
        "customer_id": customer.id, "title": "Dash 1",
        "category": "general", "priority": "low",
    }, headers=auth_headers(admin))
    client.post("/api/tickets", json={
        "customer_id": customer.id, "title": "Dash 2",
        "category": "general", "priority": "low",
    }, headers=auth_headers(admin))
    r = client.get("/api/dashboard", headers=auth_headers(admin))
    assert r.status_code == 200
    body = r.json()
    assert body["open_tickets"] == 2
    assert body["overdue_tickets"] == 0
    assert body["avg_first_response_minutes"] is None  # no responses yet


def test_customer_crud_and_notes(client, db, org, admin, viewer):
    r = client.post("/api/customers", json={
        "name": "Rahul Verma", "company": "Verma Logistics",
        "email": "rahul@example.com",
    }, headers=auth_headers(admin))
    assert r.status_code == 201
    cid = r.json()["id"]
    r = client.post(f"/api/customers/{cid}/notes",
                    json={"body": "Called about delivery delay."},
                    headers=auth_headers(admin))
    assert r.status_code == 201
    r = client.get(f"/api/customers/{cid}/notes", headers=auth_headers(viewer))
    assert len(r.json()) == 1
    assert "delivery delay" in r.json()[0]["body"]


def test_audit_trail_records_ticket_creation(client, db, org, admin):
    customer = _customer(db, org, admin)
    client.post("/api/tickets", json={
        "customer_id": customer.id, "title": "Audit me",
        "category": "general", "priority": "low",
    }, headers=auth_headers(admin))
    r = client.get("/api/org/audit", headers=auth_headers(admin))
    assert r.status_code == 200
    actions = [a["action"] for a in r.json()]
    assert "ticket_created" in actions


def test_auto_assign_prefers_least_loaded(client, db, org, admin, agent, agent2):
    """Two agents; the second ticket should go to the agent with fewer open tickets."""
    customer = _customer(db, org, admin)
    # agent handles billing+technical, agent2 handles technical only.
    t1 = client.post("/api/tickets", json={
        "customer_id": customer.id, "title": "Tech 1",
        "category": "technical", "priority": "low",
    }, headers=auth_headers(admin)).json()
    t2 = client.post("/api/tickets", json={
        "customer_id": customer.id, "title": "Tech 2",
        "category": "technical", "priority": "low",
    }, headers=auth_headers(admin)).json()
    # Both agents match "technical"; first ticket goes to the lowest id,
    # second goes to the other one (fewest open tickets).
    assert t1["assignee_id"] != t2["assignee_id"]
    assert {t1["assignee_id"], t2["assignee_id"]} == {agent.id, agent2.id}
