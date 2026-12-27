"""Two-person photo prompts in a shared atlas."""

import sqlalchemy as sa
from alembic import op

revision = "0013_atlas_duets"
down_revision = "0012_meal_plans"


def columns():
    return (
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
    )


def upgrade():
    op.create_table(
        "atlas_duets",
        *columns(),
        sa.Column("atlas_id", sa.String(), sa.ForeignKey("atlases.id"), nullable=False),
        sa.Column("sender_id", sa.String(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("prompt", sa.String(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("closed_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_atlas_duets_atlas_id", "atlas_duets", ["atlas_id"])
    op.create_table(
        "atlas_duet_frames",
        *columns(),
        sa.Column("duet_id", sa.String(), sa.ForeignKey("atlas_duets.id"), nullable=False),
        sa.Column("author_id", sa.String(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("photo", sa.String(), sa.ForeignKey("media_assets.id"), nullable=False, unique=True),
        sa.Column("caption", sa.String(), nullable=False),
        sa.UniqueConstraint("duet_id", "author_id"),
    )


def downgrade():
    op.drop_table("atlas_duet_frames")
    op.drop_table("atlas_duets")
