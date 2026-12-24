import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

BACKEND_ROOT = Path(__file__).resolve().parents[1]

MIGRATION_SCRIPT = """
import os
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

backend = Path(os.environ["BACKEND_ROOT"])
db_url = os.environ["MIGRATION_DB_URL"]
config = Config(str(backend / "alembic.ini"))
config.set_main_option("script_location", str(backend / "alembic"))
config.set_main_option("sqlalchemy.url", db_url)

command.upgrade(config, "0001_base_schema")
engine = create_engine(db_url)
with engine.begin() as connection:
    connection.execute(text("INSERT INTO services (name, hostname, process_name, status) VALUES ('legacy-svc', 'legacy-host', NULL, 'healthy')"))
    connection.execute(text("INSERT INTO metrics (service_name, cpu, memory) VALUES ('legacy-svc', 10, 20)"))
    connection.execute(text("INSERT INTO logs (service_name, hostname, level, message) VALUES ('legacy-svc', 'legacy-host', 'info', 'legacy log')"))
    connection.execute(text("INSERT INTO incidents (service_id, service_name, title, severity, status) VALUES (1, 'legacy-svc', 'legacy incident', 'warning', 'open')"))
    connection.execute(text("INSERT INTO analysis_reports (service_name, hostname, risk_level, risk_score, summary, recommendation) VALUES ('legacy-svc', 'legacy-host', 'healthy', 10, 'legacy summary', 'r')"))

command.upgrade(config, "head")
with engine.connect() as connection:
    version = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    assert version == "0012_tokens_tags_push_adaptive", version
    for table in ("services", "metrics", "logs", "incidents", "analysis_reports"):
        count = connection.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar_one()
        assert count == 1, (table, count)
        row = connection.execute(text(f"SELECT user_id, org_id, machine_id FROM {table} LIMIT 1")).first()
        assert row[0] is not None and row[1] is not None and row[2] is not None, (table, row)
    org_id = connection.execute(text("SELECT org_id FROM services LIMIT 1")).scalar_one()
    assert org_id == "org_legacy", org_id
    owners = connection.execute(text("SELECT user_id FROM organization_members WHERE org_id = 'org_legacy' AND role = 'owner'")).fetchall()
    creator = connection.execute(text("SELECT created_by_user_id FROM machines WHERE org_id = 'org_legacy'")).scalar_one()
    assert [row[0] for row in owners] == [creator], owners
engine.dispose()
print("MIGRATION_OK")
"""


def _run_seeded_migration(db_url: str):
    env = os.environ.copy()
    env["BACKEND_ROOT"] = str(BACKEND_ROOT)
    env["MIGRATION_DB_URL"] = db_url
    result = subprocess.run(
        [sys.executable, "-c", MIGRATION_SCRIPT],
        cwd=str(BACKEND_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr + result.stdout
    assert "MIGRATION_OK" in result.stdout


def test_seeded_0001_to_head_on_sqlite(tmp_path):
    db_path = (tmp_path / "migration.sqlite").as_posix()
    _run_seeded_migration(f"sqlite:///{db_path}")


def test_seeded_0001_to_head_on_postgres_when_configured():
    test_url = os.environ.get("TEST_DATABASE_URL", "")
    if not test_url.startswith("postgresql"):
        pytest.skip("TEST_DATABASE_URL is not PostgreSQL")
    url = make_url(test_url)
    database_name = "sentinel_migration_test"
    maintenance_engine = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        with maintenance_engine.connect() as connection:
            connection.execute(text(f"DROP DATABASE IF EXISTS {database_name}"))
            connection.execute(text(f"CREATE DATABASE {database_name}"))
        migration_url = url.set(database=database_name).render_as_string(hide_password=False)
        _run_seeded_migration(migration_url)
    finally:
        with maintenance_engine.connect() as connection:
            connection.execute(text(f"DROP DATABASE IF EXISTS {database_name}"))
        maintenance_engine.dispose()
