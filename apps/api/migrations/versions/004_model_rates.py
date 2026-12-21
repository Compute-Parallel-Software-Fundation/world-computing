import sqlalchemy as sa
from alembic import op

revision = "004"
down_revision = "003"


def upgrade() -> None:
    op.add_column("generations", sa.Column("model_digest", sa.String(64)))
    op.add_column("generations", sa.Column("model_device", sa.String(64)))


def downgrade() -> None:
    op.drop_column("generations", "model_device")
    op.drop_column("generations", "model_digest")
