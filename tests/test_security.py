"""Negative security tests: tenant isolation, roles, tokens."""
from conftest import auth_headers, make_org, make_user
from app.models import Customer


def _customer(db, org, admin, name="Priya Sharma"):
    c = Customer(org_id=org.id, name=name, company="Co", email="p@example.com",
                 created_by=admin.id)
    db.add(c)
    db.commit()
    db.refresh(c)
    return c


def _ticket(client, db, org, admin, customer, title="Secret ticket"):
    r = client.post("/api/tickets", json={
        "customer_id": customer.id, "title": title,
        "category": "general", "priority": "low",
    }, headers=auth_headers(admin))
    assert r.status_code == 201, r.text
    return r.json()


def test_cross_tenant_ticket_read_returns_404(client, db, org, org2, admin):
    # Admin of org2 creates a ticket; admin of org must NOT see it.
    admin2 = make_user(db, org2, "admin2@other.example", "admin")
    customer2 = _customer(db, org2, admin2, name="Other Customer")
    ticket2 = _ticket(client, db, org2, admin2, customer2)
    r = client.get(f"/api/tickets/{ticket2['id']}", headers=auth_headers(admin))
    assert r.status_code == 404


def test_cross_tenant_ticket_write_returns_404(client, db, org, org2, admin):
    admin2 = make_user(db, org2, "admin2b@other.example", "admin")
    customer2 = _customer(db, org2, admin2, name="Other Customer 2")
    ticket2 = _ticket(client, db, org2, admin2, customer2)
    r = client.post(f"/api/tickets/{ticket2['id']}/status",
                    json={"status": "closed"}, headers=auth_headers(admin))
    assert r.status_code == 404
    # And the ticket is unchanged.
    r = client.get(f"/api/tickets/{ticket2['id']}", headers=auth_headers(admin2))
    assert r.json()["status"] == "open"


def test_cross_tenant_customer_returns_404(client, db, org, org2, admin):
    admin2 = make_user(db, org2, "admin2c@other.example", "admin")
    customer2 = _customer(db, org2, admin2, name="Hidden Customer")
    r = client.get(f"/api/customers/{customer2.id}", headers=auth_headers(admin))
    assert r.status_code == 404


def test_cross_tenant_list_shows_only_own_org(client, db, org, org2, admin):
    admin2 = make_user(db, org2, "admin2d@other.example", "admin")
    customer2 = _customer(db, org2, admin2, name="Other Co Customer")
    _ticket(client, db, org2, admin2, customer2, title="Other org ticket")
    customer1 = _customer(db, org, admin)
    _ticket(client, db, org, admin, customer1, title="My org ticket")
    r = client.get("/api/tickets", headers=auth_headers(admin))
    titles = [t["title"] for t in r.json()]
    assert "My org ticket" in titles
    assert "Other org ticket" not in titles


def test_viewer_cannot_create_ticket(client, db, org, admin, viewer):
    customer = _customer(db, org, admin)
    r = client.post("/api/tickets", json={
        "customer_id": customer.id, "title": "Viewer tries",
        "category": "general", "priority": "low",
    }, headers=auth_headers(viewer))
    assert r.status_code == 403


def test_agent_cannot_delete_ticket(client, db, org, admin, agent):
    customer = _customer(db, org, admin)
    ticket = _ticket(client, db, org, admin, customer)
    r = client.delete(f"/api/tickets/{ticket['id']}", headers=auth_headers(agent))
    assert r.status_code == 403


def test_agent_cannot_assign_ticket(client, db, org, admin, agent):
    customer = _customer(db, org, admin)
    ticket = _ticket(client, db, org, admin, customer)
    r = client.patch(f"/api/tickets/{ticket['id']}",
                     json={"assignee_id": agent.id}, headers=auth_headers(agent))
    assert r.status_code == 403


def test_agent_cannot_edit_unassigned_others_ticket(client, db, org, admin, agent, agent2):
    # Ticket assigned to agent2; agent (not assigned) may not edit it.
    customer = _customer(db, org, admin)
    ticket = _ticket(client, db, org, admin, customer)
    r = client.patch(f"/api/tickets/{ticket['id']}",
                     json={"assignee_id": agent2.id}, headers=auth_headers(admin))
    assert r.status_code == 200
    r = client.post(f"/api/tickets/{ticket['id']}/comments",
                    json={"body": "I should not be able to do this."},
                    headers=auth_headers(agent))
    assert r.status_code == 403


def test_no_token_returns_401(client):
    assert client.get("/api/tickets").status_code == 401
    assert client.get("/api/dashboard").status_code == 401


def test_invalid_token_returns_401(client):
    r = client.get("/api/tickets", headers={"Authorization": "Bearer not-a-real-token"})
    assert r.status_code == 401


def test_expired_token_returns_401(client, db, org, admin):
    from app import auth
    expired = auth.create_access_token(admin.id, org.id, expires_minutes=-1)
    r = client.get("/api/tickets", headers={"Authorization": f"Bearer {expired}"})
    assert r.status_code == 401


def test_viewer_cannot_change_org_settings(client, db, org, viewer):
    r = client.patch("/api/org", json={"name": "Hacked Org"}, headers=auth_headers(viewer))
    assert r.status_code == 403


def test_cross_tenant_csv_export_only_own_org(client, db, org, org2, admin):
    admin2 = make_user(db, org2, "admin2e@other.example", "admin")
    customer2 = _customer(db, org2, admin2, name="Other CSV Customer")
    _ticket(client, db, org2, admin2, customer2, title="Other org secret")
    r = client.get("/api/tickets/export/csv", headers=auth_headers(admin))
    assert r.status_code == 200
    assert "Other org secret" not in r.text
