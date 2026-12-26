"""Allow one private thank-you on a completed visit."""

import sqlalchemy as sa
from alembic import op

revision = "0014_visit_thanks"
down_revision = "0013_atlas_duets"


def upgrade():
    op.add_column("visit_tasks", sa.Column("thanks_body", sa.String()))
    op.add_column("visit_tasks", sa.Column("thanked_at", sa.DateTime(timezone=True)))


def downgrade():
    op.drop_column("visit_tasks", "thanked_at")
    op.drop_column("visit_tasks", "thanks_body")
