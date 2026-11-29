"""Unit tests: the ticket state machine."""
import pytest

from app.state_machine import (
    InvalidTransitionError,
    can_transition,
    validate_transition,
)


def test_open_can_go_to_in_progress():
    assert can_transition("open", "in_progress") is True


def test_open_can_go_to_waiting_resolved_closed():
    assert can_transition("open", "waiting_customer") is True
    assert can_transition("open", "resolved") is True
    assert can_transition("open", "closed") is True


def test_in_progress_cannot_go_back_to_open():
    assert can_transition("in_progress", "open") is False


def test_resolved_can_reopen_or_close():
    assert can_transition("resolved", "open") is True
    assert can_transition("resolved", "closed") is True
    assert can_transition("resolved", "in_progress") is False


def test_closed_can_only_reopen():
    assert can_transition("closed", "open") is True
    assert can_transition("closed", "resolved") is False
    assert can_transition("closed", "in_progress") is False


def test_waiting_customer_flow():
    assert can_transition("waiting_customer", "in_progress") is True
    assert can_transition("waiting_customer", "resolved") is True
    assert can_transition("waiting_customer", "open") is False


def test_same_status_is_invalid():
    with pytest.raises(InvalidTransitionError, match="already"):
        validate_transition("open", "open")


def test_invalid_transition_message_names_allowed_states():
    with pytest.raises(InvalidTransitionError) as exc:
        validate_transition("closed", "resolved")
    assert "closed" in str(exc.value)
    assert "resolved" in str(exc.value)
    assert "open" in str(exc.value)  # the allowed next state is named


def test_validate_accepts_legal_move():
    validate_transition("open", "in_progress")  # must not raise
