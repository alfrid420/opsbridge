"""OpsBridge API — multi-tenant business operations platform."""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .database import Base, engine
from .routers import auth, customers, dashboard, notifications, orgs, tickets

app = FastAPI(
    title="OpsBridge",
    description="Multi-tenant business operations platform: CRM, tickets, SLA, RBAC, audit.",
    version="1.0.0",
)

# CORS: the React dev server (http://localhost:5173) and the deployed
# frontend on Vercel call this API. The Vercel production domain must be
# listed here or browsers block every API call ("Failed to fetch").
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://opsbridge-orpin.vercel.app",
    ],
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(orgs.router)
app.include_router(customers.router)
app.include_router(tickets.router)
app.include_router(dashboard.router)
app.include_router(notifications.router)


@app.on_event("startup")
def create_tables():
    Base.metadata.create_all(bind=engine)
    # Demo seeding: on a fresh (empty) database, create the demo orgs/users
    # so the live demo has logins. Idempotent — seed_demo() no-ops when
    # organisations already exist. A seed failure must never block startup.
    try:
        from app.database import SessionLocal
        from app.models import Organization
        from seed import seed_demo

        db = SessionLocal()
        try:
            if db.query(Organization).count() == 0:
                seed_demo(db)
        finally:
            db.close()
    except Exception as exc:  # noqa: BLE001 - demo seeding is best-effort
        print(f"Demo seeding skipped: {exc}")


@app.get("/health")
def health():
    return {"status": "ok", "service": "opsbridge"}


@app.get("/")
def root():
    return {
        "service": "OpsBridge",
        "docs": "/docs",
        "health": "/health",
    }
