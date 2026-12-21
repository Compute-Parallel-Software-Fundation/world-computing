import sqlalchemy as sa
from alembic import op

revision = "001"
down_revision = None


def upgrade() -> None:
    op.create_table(
        "nodes",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(48), nullable=False, unique=True),
        sa.Column("gpu", sa.String(80)),
        sa.Column("vram_total_mib", sa.Integer(), nullable=False),
        sa.Column("vram_free_mib", sa.Integer()),
        sa.Column("last_seen", sa.DateTime(timezone=True)),
        sa.Column("token_hash", sa.LargeBinary(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("vram_total_mib >= 0"),
        sa.CheckConstraint("vram_free_mib BETWEEN 0 AND vram_total_mib"),
    )


def downgrade() -> None:
    op.drop_table("nodes")
