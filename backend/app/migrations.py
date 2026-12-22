from pathlib import Path

from .database import engine

BACKEND_ROOT = Path(__file__).resolve().parents[1]


def upgrade_database() -> None:
    from alembic import command
    from alembic.config import Config

    config = Config(str(BACKEND_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    # ConfigParser treats % as special, and URL-encoded passwords contain it.
    url = engine.url.render_as_string(hide_password=False).replace("%", "%%")
    config.set_main_option("sqlalchemy.url", url)
    command.upgrade(config, "head")


if __name__ == "__main__":
    upgrade_database()
    print("Database is up to date.")
