"""End-to-end CLI test against a real SQLite database."""

import sqlite3

import pytest
from typer.testing import CliRunner

from clandestino.clandestino import app

runner = CliRunner()


@pytest.fixture()
def sqlite_project(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    db_path = tmp_path / "clandestino.db"
    monkeypatch.setenv("CLANDESTINO_MIGRATION_REPO", "SQLITE")
    monkeypatch.setenv("CLANDESTINO_SQLITE_DB_PATH", str(db_path))
    return tmp_path, db_path


def _applied(db_path) -> list[str]:
    con = sqlite3.connect(db_path)
    try:
        rows = con.execute("SELECT migration_name FROM clandestino").fetchall()
    finally:
        con.close()
    return [r[0] for r in rows]


def test_backends_command_lists_sqlite():
    result = runner.invoke(app, ["backends"])
    assert result.exit_code == 0
    assert "sqlite" in result.stdout


def test_home_screen_runs_without_backend(tmp_path, monkeypatch):
    # No command, no backend configured: the home screen must still exit 0
    # and must not require a database connection.
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("CLANDESTINO_MIGRATION_REPO", raising=False)
    result = runner.invoke(app, [])
    assert result.exit_code == 0, result.stdout
    assert "clandestino" in result.stdout
    assert "not set" in result.stdout
    assert "migrate" in result.stdout


def test_create_migrate_list_rollback(sqlite_project):
    tmp_path, db_path = sqlite_project

    # create
    result = runner.invoke(app, ["create", "init", "--type", "sqlite"])
    assert result.exit_code == 0, result.stdout
    created = list((tmp_path / "migrations").glob("migration_*_init.py"))
    assert len(created) == 1
    migration_name = created[0].stem

    # list
    result = runner.invoke(app, ["list"])
    assert result.exit_code == 0
    assert migration_name in result.stdout

    # migrate -> recorded in control table
    result = runner.invoke(app, ["migrate"])
    assert result.exit_code == 0, result.stdout
    assert _applied(db_path) == [migration_name]

    # migrate again -> idempotent (still a single row)
    result = runner.invoke(app, ["migrate"])
    assert result.exit_code == 0
    assert _applied(db_path) == [migration_name]

    # status -> shows applied
    result = runner.invoke(app, ["status"])
    assert result.exit_code == 0, result.stdout
    assert f"{migration_name} (applied)" in result.stdout

    # rollback --yes -> row removed
    result = runner.invoke(app, ["rollback", "--yes"])
    assert result.exit_code == 0, result.stdout
    assert _applied(db_path) == []

    # status -> now pending again
    result = runner.invoke(app, ["status"])
    assert result.exit_code == 0, result.stdout
    assert f"{migration_name} (pending)" in result.stdout


async def test_default_migration_lock_is_noop():
    from clandestino_sqlite.repository import SQLiteMigrateRepository

    # The default (non-Postgres) lock is a harmless no-op.
    assert await SQLiteMigrateRepository.acquire_migration_lock() is None
    assert await SQLiteMigrateRepository.release_migration_lock() is None


_NOOP_MIGRATION = """
from clandestino_interfaces import AbstractMigration


class Migration(AbstractMigration):
    async def up(self) -> None: ...
    async def down(self) -> None: ...
"""


def _write_migration(tmp_path, stem: str) -> None:
    migrations = tmp_path / "migrations"
    migrations.mkdir(exist_ok=True)
    (migrations / f"{stem}.py").write_text(_NOOP_MIGRATION)


def test_checksum_drift_detected_in_status(sqlite_project):
    tmp_path, _db_path = sqlite_project
    stem = "migration_2026_01_01_00_00_01_drift"
    _write_migration(tmp_path, stem)

    result = runner.invoke(app, ["migrate"])
    assert result.exit_code == 0, result.stdout

    # intact -> applied, no drift warning
    result = runner.invoke(app, ["status"])
    assert "CHANGED" not in result.stdout
    assert f"{stem}" in result.stdout

    # edit the already-applied migration file -> drift
    mig = tmp_path / "migrations" / f"{stem}.py"
    mig.write_text(mig.read_text() + "\n# edited after apply\n")
    result = runner.invoke(app, ["status"])
    assert result.exit_code == 0, result.stdout
    assert "CHANGED" in result.stdout


_FAILING_MIGRATION = """
from clandestino_interfaces import AbstractMigration
from clandestino_sqlite.infra import SQLiteInfra


class Migration(AbstractMigration):
    async def up(self) -> None:
        async with SQLiteInfra.get_cursor() as cursor:
            cursor.execute("CREATE TABLE widgets (id INTEGER)")
        raise RuntimeError("boom")

    async def down(self) -> None: ...
"""


def _table_exists(db_path, name: str) -> bool:
    con = sqlite3.connect(db_path)
    try:
        row = con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name=?", [name]
        ).fetchone()
    finally:
        con.close()
    return row is not None


