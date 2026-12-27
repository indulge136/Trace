"""Attach a private meal invitation to a chat message."""

import sqlalchemy as sa
from alembic import op

revision = "0012_meal_plans"
down_revision = "0011_life_love"


def upgrade():
    op.create_table(
        "meal_plans",
        sa.Column("id", sa.String(), sa.ForeignKey("messages.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("meal_type", sa.String(), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("venue", sa.String(), nullable=False),
        sa.Column("place_id", sa.String(), sa.ForeignKey("places.id", ondelete="SET NULL")),
        sa.Column("note", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
    )


def downgrade():
    op.drop_table("meal_plans")
