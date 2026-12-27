"""One short-lived observation per account, place and topic."""

import sqlalchemy as sa
from alembic import op

revision = "0017_place_signals"
down_revision = "0016_photo_relays"


def upgrade():
    op.create_table(
        "place_signals",
        sa.Column("place_id", sa.String(), sa.ForeignKey("places.id"), primary_key=True),
        sa.Column("topic", sa.String(), primary_key=True),
        sa.Column("author_id", sa.String(), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("state", sa.Boolean(), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revision", sa.String(), nullable=False),
        sa.Column("sample", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_place_signals_observed_at", "place_signals", ["observed_at"])


def downgrade():
    op.drop_table("place_signals")
