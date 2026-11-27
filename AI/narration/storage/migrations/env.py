"""Use the startup connection or resolve the configured sidecar for CLI migrations."""
from alembic import context
from sqlalchemy import create_engine, pool
import psycopg


def run(connection):
    context.configure(connection=connection)
    with context.begin_transaction():
        context.run_migrations()


connection = context.config.attributes.get('connection')
if connection is not None:
    run(connection)
else:
    from app_config import AppConfig
    url = AppConfig().resolved_database_url
    if not url:
        raise ValueError('AI_DATABASE_PASSWORD or AI_DATABASE_URL is required for migrations')
    engine = create_engine('postgresql+psycopg://', poolclass=pool.NullPool,
                           creator=lambda: psycopg.connect(url))
    try:
        with engine.connect() as connection:
            run(connection)
    finally:
        engine.dispose()
