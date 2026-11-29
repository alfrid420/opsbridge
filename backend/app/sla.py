"""SLA due-time maths.

Two modes:
- calendar: due time = created_at + N minutes, plain wall-clock.
- business hours: due time counts only minutes inside the organisation's
  business window (configurable days + start/end hour, in the org's
  timezone). Weekends and out-of-hours minutes do not count.

All datetimes stored in the DB are UTC. Business-hours maths converts to
the org timezone, walks forward in business time, and converts back.
"""
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from . import config


def _ensure_utc(dt):
    """SQLite stores datetimes without timezone info, so values read back
    from the DB are naive. Treat every naive datetime as UTC."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _org_tz(org):
    try:
        return ZoneInfo(org.timezone or "UTC")
    except Exception:
        return timezone.utc


def _business_days(org):
    """ISO weekday numbers (1=Mon..7=Sun) the org works."""
    try:
        days = {int(d) for d in (org.business_days or "1,2,3,4,5").split(",")}
        return days or {1, 2, 3, 4, 5}
    except ValueError:
        return {1, 2, 3, 4, 5}


def _is_business_moment(local_dt, org):
    """True if this local datetime falls inside business hours."""
    if local_dt.isoweekday() not in _business_days(org):
        return False
    start = time(org.business_start_hour, 0)
    end = time(org.business_end_hour, 0)
    return start <= local_dt.time() < end


def add_business_minutes(start_utc: datetime, minutes: int, org) -> datetime:
    """Add N business minutes to a UTC datetime, skipping non-business time.

    Simple and correct: step forward minute by minute inside business
    hours. For SLA targets of hours-to-days this is fast enough (a few
    thousand steps at most) and easy to explain in an interview.
    """
    tz = _org_tz(org)
    current = _ensure_utc(start_utc).astimezone(tz)
    remaining = minutes
    while remaining > 0:
        if _is_business_moment(current, org):
            remaining -= 1
        current += timedelta(minutes=1)
    # `current` is now exactly N business minutes after `start_utc`.
    return current.astimezone(timezone.utc)


def compute_due_times(created_at: datetime, priority: str, org, db) -> tuple:
    """Return (response_due_at, resolution_due_at) for a new ticket.

    Reads the org's SLA policy for the priority (falls back to the
    defaults in config.py), then applies calendar or business-hours
    maths depending on the org setting.
    """
    from .models import SLAPolicy

    policy = (
        db.query(SLAPolicy)
        .filter(SLAPolicy.org_id == org.id, SLAPolicy.priority == priority)
        .first()
    )
    if policy:
        response_min, resolution_min = policy.response_minutes, policy.resolution_minutes
    else:
        defaults = config.DEFAULT_SLA_MINUTES.get(priority, config.DEFAULT_SLA_MINUTES["medium"])
        response_min, resolution_min = defaults["response"], defaults["resolution"]

    if org.sla_use_business_hours:
        response_due = add_business_minutes(_ensure_utc(created_at), response_min, org)
        resolution_due = add_business_minutes(_ensure_utc(created_at), resolution_min, org)
    else:
        created_utc = _ensure_utc(created_at)
        response_due = created_utc + timedelta(minutes=response_min)
        resolution_due = created_utc + timedelta(minutes=resolution_min)
    return response_due, resolution_due


def sla_status(ticket, now: datetime) -> str:
    """ok | warning | breached for a ticket at `now`.

    Warning threshold: 80% of the response window has passed without a
    first response, or 80% of the resolution window has passed while the
    ticket is still open. Breached: a due time has passed.
    """
    if ticket.status in ("resolved", "closed"):
        return "ok"
    now = _ensure_utc(now)
    created_at = _ensure_utc(ticket.created_at)
    response_due = _ensure_utc(ticket.response_due_at)
    resolution_due = _ensure_utc(ticket.resolution_due_at)
    first_response = _ensure_utc(ticket.first_response_at)
    if resolution_due and now > resolution_due:
        return "breached"
    if response_due and first_response is None and now > response_due:
        return "breached"
    # Warning: 80% of the window elapsed.
    if response_due and first_response is None:
        window = (response_due - created_at).total_seconds()
        elapsed = (now - created_at).total_seconds()
        if window > 0 and elapsed / window >= 0.8:
            return "warning"
    if resolution_due:
        window = (resolution_due - created_at).total_seconds()
        elapsed = (now - created_at).total_seconds()
        if window > 0 and elapsed / window >= 0.8:
            return "warning"
    return "ok"
