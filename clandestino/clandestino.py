"""Clandestino CLI and migration runner.

Backends are discovered at runtime through the ``clandestino.backends`` entry
point group, so installing a new backend package is enough to make it available
— the core package never needs to know about it.
"""

import asyncio
import importlib.util
import inspect
import logging
import os
import sys
from datetime import UTC, datetime
from importlib import import_module
from importlib.metadata import EntryPoint, entry_points
from pathlib import Path
from pkgutil import iter_modules

import clandestino_interfaces as cdti
import typer
from decouple import AutoConfig

logger = logging.getLogger("clandestino")

config = AutoConfig(search_path=os.getcwd())

BACKENDS_GROUP = "clandestino.backends"
MIGRATIONS_DIRNAME = "migrations"
MIGRATION_PREFIX = "migration"

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help="Clandestino — async database migration tool.",
)


# --------------------------------------------------------------------------- #
# Backend discovery
# --------------------------------------------------------------------------- #
def _migrations_path() -> str:
    return os.path.join(os.getcwd(), MIGRATIONS_DIRNAME)


def discover_backends() -> dict[str, EntryPoint]:
    """Return installed backends keyed by name, from entry points."""
    return {ep.name.lower(): ep for ep in entry_points(group=BACKENDS_GROUP)}


def _configured_backend() -> str | None:
    value = config("CLANDESTINO_MIGRATION_REPO", default=None)
    return value.lower() if value else None


