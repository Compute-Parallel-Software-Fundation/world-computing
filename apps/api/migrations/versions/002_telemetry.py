import sqlalchemy as sa
from alembic import op

revision = "002"
down_revision = "001"


def upgrade() -> None:
    op.add_column("nodes", sa.Column("telemetry", sa.JSON()))


def downgrade() -> None:
    op.drop_column("nodes", "telemetry")
