"""Declarative base for tables that already exist in param_store and are
owned by the existing Excel/VBA system (see db/business-rules.md).

This is a *separate* base from app/db/base.py's Base on purpose: Alembic's
target_metadata (alembic/env.py) only ever points at the other Base, so
nothing mapped against LegacyBase can ever be altered or dropped by a
migration. Excel keeps writing to these same tables in parallel with this
app, so their DDL is out of scope for this project entirely.
"""
from sqlalchemy.orm import DeclarativeBase


class LegacyBase(DeclarativeBase):
    pass
