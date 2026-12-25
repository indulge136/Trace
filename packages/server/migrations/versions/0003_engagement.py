"""Public and audience-scoped comments, likes and fast per-record favorite totals."""

import sqlalchemy as sa
from alembic import op

revision = "0003_engagement"
down_revision = "0002_geo"


def upgrade():
    op.create_table(
        "record_likes",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("record_id", sa.String(), sa.ForeignKey("records.id"), nullable=False),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.UniqueConstraint("record_id", "user_id"),
    )
    op.create_table(
        "record_comments",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("record_id", sa.String(), sa.ForeignKey("records.id"), nullable=False),
        sa.Column("author_id", sa.String(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("body", sa.String(), nullable=False),
        sa.Column("visibility", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
    )
    op.create_index(
        "ix_record_comments_thread", "record_comments", ["record_id", "status", "created_at", "id"]
    )
    op.create_index("ix_favorites_target", "favorites", ["kind", "target_id"])


def downgrade():
    op.drop_index("ix_favorites_target", table_name="favorites")
    op.drop_table("record_comments")
    op.drop_table("record_likes")
