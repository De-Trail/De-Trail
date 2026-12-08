"""Create the knowledge store and vector extension."""
from pathlib import Path
from alembic import op

revision = '0001'
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    schema = Path(__file__).with_suffix('.sql')
    for statement in schema.read_text(encoding='utf-8').split(';'):
        if statement.strip():
            op.execute(statement)

def downgrade():
    for table in ('observation_sources', 'fact_observations', 'fact_tags', 'fact_sources',
                  'facts', 'source_versions', 'sources', 'places', 'areas'):
        op.execute(f'DROP TABLE {table}')
