"""Apply pending migrations once per database before readers and writers open."""
import math
from pathlib import Path

from alembic import command
from alembic.config import Config
import psycopg
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool


def upgrade_database(dsn: str, *, connect_timeout_s: float = 15, lock_timeout_s: float = 10) -> None:
    root = Path(__file__).resolve().parents[2]
    config = Config(str(root / 'alembic.ini'))
    config.set_main_option('script_location', str(Path(__file__).parent / 'migrations'))
    engine = create_engine('postgresql+psycopg://', poolclass=NullPool,
        creator=lambda: psycopg.connect(dsn, connect_timeout=max(1, math.ceil(connect_timeout_s))))
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql(f'SET LOCAL lock_timeout = {max(1, math.ceil(lock_timeout_s * 1000))}')
            connection.exec_driver_sql('SELECT pg_advisory_xact_lock(612039240)')
            config.attributes['connection'] = connection
            command.upgrade(config, 'head')
    finally:
        engine.dispose()
