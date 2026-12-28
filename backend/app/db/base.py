"""Declarative base for the small set of NEW tables this app owns (the
``app_`` prefix: app_users, app_refresh_tokens, ...). A function's own tables
start with ``app_`` and the name of its folder.

Alembic's migrations (see alembic/env.py) only ever look at this base's
metadata, so `alembic revision --autogenerate` can never propose touching an
existing param_store table that the Excel/VBA system also writes to.

Tables that already exist in param_store are mapped separately, against a
base of the function that reads them (LegacyBase in app/features/
param_console/legacy_base.py), which Alembic never looks at.
"""
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass
