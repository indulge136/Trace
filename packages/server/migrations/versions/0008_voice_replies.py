"""Private voice replies to shared records."""

import sqlalchemy as sa
from alembic import op

revision = "0008_voice_replies"
down_revision = "0007_atlas_moments"


def upgrade():
    op.add_column("record_comments", sa.Column("voice", sa.LargeBinary))
    op.add_column("record_comments", sa.Column("voice_ms", sa.Integer))


def downgrade():
    op.drop_column("record_comments", "voice_ms")
    op.drop_column("record_comments", "voice")
