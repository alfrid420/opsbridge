"""OpsBridge settings.

DATABASE_URL defaults to a local SQLite file. Set it to a Postgres URL
(e.g. postgresql://user:pass@host:5432/opsbridge) to switch databases —
no code change needed.
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

DATABASE_URL = os.environ.get(
    "DATABASE_URL", f"sqlite:///{BASE_DIR / 'opsbridge.db'}"
)

# JWT secret — set OPSBRIDGE_SECRET_KEY in production. The dev default is
# only for local use; never ship a real deployment with it.
SECRET_KEY = os.environ.get("OPSBRIDGE_SECRET_KEY", "dev-only-secret-change-me")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60  # short-lived access tokens

# Default SLA targets (minutes) per priority. Orgs can override these.
DEFAULT_SLA_MINUTES = {
    "low": {"response": 480, "resolution": 2880},       # 8h / 2 days
    "medium": {"response": 240, "resolution": 1440},    # 4h / 1 day
    "high": {"response": 60, "resolution": 480},        # 1h / 8h
    "urgent": {"response": 30, "resolution": 240},      # 30m / 4h
}
