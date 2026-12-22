import sys
from logging.config import fileConfig
from pathlib import Path

# Put the backend on the path here rather than through PYTHONPATH: a PYTHONPATH that includes
# backend/ also makes this directory importable as a package named "alembic", which shadows the
# real one and breaks `python -m alembic`.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import app.models  # noqa: F401 - every model must be in the metadata
from alembic import context
from app.core.settings import get_settings
from app.database.base import Base
from sqlalchemy import engine_from_config, pool

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    # Offline mode has no connection, so the URL is used only to pick the dialect.
    context.configure(
        url=get_settings().migration_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    section = config.get_section(config.config_ini_section) or {}
    section["sqlalchemy.url"] = get_settings().migration_url
    connectable = engine_from_config(section, prefix="sqlalchemy.", poolclass=pool.NullPool)
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
