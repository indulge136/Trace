from alembic import context

from app.core import Base, engine
from app.main import app  # noqa: F401 - Register all module tables in the metadata.

with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
