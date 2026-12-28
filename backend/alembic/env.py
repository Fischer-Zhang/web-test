from __future__ import annotations

import sys
from logging.config import fileConfig
from pathlib import Path

from sqlalchemy import engine_from_config, pool

from alembic import context

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import app.models  # noqa: E402,F401  (populates Base.metadata as a side effect)
from app.core.config import get_settings  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.features import import_models  # noqa: E402

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

settings = get_settings()
config.set_main_option("sqlalchemy.url", settings.database_url)

# IMPORTANT: only app.db.base.Base (the small set of app_-prefixed tables) is
# ever in scope here. Legacy param_store tables (LegacyBase in
# app/features/param_console) are deliberately on a *different* declarative
# base that this file never uses, so autogenerate can never propose altering
# or dropping a table the Excel/VBA system owns.
import_models()
target_metadata = Base.metadata

APP_TABLE_PREFIX = "app_"


def include_object(object, name, type_, reflected, compare_to) -> bool:
    """Belt-and-braces on top of target_metadata already excluding legacy
    models: without this, `alembic revision --autogenerate` compares
    target_metadata against *every* table actually present in param_store
    and -- because the ~17 Excel-owned tables aren't in target_metadata --
    proposes DROPping every single one of them. (This happened on the very
    first autogenerate run while building this migration setup; the
    generated file was deleted before it was ever applied. Do not remove
    this filter.)

    Only objects belonging to an ``app_``-prefixed table are ever visible to
    autogenerate; everything else -- table, column, index or constraint --
    is invisible in both directions (never proposed for creation *or*
    removal), no matter what exists in the live database.
    """
    table = name if type_ == "table" else getattr(object, "table", None)
    table_name = table if isinstance(table, str) else getattr(table, "name", None)
    return bool(table_name) and table_name.startswith(APP_TABLE_PREFIX)


def run_migrations_offline() -> None:
    context.configure(
        url=settings.database_url,
        target_metadata=target_metadata,
        include_object=include_object,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection, target_metadata=target_metadata, include_object=include_object
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
