"""Regression tests for the critical fixes in #13."""

import re
from pathlib import Path

import clandestino.clandestino as cdt


def _write_self_impl(migrations_dir: Path) -> None:
    migrations_dir.mkdir(parents=True, exist_ok=True)
    (migrations_dir / "repository.py").write_text(
        """
from clandestino_interfaces import IMigrateRepository


class MigrateRepository(IMigrateRepository):
    @classmethod
    async def create_control_table(cls) -> None: ...

    @classmethod
    async def control_table_exists(cls) -> bool:
        return True

    @classmethod
    async def register_migration_execution(cls, migration_name: str) -> None: ...

    @classmethod
    async def migration_already_executed(cls, migration_name: str) -> bool:
        return False

    @classmethod
    async def remove_migration_execution(cls, migration_name: str) -> None: ...

    @classmethod
    async def get_executed_migrations(cls) -> list[str]:
        return []
"""
    )


def test_self_implemented_repository_loads(tmp_path, monkeypatch):
    """A ./migrations/repository.py must load via spec, not import_module(path)."""
    _write_self_impl(tmp_path / "migrations")
    monkeypatch.chdir(tmp_path)

    repo = cdt._load_migration_repository()

    from clandestino_interfaces import IMigrateRepository

    assert isinstance(repo, IMigrateRepository)
    assert type(repo).__name__ == "MigrateRepository"


def test_migration_name_is_timestamped():
    name = cdt._migration_name("add_users")
    assert re.fullmatch(
        r"migration_\d{4}_\d{2}_\d{2}_\d{2}_\d{2}_\d{2}_add_users\.py", name
    )
