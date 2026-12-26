"""A short voice clip can be the sole content of an everyday record."""

import sqlalchemy as sa
from alembic import op

revision = "0009_record_voice"
down_revision = "0008_voice_replies"


def upgrade():
    op.add_column("records", sa.Column("voice", sa.LargeBinary))
    op.add_column("records", sa.Column("voice_ms", sa.Integer))


def downgrade():
    op.drop_column("records", "voice_ms")
    op.drop_column("records", "voice")
