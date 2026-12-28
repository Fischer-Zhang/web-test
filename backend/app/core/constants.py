"""Small cross-cutting constants shared by several services/routes."""

# Login throttling (app/services/login_guard.py): lock an account out
# for LOGIN_LOCKOUT_MINUTES once it has MAX_FAILED_LOGIN_ATTEMPTS consecutive
# wrong-password attempts in a row. A correct login (or the lockout window
# simply elapsing) resets the count to 0.
MAX_FAILED_LOGIN_ATTEMPTS = 5
LOGIN_LOCKOUT_MINUTES = 15

MIN_PASSWORD_LENGTH = 8
