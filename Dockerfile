# OpsBridge backend — FastAPI
# NOTE: this Dockerfile has NOT been built locally (no Docker CLI in this
# environment). It is verified by CI / Render on first deploy.
FROM python:3.12-slim

WORKDIR /app

# System deps: none needed beyond the stdlib for SQLite. (Postgres users:
# the DATABASE_URL switch needs no extra system package — SQLAlchemy uses
# psycopg, see requirements note in README.)
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ ./backend/

ENV PYTHONPATH=/app/backend
ENV PORT=8000

EXPOSE 8000

# Run migrations-free startup (tables are created on app startup) then serve.
CMD ["sh", "-c", "python backend/seed.py; uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --app-dir backend"]
