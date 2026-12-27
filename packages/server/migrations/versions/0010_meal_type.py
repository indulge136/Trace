"""Give meal invitations their own board and preserve legacy posts and conversations."""

import sqlalchemy as sa
from alembic import op

revision = "0010_meal_type"
down_revision = "0009_record_voice"


def upgrade():
    op.add_column("mate_posts", sa.Column("meal_type", sa.String(16)))
    posts = sa.table(
        "mate_posts", sa.column("id", sa.String), sa.column("mode", sa.String),
        sa.column("topics", sa.JSON), sa.column("meal_type", sa.String),
    )
    db = op.get_bind()
    # Only import explicitly tagged, in-person meal invitations. A mention of
    # dinner in a running group's description is not an invitation to dinner.
    rows = db.execute(sa.select(posts.c.id, posts.c.topics).where(posts.c.mode == "offline"))
    for key, topics in rows:
        names = {t["name"] for t in topics}
        if names.isdisjoint({"饭搭子", "约饭"}):
            continue
        meal = next((n for n in ("早餐", "午餐", "下午茶", "晚餐", "夜宵") if n in names), "不限餐次")
        db.execute(posts.update().where(posts.c.id == key).values(meal_type=meal))


def downgrade():
    op.drop_column("mate_posts", "meal_type")
