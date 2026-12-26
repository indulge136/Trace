"""Per-person, per-atlas record selections."""
import sqlalchemy as sa
from alembic import op

revision = "0007_overlap"
down_revision = "0006_free_visits"


def upgrade():
    op.create_table(
        "atlas_overlap_grants",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("atlas_id", sa.String(), sa.ForeignKey("atlases.id"), nullable=False),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("choices", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.UniqueConstraint("atlas_id", "user_id"),
    )
