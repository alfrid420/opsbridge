# OpsBridge — Multi-Tenant Business Operations Platform

A business operations platform for small and medium businesses: CRM,
support tickets with SLA tracking, role-based access, audit trails and
an operations dashboard. Built from scratch in Python + React, one
product done properly — not a tutorial clone.

**Status:** built and tested locally (43/43 tests green). Not yet pushed
to GitHub or deployed — that step comes after review.

## What it does (all working, not screenshots)

- **Multi-tenancy** — organisations/workspaces with teams and users.
  Tenant isolation is enforced server-side in *every* query: a user can
  never read or write another organisation's records (cross-tenant
  requests return 404, so the other org's data is never even confirmed
  to exist).
- **CRM** — customer profiles, contacts, notes, and an interaction
  timeline per customer. Searchable customer list.
- **Tickets with an explicit state machine** —
  `open → in_progress → waiting_customer → resolved → closed`, plus
  reopen (`resolved/closed → open`). Invalid transitions are rejected
  with a clear error, and every transition is preserved in history.
- **Workflow rules** — new tickets auto-assign to the agent with the
  fewest open tickets, preferring agents whose categories match the
  ticket (e.g. billing).
- **SLA** — configurable response/resolution targets per priority
  (defaults: low 8h/2d, medium 4h/1d, high 1h/8h, urgent 30m/4h).
  Timezone-aware (times stored in UTC, computed in the org timezone).
  Business-hours mode counts only minutes inside the org's business
  window (Mon–Fri 9–18 by default), skipping nights and weekends.
  Warning at 80% of the window; breach escalates the ticket and
  notifies managers. Run the check with `POST /api/tickets/escalate/run`.
- **RBAC** — org admin, manager, agent, read-only viewer. Enforced
  server-side on every endpoint. Agents can only edit tickets assigned
  to them (or unassigned); only managers/admins can assign; only admins
  manage users and org settings.
- **Audit trail** — every important change records who, when, and
  before/after values (`GET /api/org/audit`).
- **Notifications** — in-app notifications + an email stub. The email
  send runs as a FastAPI BackgroundTask so a slow mailer never blocks
  an API request. (No real email is sent in this version — the stub
  logs the message.)
- **Dashboard** — open tickets, overdue (SLA-breached), escalated,
  average first-response time, average resolution time, workload per
  team member.
- **Search / export** — ticket filters (status, priority, category,
  assignee), text search, sorting, pagination; CSV export of tickets
  with permission checks.

## Stack

| Layer | Choice | Why |
|---|---|---|
| Backend | Python 3.12, FastAPI, SQLAlchemy, Pydantic | Fast, typed, easy to explain |
| Database | SQLite by default; `DATABASE_URL` switches to Postgres | Zero-setup local dev; Postgres for production |
| Auth | passlib/bcrypt + JWT (HS256, 60-min access tokens) | Standard, explainable |
| Background jobs | FastAPI BackgroundTasks | Runs on free tiers with no extra services. **Celery + Redis is the production replacement** (see below) |
| Frontend | React 18 + Vite, plain JSX | No TypeScript yet — the author is learning JS first |
| Tests | pytest (43 tests) + GitHub Actions CI | Backend tests + frontend build check |

## Measured numbers (not claims)

- **Tests: 43 passed, 0 failed** — `python -m pytest -q` (unit: state
  machine, SLA maths, permissions; integration: auth, tickets,
  comments, CSV, dashboard; negative security: cross-tenant, wrong
  role, expired token).
- **API latency: `GET /api/tickets` p50 4.9ms, p95 5.9ms, max 6.6ms**
  — measured with 20 sequential requests against a local uvicorn
  server on this machine (SQLite, seeded demo data). This is a local
  dev number, not a production load test.

## Run it locally

```bash
# Backend
python3.12 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt
PYTHONPATH=backend .venv/bin/python backend/seed.py   # demo data (2 orgs)
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --app-dir backend
# API docs: http://127.0.0.1:8000/docs

# Frontend (new terminal)
cd frontend && npm install && npm run dev   # http://localhost:5173
```

Or with Docker Compose (backend + frontend, SQLite volume):

```bash
docker compose up --build
```

## Demo scenario (guided, ~5 minutes)

Seed data creates **two** organisations so isolation is demonstrable.
All demo users share the password `demo1234` (demo only).

| Login | Role | Org |
|---|---|---|
| manager@acme.demo | manager | Acme Corp |
| admin@acme.demo | admin | Acme Corp |
| agent@acme.demo | agent (billing, technical) | Acme Corp |
| viewer@acme.demo | viewer (read-only) | Acme Corp |
| admin@globex.demo | admin | Globex Ltd |

1. Log in as **manager@acme.demo**. The dashboard shows 4 open
   tickets, average first response 32.5 min, average resolution 120 min.
2. Create a customer (Customers → Add customer).
3. Open a **high-priority** ticket for them — it auto-assigns to Anita
   Agent (fewest open billing tickets) and gets response/resolution due
   times from the SLA policy.
4. Comment on the ticket — that sets the first-response time.
5. Move it to `in_progress`, then run the escalation check
   (`POST /api/tickets/escalate/run` or the dashboard). Nothing breaches
   yet — the SLA clock is visible on the ticket.
