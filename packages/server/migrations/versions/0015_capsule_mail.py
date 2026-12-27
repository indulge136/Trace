"""Deliver a place letter to a friend without exposing read or visit receipts."""

import sqlalchemy as sa
from alembic import op

revision = "0015_capsule_mail"
down_revision = "0014_visit_thanks"


def upgrade():
    with op.batch_alter_table("place_capsules") as batch:
        batch.add_column(sa.Column("sender_id", sa.String()))
        batch.add_column(sa.Column("accepted_at", sa.DateTime(timezone=True)))
        batch.add_column(sa.Column("dismissed_at", sa.DateTime(timezone=True)))
        batch.add_column(sa.Column("expires_at", sa.DateTime(timezone=True)))
        batch.create_foreign_key("fk_capsule_sender", "users", ["sender_id"], ["id"])
        batch.create_index("ix_place_capsules_sender_id", ["sender_id"])
        batch.create_index("ix_place_capsules_expires_at", ["expires_at"])


def downgrade():
    # A legacy client must never interpret mail as an unrestricted personal capsule.
    op.execute("DELETE FROM notifications WHERE kind = 'capsule'")
    op.execute("DELETE FROM place_capsules WHERE sender_id IS NOT NULL")
    with op.batch_alter_table("place_capsules") as batch:
        batch.drop_index("ix_place_capsules_expires_at")
        batch.drop_index("ix_place_capsules_sender_id")
        batch.drop_constraint("fk_capsule_sender", type_="foreignkey")
        for column in ("expires_at", "dismissed_at", "accepted_at", "sender_id"):
            batch.drop_column(column)
