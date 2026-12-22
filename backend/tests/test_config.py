"""The web backend must refuse to start on a JWT_SECRET anyone could know.

With the shipped default (a string in this public repo) -- or any key too
short to be a real one -- anybody can sign their own admin login token, so a
deployment that forgot to configure it must fail at startup, not quietly
serve. Plain-http local dev (COOKIE_SECURE=false) is exempt.
"""

from __future__ import annotations

import secrets

import pytest

import app.main as app_main
from app.core.config import DEFAULT_JWT_SECRET, MIN_JWT_SECRET_BYTES, Settings


@pytest.fixture(autouse=True)
def _hermetic_environment(monkeypatch):
    """Settings() also reads real environment variables. CI sets JWT_SECRET
    and COOKIE_SECURE=false for the rest of the suite, which would silently
    change what "nothing configured" means in the tests below."""
    for name in ("JWT_SECRET", "COOKIE_SECURE", "ENV_FILE"):
        monkeypatch.delenv(name, raising=False)


def _settings(**overrides) -> Settings:
    # _env_file=None: the developer's own backend/.env must not leak in either.
    return Settings(_env_file=None, **overrides)


def test_default_secret_is_refused_when_cookies_are_secure():
    with pytest.raises(RuntimeError, match="範本預設值"):
        _settings(jwt_secret=DEFAULT_JWT_SECRET, cookie_secure=True).check_safe_to_serve()


def test_unset_secret_is_the_default_one_so_also_refused():
    # Nothing configured at all -> the default secret, with secure cookies on by default.
    with pytest.raises(RuntimeError):
        _settings().check_safe_to_serve()


def test_too_short_secret_is_refused_and_never_echoed():
    weak = "hunter2-hunter2"  # 15 bytes
    with pytest.raises(RuntimeError) as exc:
        _settings(jwt_secret=weak, cookie_secure=True).check_safe_to_serve()
    message = str(exc.value)
    assert "15 個位元組" in message
    # It lands in a service log file: the secret itself must not be in it.
    assert weak not in message


def test_length_limit_is_measured_in_bytes_and_is_inclusive():
    just_short = "x" * (MIN_JWT_SECRET_BYTES - 1)
    exactly_enough = "x" * MIN_JWT_SECRET_BYTES
    with pytest.raises(RuntimeError):
        _settings(jwt_secret=just_short, cookie_secure=True).check_safe_to_serve()
    _settings(jwt_secret=exactly_enough, cookie_secure=True).check_safe_to_serve()

    # 11 characters but 33 bytes in UTF-8: enough key material, so accepted.
    _settings(jwt_secret="預設值密鑰預設值密鑰預", cookie_secure=True).check_safe_to_serve()


def test_a_generated_secret_is_accepted():
    _settings(jwt_secret=secrets.token_urlsafe(48), cookie_secure=True).check_safe_to_serve()


def test_plain_http_local_dev_may_keep_the_default():
    _settings(jwt_secret=DEFAULT_JWT_SECRET, cookie_secure=False).check_safe_to_serve()
    _settings(jwt_secret="short", cookie_secure=False).check_safe_to_serve()


def test_create_app_refuses_to_start_with_a_weak_secret(monkeypatch):
    weak = _settings(jwt_secret=DEFAULT_JWT_SECRET, cookie_secure=True)
    monkeypatch.setattr(app_main, "get_settings", lambda: weak)
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        app_main.create_app()


def test_create_app_starts_with_a_good_secret(monkeypatch):
    good = _settings(jwt_secret=secrets.token_urlsafe(48), cookie_secure=True)
    monkeypatch.setattr(app_main, "get_settings", lambda: good)
    assert app_main.create_app().title
