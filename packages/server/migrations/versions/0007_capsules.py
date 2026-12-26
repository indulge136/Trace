"""Private letters, unlocked by date or a new record."""
import sqlalchemy as sa
from alembic import op

revision = "0007_capsules"
down_revision = "0006_free_visits"


def upgrade():
    op.create_table(
        "place_capsules",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("owner_id", sa.String(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("place_id", sa.String(), sa.ForeignKey("places.id"), nullable=False),
        sa.Column("letter", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("unlock_at", sa.DateTime(timezone=True)),
        sa.Column("returned_at", sa.DateTime(timezone=True)),
        sa.Column("opened_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_capsule_owner_place", "place_capsules", ["owner_id", "place_id"])