def test_failed_migration_rolls_back_atomically(sqlite_project):
    tmp_path, db_path = sqlite_project
    stem = "migration_2026_01_01_00_00_01_boom"
    (tmp_path / "migrations").mkdir(exist_ok=True)
    (tmp_path / "migrations" / f"{stem}.py").write_text(_FAILING_MIGRATION)

    result = runner.invoke(app, ["migrate"])
    assert result.exit_code != 0  # the migration raised

    # Transaction rolled back: neither the table the migration created nor a
    # control-table record for it survive.
    assert not _table_exists(db_path, "widgets")
    assert _applied(db_path) == []


def test_batch_grouping_and_rollback_batch(sqlite_project):
    tmp_path, db_path = sqlite_project
    first = "migration_2026_01_01_00_00_01_a"
    second = "migration_2026_01_01_00_00_02_b"
    third = "migration_2026_01_01_00_00_03_c"

    # Batch 1: apply first two together
    _write_migration(tmp_path, first)
    _write_migration(tmp_path, second)
    assert runner.invoke(app, ["migrate"]).exit_code == 0

    # Batch 2: a later migration applied in its own run
    _write_migration(tmp_path, third)
    assert runner.invoke(app, ["migrate"]).exit_code == 0
    assert _applied(db_path) == [first, second, third]

    # rollback --batch undoes only the last batch (just `third`)
    result = runner.invoke(app, ["rollback", "--batch", "--yes"])
    assert result.exit_code == 0, result.stdout
    assert _applied(db_path) == [first, second]

    # next --batch undoes the first batch (both a and b)
    result = runner.invoke(app, ["rollback", "--batch", "--yes"])
    assert result.exit_code == 0, result.stdout
    assert _applied(db_path) == []


def test_step_migrate_and_rollback(sqlite_project):
    tmp_path, db_path = sqlite_project
    first = "migration_2026_01_01_00_00_01_first"
    second = "migration_2026_01_01_00_00_02_second"
    _write_migration(tmp_path, first)
    _write_migration(tmp_path, second)

    # migrate --step 1 -> only the first (sorted) migration applies
    result = runner.invoke(app, ["migrate", "--step", "1"])
    assert result.exit_code == 0, result.stdout
    assert _applied(db_path) == [first]

    # migrate (rest) -> both applied, in order
    result = runner.invoke(app, ["migrate"])
    assert result.exit_code == 0, result.stdout
    assert _applied(db_path) == [first, second]

    # rollback --step 1 -> removes the most recently applied (second)
    result = runner.invoke(app, ["rollback", "--step", "1", "--yes"])
    assert result.exit_code == 0, result.stdout
    assert _applied(db_path) == [first]

    # rollback --step 5 -> removes the remaining
    result = runner.invoke(app, ["rollback", "--step", "5", "--yes"])
    assert result.exit_code == 0, result.stdout
    assert _applied(db_path) == []
