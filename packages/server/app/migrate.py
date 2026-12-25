"""Run versioned database migrations on the configured application database."""

from pathlib import Path

from alembic import command
from alembic.config import Config

from app.core import DATA_DIR


def upgrade():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    config = Config()
    config.set_main_option("script_location", str(Path(__file__).resolve().parents[1] / "migrations"))
    command.upgrade(config, "head")


if __name__ == "__main__":
    upgrade()
