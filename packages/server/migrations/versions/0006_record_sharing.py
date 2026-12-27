"""Optional timed sharing, private stop duration and image replies."""

import sqlalchemy as sa
from alembic import op

revision = "0006_record_sharing"
down_revision = "0005_atlas"


def upgrade():
    op.add_column("records", sa.Column("share_duration", sa.String))
    op.add_column("records", sa.Column("expires_at", sa.DateTime(timezone=True)))
    op.add_column("records", sa.Column("shared_at", sa.DateTime(timezone=True)))
    op.add_column("records", sa.Column("duration_minutes", sa.Integer))
    op.add_column("record_comments", sa.Column("media_ids", sa.JSON, nullable=False, server_default="[]"))


def downgrade():
    # Previous versions have no expiry check. Never make a timed post permanent on rollback.
    op.execute("UPDATE records SET visibility='private', display_location_id=NULL WHERE expires_at IS NOT NULL")
    op.drop_column("record_comments", "media_ids")
    op.drop_column("records", "duration_minutes")
    op.drop_column("records", "shared_at")
    op.drop_column("records", "expires_at")
    op.drop_column("records", "share_duration")