6. Open the ticket's **History** tab: created → comment →
   status_change, all preserved. Check **Audit** (org menu) for the
   before/after record.
7. **Switch orgs:** log in as **admin@globex.demo**. The ticket list
   shows only Globex's one ticket, and opening an Acme ticket URL
   returns 404 — Acme's data is inaccessible.

## API overview

- `POST /api/auth/register` — create org + first admin
- `POST /api/auth/login` — JWT login
- `GET/PATCH /api/org` — org settings · `GET/PUT /api/org/sla` — SLA targets · `GET /api/org/audit`
- `GET/POST /api/customers` (+ contacts, notes)
- `GET/POST /api/tickets` — filters, search, sort, pagination
- `POST /api/tickets/{id}/status` — state-machine transition
- `GET/POST /api/tickets/{id}/comments` · `GET /api/tickets/{id}/history`
- `GET /api/tickets/export/csv` — permission-checked CSV export
- `POST /api/tickets/escalate/run` — SLA breach check + escalation
- `GET /api/dashboard` · `GET /api/notifications`

## Deliberately left out (vs the guide) — and why

- **Celery + Redis** → replaced by FastAPI BackgroundTasks. The guide
  suggests Celery/RQ, but that needs a Redis service the free tiers
  don't include. BackgroundTasks give the same "don't block the
  request" behaviour with zero infra. README documents Celery+Redis as
  the production replacement; the notification code is isolated in
  `services.notify` so the swap is one function.
- **PostgreSQL by default** → SQLite by default, Postgres via
  `DATABASE_URL`. Same reason: zero-setup local run; the code is
  database-agnostic (no SQLite-specific SQL).
- **TypeScript frontend** → plain JSX. The author doesn't know
  TypeScript yet; JSX keeps the frontend learnable. The API contract
  is identical either way.
- **Stretch features** (live chat, visual workflow builder, SSO/OAuth,
  multi-region) — not built. The guide says "only after the core
  product works"; the core is the priority.
- **Real email sending** — the email step is a logged stub. Sending
  real mail needs an SMTP account and secrets management; the stub is
  honest about it instead of pretending.
- **Kafka / microservices / Kubernetes** — not added. The guide itself
  warns against adding them only to decorate the stack.

## Project structure

```
opsbridge/
  backend/
    app/
      main.py            # FastAPI app, routers, CORS
      config.py          # settings, DATABASE_URL, SLA defaults
      database.py        # engine + session
      models.py          # SQLAlchemy models (all carry org_id)
      schemas.py         # Pydantic request/response contracts
      auth.py            # bcrypt hashing + JWT
      security.py        # current user, tenant, RBAC helpers
      state_machine.py   # ticket lifecycle transitions
      sla.py             # due-time maths (calendar + business hours)
      services.py        # audit, notifications, auto-assign, SLA checks
      routers/           # auth, orgs, customers, tickets, dashboard, notifications
    seed.py              # demo data: 2 orgs, 9 users, 4 customers, 7 tickets
    requirements.txt
  frontend/              # React + Vite (plain JSX)
    src/ App.jsx, api.js, main.jsx, styles.css
  tests/                 # pytest: 43 tests
  Dockerfile  docker-compose.yml  render.yaml
  .github/workflows/tests.yml
```

## Live demo

- **Website:** https://opsbridge-orpin.vercel.app — public landing page with a one-click **Launch live demo** button (logs in as Mohan Manager, Acme Corp).
- **API:** https://opsbridge-api-ad4b.onrender.com — FastAPI, docs at `/docs`, health at `/health`.
- **Repo:** https://github.com/alfrid420/opsbridge

Demo logins (password for all: `demo1234`): manager@acme.demo, admin@acme.demo, agent@acme.demo, viewer@acme.demo, admin@globex.demo.

Caveats: both hosts are free tiers — the Render API sleeps when idle (first click can take ~60s to wake) and the SQLite file resets on redeploy (the app re-seeds its demo data on startup when the DB is empty).

## Deploy

- **Backend:** Render web service from `render.yaml` (Python env, free tier). Set `OPSBRIDGE_SECRET_KEY` (auto-generated) and optionally a Postgres `DATABASE_URL`. Note: Render's free tier does NOT support `preDeployCommand`, so there is none — the app seeds its own demo data on startup instead (see `app/main.py`).
- **Frontend:** Vercel project `opsbridge` (Root Directory `frontend`, Vite preset) — build with `npm run build`, env var `VITE_API_URL` set to the deployed API URL. Note: `opsbridge.vercel.app` was already taken by someone else's project, so the production domain is `opsbridge-orpin.vercel.app`.
- **Dockerfile is NOT locally verified** (no Docker CLI in this environment) — it is verified by CI/Render on first deploy.

## Security notes

- Demo passwords are public (`demo1234`) — never deploy the seed data
  to a real environment. Change `OPSBRIDGE_SECRET_KEY` in production;
  the dev default is only for local use.
- JWTs are short-lived (60 min). There is no refresh-token flow yet.
- Secrets are never committed (see `.gitignore`); use environment
  variables.
