"""Opt-in photo relays link independent public records at one place."""

import sqlalchemy as sa
from alembic import op

revision = "0016_photo_relays"
down_revision = "0015_capsule_mail"


def upgrade():
    op.create_table(
        "photo_relays",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("source_id", sa.String(), sa.ForeignKey("records.id"), nullable=False, unique=True),
        sa.Column("prompt", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
    )
    op.create_table(
        "relay_frames",
        sa.Column("record_id", sa.String(), sa.ForeignKey("records.id"), primary_key=True),
        sa.Column("relay_id", sa.String(), sa.ForeignKey("photo_relays.id", ondelete="CASCADE"), nullable=False),
    )
    op.create_index("ix_relay_frames_relay_id", "relay_frames", ["relay_id"])


def downgrade():
    op.execute("DELETE FROM notifications WHERE kind = 'relay'")
    op.drop_table("relay_frames")
    op.drop_table("photo_relays")
