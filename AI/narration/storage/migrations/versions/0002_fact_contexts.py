"""Store prepared narration context directly on canonical facts."""
from pathlib import Path
from alembic import op

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None

def upgrade():
    path=Path(__file__).with_suffix('.sql')
    op.execute(path.read_text(encoding='utf-8'))

def downgrade():
    op.execute('ALTER TABLE facts DROP COLUMN contexts')
