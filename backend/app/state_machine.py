"""Ticket lifecycle state machine.

The ticket status is an EXPLICIT state machine: only the transitions
listed here are allowed. Anything else is rejected with a clear error,
and every accepted transition is recorded in TicketHistory.
"""

# Allowed next states for each current state.
TRANSITIONS = {
    "open": {"in_progress", "waiting_customer", "resolved", "closed"},
    "in_progress": {"waiting_customer", "resolved", "closed"},
    "waiting_customer": {"in_progress", "resolved", "closed"},
    "resolved": {"closed", "open"},  # open = reopen
    "closed": {"open"},  # reopen
}

ALL_STATUSES = set(TRANSITIONS)
TERMINAL_STATUSES = {"closed"}


class InvalidTransitionError(ValueError):
    """Raised when a status change is not in the state machine."""


def can_transition(from_status: str, to_status: str) -> bool:
    """True if moving from `from_status` to `to_status` is allowed."""
    if from_status not in TRANSITIONS:
        return False
    return to_status in TRANSITIONS[from_status]


def validate_transition(from_status: str, to_status: str) -> None:
    """Raise InvalidTransitionError with a human-readable message."""
    if from_status == to_status:
        raise InvalidTransitionError(
            f"Ticket is already '{from_status}'."
        )
    if not can_transition(from_status, to_status):
        allowed = sorted(TRANSITIONS.get(from_status, set()))
        raise InvalidTransitionError(
            f"Cannot move a ticket from '{from_status}' to '{to_status}'. "
            f"Allowed next states from '{from_status}': {', '.join(allowed) or 'none'}."
        )
