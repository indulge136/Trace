"""Private two-person travel albums."""

import sqlalchemy as sa
from alembic import op

revision = "0005_atlas"
down_revision = "0004_visits"


def table(name, *columns):
    op.create_table(
        name,
        sa.Column("id", sa.String, primary_key=True),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        *columns,
    )


def ref(name, target, **options):
    return sa.Column(
        name,
        sa.String,
        sa.ForeignKey(target + ".id"),
        nullable=options.pop("nullable", False),
        **options,
    )


def required(name, kind=sa.String):
    return sa.Column(name, kind, nullable=False)


def upgrade():
    table(
        "atlases",
        ref("sender_id", "users", index=True),
        ref("recipient_id", "users", index=True),
        sa.Column("pair_key", sa.String, unique=True),
        required("status"),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("sender_id <> recipient_id"),
    )
    table(
        "atlas_places",
        ref("atlas_id", "atlases", index=True),
        ref("public_id", "places", nullable=True),
        required("name"),
        required("city"),
        sa.Column("lat", sa.Float),
        sa.Column("lon", sa.Float),
        sa.UniqueConstraint("atlas_id", "public_id"),
    )
    table(
        "atlas_interests",
        ref("place_id", "atlas_places"),
        ref("user_id", "users"),
        sa.UniqueConstraint("place_id", "user_id"),
    )
    table(
        "atlas_trips",
        ref("atlas_id", "atlases", index=True),
        required("title"),
        required("start", sa.Date),
        required("end", sa.Date),
        required("finished", sa.Boolean),
        sa.Column("cover", sa.String),
    )
    table(
        "atlas_plans",
        ref("trip_id", "atlas_trips", index=True),
        ref("place_id", "atlas_places"),
        required("day", sa.Date),
        required("position", sa.Integer),
        required("status"),
        required("decision"),
        required("reason"),
        sa.Column("alternative_id", sa.String),
        ref("source_id", "atlas_plans", nullable=True, unique=True),
    )
    table(
        "atlas_stops",
        ref("trip_id", "atlas_trips", index=True),
        ref("place_id", "atlas_places"),
        ref("plan_id", "atlas_plans", nullable=True, unique=True),
        required("at", sa.DateTime(timezone=True)),
        required("timezone"),
        required("day", sa.Date),
    )
    table(
        "atlas_contributions",
        ref("stop_id", "atlas_stops"),
        ref("author_id", "users", index=True),
        required("photos", sa.JSON),
        sa.Column("pick", sa.String),
        required("caption"),
        sa.UniqueConstraint("stop_id", "author_id"),
    )


def downgrade():
    for name in (
        "atlas_contributions",
        "atlas_stops",
        "atlas_plans",
        "atlas_trips",
        "atlas_interests",
        "atlas_places",
        "atlases",
    ):
        op.drop_table(name)
