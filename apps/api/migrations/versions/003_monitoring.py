import sqlalchemy as sa
from alembic import op

revision = "003"
down_revision = "002"


def upgrade() -> None:
    op.create_table(
        "readings",
        sa.Column("recorded_at", sa.DateTime(timezone=True), primary_key=True),
        sa.Column("node_id", sa.Uuid(), primary_key=True),
        sa.Column("cpu_percent", sa.Float(), nullable=False),
        sa.Column("gpu_percent", sa.Integer()),
        sa.Column("power_w", sa.Float()),
    )
    op.create_table(
        "generations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False, index=True),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("distributed", sa.Boolean(), nullable=False),
        sa.Column("agents", sa.JSON(), nullable=False),
        sa.Column("latency_ms", sa.Integer()),
        sa.Column("tokens", sa.Integer()),
        sa.Column("tokens_per_second", sa.Float()),
    )


def downgrade() -> None:
    op.drop_table("generations")
    op.drop_table("readings")
