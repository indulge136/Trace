"""Keep shared moments in an atlas for the lifetime of their share grant."""

import sqlalchemy as sa
from alembic import op

revision = "0007_atlas_moments"
down_revision = "0006_record_sharing"


def upgrade():
    op.create_table(
        "atlas_moments",
        sa.Column("atlas_id", sa.String, sa.ForeignKey("atlases.id"), primary_key=True),
        sa.Column(
            "recipient_id", sa.String,
            sa.ForeignKey("record_recipients.id", ondelete="CASCADE"),
            primary_key=True, index=True,
        ),
    )


def downgrade():
    op.drop_table("atlas_moments")
