"""Add indexed geography while retaining the public latitude/longitude contract."""
from pathlib import Path
from alembic import op

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade():
    for statement in Path(__file__).with_suffix('.sql').read_text(encoding='utf-8').split(';'):
        if statement.strip():
            op.execute(statement)


def downgrade():
    op.execute('DROP INDEX facts_place_embedding_scope')
    op.execute('DROP INDEX facts_area_embedding_scope')
    op.execute('DROP INDEX places_location_gist')
    op.execute('ALTER TABLE places DROP COLUMN location')
