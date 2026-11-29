"""Unit tests: SLA due-time maths (calendar + business hours)."""
from datetime import datetime, timezone
from types import SimpleNamespace

from app.sla import add_business_minutes, sla_status


def _org(tz="UTC", days="1,2,3,4,5", start=9, end=18, use_bh=True):
    return SimpleNamespace(
        timezone=tz, business_days=days,
        business_start_hour=start, business_end_hour=end,
        sla_use_business_hours=use_bh,
    )


def _ticket(created, response_due, resolution_due, status="open", first_response=None):
    return SimpleNamespace(
        created_at=created, response_due_at=response_due,
        resolution_due_at=resolution_due, status=status,
        first_response_at=first_response,
    )


def test_business_minutes_inside_hours():
    # Monday 2026-11-30 10:00 UTC, business 9-18: +60 min -> 11:00.
    start = datetime(2026, 11, 30, 10, 0, tzinfo=timezone.utc)
    assert add_business_minutes(start, 60, _org()) == datetime(2026, 11, 30, 11, 0, tzinfo=timezone.utc)


def test_business_minutes_skips_night():
    # Monday 17:30, +60 business minutes: 30 min left today, then 09:00-09:30 Tue.
    start = datetime(2026, 11, 30, 17, 30, tzinfo=timezone.utc)
    assert add_business_minutes(start, 60, _org()) == datetime(2026, 12, 1, 9, 30, tzinfo=timezone.utc)


def test_business_minutes_skips_weekend():
    # Friday 2026-12-04 17:00, +120 business minutes: 60 min Fri, 60 min Mon 09:00-10:00.
    start = datetime(2026, 12, 4, 17, 0, tzinfo=timezone.utc)
    assert add_business_minutes(start, 120, _org()) == datetime(2026, 12, 7, 10, 0, tzinfo=timezone.utc)


def test_business_minutes_starting_outside_hours():
    # Saturday 12:00, +30 business minutes -> Monday 09:30.
    start = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)
    assert add_business_minutes(start, 30, _org()) == datetime(2026, 12, 7, 9, 30, tzinfo=timezone.utc)


def test_business_minutes_respects_timezone():
    # Org in Asia/Kolkata (UTC+5:30): 04:00 UTC = 09:30 IST (business).
    # +30 business minutes -> 10:00 IST = 04:30 UTC.
    start = datetime(2026, 11, 30, 4, 0, tzinfo=timezone.utc)
    assert add_business_minutes(start, 30, _org(tz="Asia/Kolkata")) == datetime(
        2026, 11, 30, 4, 30, tzinfo=timezone.utc)


def test_sla_status_ok():
    now = datetime(2026, 11, 30, 10, 0, tzinfo=timezone.utc)
    t = _ticket(now, datetime(2026, 11, 30, 11, 0, tzinfo=timezone.utc),
                datetime(2026, 11, 30, 18, 0, tzinfo=timezone.utc))
    assert sla_status(t, now) == "ok"


def test_sla_status_warning_at_80_percent():
    # Response window 10:00-11:00; at 10:48, 80% elapsed, no first response.
    t = _ticket(datetime(2026, 11, 30, 10, 0, tzinfo=timezone.utc),
                datetime(2026, 11, 30, 11, 0, tzinfo=timezone.utc),
                datetime(2026, 11, 30, 18, 0, tzinfo=timezone.utc))
    assert sla_status(t, datetime(2026, 11, 30, 10, 48, tzinfo=timezone.utc)) == "warning"


def test_sla_status_breached_after_response_due():
    t = _ticket(datetime(2026, 11, 30, 10, 0, tzinfo=timezone.utc),
                datetime(2026, 11, 30, 11, 0, tzinfo=timezone.utc),
                datetime(2026, 11, 30, 18, 0, tzinfo=timezone.utc))
    assert sla_status(t, datetime(2026, 11, 30, 11, 1, tzinfo=timezone.utc)) == "breached"


def test_sla_status_ok_when_resolved_even_if_late():
    t = _ticket(datetime(2026, 11, 30, 10, 0, tzinfo=timezone.utc),
                datetime(2026, 11, 30, 11, 0, tzinfo=timezone.utc),
                datetime(2026, 11, 30, 18, 0, tzinfo=timezone.utc),
                status="resolved")
    assert sla_status(t, datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)) == "ok"