def _load_repository_class() -> type[cdti.IMigrateRepository]:
    # 1. a user-provided ./migrations/repository.py always wins
    self_impl = os.path.join(_migrations_path(), "repository.py")
    if os.path.exists(self_impl):
        spec = importlib.util.spec_from_file_location(
            "clandestino_user_repository", self_impl
        )
        if spec is None or spec.loader is None:
            raise RuntimeError(f"Could not load repository from {self_impl}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module.MigrateRepository

    # 2. an installed backend selected via CLANDESTINO_MIGRATION_REPO
    backend = _configured_backend()
    if backend is None:
        raise RuntimeError(
            "No migration backend configured. Set CLANDESTINO_MIGRATION_REPO "
            "(e.g. POSTGRES) or provide ./migrations/repository.py."
        )
    backends = discover_backends()
    if backend not in backends:
        installed = ", ".join(sorted(backends)) or "none installed"
        raise RuntimeError(
            f"Backend '{backend}' is not installed. Install the matching extra, "
            f"e.g. pip install 'clandestino[{backend}]'. Available: {installed}."
        )
    return backends[backend].load()


def _load_migration_repository() -> cdti.IMigrateRepository:
    return _load_repository_class()()


def _template_path(migration_type: str | None) -> str:
    user_ref = os.path.join(_migrations_path(), "ref.py")
    if os.path.exists(user_ref):
        return user_ref
    if migration_type:
        backend = migration_type.lower()
        backends = discover_backends()
        if backend not in backends:
            installed = ", ".join(sorted(backends)) or "none installed"
            raise RuntimeError(
                f"Backend '{backend}' is not installed; cannot use its template. "
                f"Available: {installed}."
            )
        cls = backends[backend].load()
        return str(Path(inspect.getfile(cls)).with_name("ref.py"))
    from .src import ref

    return ref.__file__


def _discover_migration_names() -> tuple[str, list[str]]:
    path = _migrations_path()
    names = sorted(
        name
        for _, name, is_package in iter_modules([path])
        if not is_package and name.startswith(MIGRATION_PREFIX)
    )
    return path, names


def _migration_name(migration_name: str) -> str:
    datetime_reference = datetime.now(UTC).strftime("%Y_%m_%d_%H_%M_%S")
    return f"{MIGRATION_PREFIX}_{datetime_reference}_{migration_name}.py"


def _build_migration(name: str, repository: cdti.IMigrateRepository):
    module = import_module(name)
    return module.Migration(migration_name=name, migration_repository=repository)


# --------------------------------------------------------------------------- #
# Runner (also the importable public API)
# --------------------------------------------------------------------------- #
def _legend(action: str) -> None:
    typer.echo(
        f"{action}: {cdti.MigrationStatus.OK.value} success | "
        f"{cdti.MigrationStatus.ERROR.value} error | "
        f"{cdti.MigrationStatus.SKIPPED.value} skipped"
    )
    typer.echo("=" * 100)


async def _applied_migrations(repository: cdti.IMigrateRepository) -> list[str]:
    if not await repository.control_table_exists():
        return []
    return await repository.get_executed_migrations()


async def migrate_database(step: int | None = None) -> None:
    """Apply pending migrations in ``./migrations`` (optionally only ``step``)."""
    _legend("Running migrations")
    path, names = _discover_migration_names()
    sys.path.append(path)
    repository = _load_migration_repository()
    await repository.acquire_migration_lock()
    try:
        applied = set(await _applied_migrations(repository))
        pending = [name for name in names if name not in applied]
        if step is not None:
            pending = pending[:step]
        for name in pending:
            migration = _build_migration(name, repository)
            await migration.migrate()
    finally:
        await repository.release_migration_lock()


async def _rollback(step: int, assume_yes: bool) -> None:
    path, names = _discover_migration_names()
    sys.path.append(path)
    repository = _load_migration_repository()
    applied = await _applied_migrations(repository)
    if not applied:
        typer.echo("No applied migrations to roll back.")
        return
    # Roll back the most-recently-applied migrations first, per the control table.
    targets = list(reversed(applied))[:step]
    if not assume_yes:
        joined = ", ".join(targets)
        if not typer.confirm(
            f"Really roll back {len(targets)} migration(s): {joined}?"
        ):
            raise typer.Abort()
    _legend("Rolling back")
    on_disk = set(names)
    await repository.acquire_migration_lock()
    try:
        for name in targets:
            if name not in on_disk:
                typer.echo(
                    f"{cdti.MigrationStatus.ERROR.value} {name} (file missing, skipped)"
                )
                continue
            migration = _build_migration(name, repository)
            await migration.roll_back_migration()
    finally:
        await repository.release_migration_lock()


async def _status() -> None:
    _, names = _discover_migration_names()
    repository = _load_migration_repository()
    applied: set[str] = set()
    if await repository.control_table_exists():
        applied = set(await repository.get_executed_migrations())
    for name in names:
        if name in applied:
            typer.echo(f"{cdti.MigrationStatus.OK.value} {name} (applied)")
        else:
            typer.echo(f"{cdti.MigrationStatus.SKIPPED.value} {name} (pending)")
    for name in sorted(applied - set(names)):
        typer.echo(f"{cdti.MigrationStatus.ERROR.value} {name} (applied, file missing)")


def _create_migration(name: str, migration_type: str | None) -> None:
    path = _migrations_path()
    os.makedirs(path, exist_ok=True)
    file_name = _migration_name(name)
    template = _template_path(migration_type)
    destination = os.path.join(path, file_name)
    with open(destination, "w") as out_file, open(template) as template_file:
        out_file.write(template_file.read())
    typer.echo(f"Created {file_name} {cdti.MigrationStatus.OK.value}")


# --------------------------------------------------------------------------- #
# CLI commands
# --------------------------------------------------------------------------- #
@app.command()
def migrate(
    step: int = typer.Option(
        None, "--step", "-n", help="Apply only the next N pending migrations."
    ),
) -> None:
    """Apply pending migrations."""
    asyncio.run(migrate_database(step))


@app.command(name="list")
def list_migrations() -> None:
    """List migration files in ./migrations."""
    _, names = _discover_migration_names()
    for name in names:
        typer.echo(name)


@app.command()
def status() -> None:
    """Show applied vs pending migrations (disk cross-checked with the DB)."""
    asyncio.run(_status())


@app.command()
def rollback(
    step: int = typer.Option(
        1, "--step", "-n", help="Number of applied migrations to roll back."
    ),
    yes: bool = typer.Option(
        False, "--yes", "-y", help="Skip the confirmation prompt (for CI)."
    ),
) -> None:
    """Roll back the most recently applied migrations (per the control table)."""
    asyncio.run(_rollback(step, yes))


@app.command()
def create(
    name: str = typer.Argument(..., help="Migration name."),
    migration_type: str = typer.Option(
        None, "--type", "-t", help="Backend template to use (e.g. postgres)."
    ),
) -> None:
    """Create a new migration file from a template."""
    _create_migration(name, migration_type)


@app.command()
def backends() -> None:
    """List installed backends discovered via entry points."""
    installed = discover_backends()
    if not installed:
        typer.echo("No backends installed.")
        return
    for backend_name in sorted(installed):
        typer.echo(backend_name)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    app()
