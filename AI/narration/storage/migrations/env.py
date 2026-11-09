import os
from alembic import context
from sqlalchemy import create_engine, pool

from app_config import AppConfig
url = AppConfig().ai_database_url
if not url:
    raise ValueError('AI_DATABASE_URL is required for migrations')
url = url.replace('postgresql://', 'postgresql+psycopg://', 1).replace('postgres://', 'postgresql+psycopg://', 1)
engine = create_engine(url, poolclass=pool.NullPool)
with engine.connect() as connection:
    context.configure(connection=connection)
    with context.begin_transaction():
        context.run_migrations()
