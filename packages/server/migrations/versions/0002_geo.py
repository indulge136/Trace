"""Index WGS84 place coordinates when running with PostgreSQL."""

from alembic import op

revision = "0002_geo"
down_revision = "0001_trace"


def upgrade():
    if op.get_bind().dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
        op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
        op.execute(
            "CREATE INDEX ix_places_geo ON places USING gist ((ST_SetSRID(ST_MakePoint(lon, lat),4326)::geography)) WHERE lat IS NOT NULL AND lon IS NOT NULL"
        )
        op.execute("CREATE INDEX ix_places_name_trgm ON places USING gin (name gin_trgm_ops)")


def downgrade():
    if op.get_bind().dialect.name == "postgresql":
        op.drop_index("ix_places_name_trgm")
        op.drop_index("ix_places_geo")
