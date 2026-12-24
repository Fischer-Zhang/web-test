"""Counting wrong passwords. Shared by logging in and by changing one's own
password, which would otherwise be a way around the lockout for whoever sits
down at an unlocked computer (see db/business-rules.md §16.1).
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.core.constants import LOGIN_LOCKOUT_MINUTES, MAX_FAILED_LOGIN_ATTEMPTS
from app.models.app_user import AppUser


def _aware(value: datetime) -> datetime:
    """DATETIME columns come back naive (no tzinfo) via PyMySQL; the times
    the login code writes are UTC."""
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def is_locked_out(user: AppUser, now: datetime) -> bool:
    return user.locked_until is not None and _aware(user.locked_until) > now


def forget_attempts(user: AppUser) -> None:
    user.failed_login_attempts = 0
    user.locked_until = None


def count_attempt(user: AppUser, *, password_ok: bool, now: datetime) -> bool:
    """Record one attempt; True when it gets through. A locked account is
    refused even with the right password.

    The caller holds a row lock on the account, taken before the counter was
    read, and commits afterwards, whatever the answer. Without the lock a
    burst of parallel requests would all read the same count (and all see
    "not locked") before any of them wrote its increment: N guesses for the
    price of one.
    """
    if is_locked_out(user, now):
        return False
    if password_ok or user.locked_until is not None:
        # The right password, or a lockout that has run out: start counting
        # afresh instead of leaving a stale lock around.
        forget_attempts(user)
    if password_ok:
        return True
    user.failed_login_attempts += 1
    if user.failed_login_attempts >= MAX_FAILED_LOGIN_ATTEMPTS:
        user.locked_until = now + timedelta(minutes=LOGIN_LOCKOUT_MINUTES)
    return False
