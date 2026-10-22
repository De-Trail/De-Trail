from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("routes", sa.Column("distance_km", sa.Float(), nullable=True))

    op.execute(
        """
        UPDATE routes
        SET distance_km = ROUND((distance_m / 1000.0)::numeric, 2)
        WHERE distance_m IS NOT NULL
        """
    )

    op.execute("UPDATE routes SET distance_km = 0 WHERE distance_km IS NULL")
    op.alter_column("routes", "distance_km", nullable=False)


def downgrade() -> None:
    op.drop_column("routes", "distance_km")
