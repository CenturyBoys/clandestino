"""Clandestino CLI and migration runner.

Backends are discovered at runtime through the ``clandestino.backends`` entry
point group, so installing a new backend package is enough to make it available
— the core package never needs to know about it.
"""

import asyncio
import hashlib
import importlib.util
import inspect
import logging
import os
import sys
from datetime import UTC, datetime
from importlib import import_module
from importlib.metadata import (
    EntryPoint,
    PackageNotFoundError,
    entry_points,
    version,
)
from pathlib import Path
from pkgutil import iter_modules

import clandestino_interfaces as cdti
import typer
from decouple import AutoConfig
from rich.console import Console
from rich.table import Table

logger = logging.getLogger("clandestino")

config = AutoConfig(search_path=os.getcwd())

BACKENDS_GROUP = "clandestino.backends"
MIGRATIONS_DIRNAME = "migrations"
MIGRATION_PREFIX = "migration"
SEEDS_DIRNAME = "seeds"
SEED_PREFIX = "seed"
SEED_LOCK_PREFIX = "seed:"  # control-store key namespace for --once seeds

app = typer.Typer(
    add_completion=False,
    help="Clandestino — async database migration tool.",
)
console = Console()

BANNER = r"""
    _              _        _   _
 __| |__ _ _ _  __| |___ __| |_(_)_ _  ___
/ _| / _` | ' \/ _` / -_|_-<  _| | ' \/ _ \
\__|_\__,_|_||_\__,_\___/__/\__|_|_||_\___/"""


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


def _seeds_path() -> str:
    return os.path.join(os.getcwd(), SEEDS_DIRNAME)


def _discover_seed_names() -> tuple[str, list[str]]:
    path = _seeds_path()
    if not os.path.isdir(path):
        return path, []
    names = sorted(
        name
        for _, name, is_package in iter_modules([path])
        if not is_package and name.startswith(SEED_PREFIX)
    )
    return path, names


def _seed_file_name(seed_name: str) -> str:
    datetime_reference = datetime.now(UTC).strftime("%Y_%m_%d_%H_%M_%S")
    return f"{SEED_PREFIX}_{datetime_reference}_{seed_name}.py"


def _file_checksum(path: str) -> str:
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def _migration_checksum(module) -> str | None:
    file = getattr(module, "__file__", None)
    return _file_checksum(file) if file else None


def _build_migration(
    name: str, repository: cdti.IMigrateRepository, batch: int | None = None
):
    module = import_module(name)
    return module.Migration(
        migration_name=name,
        migration_repository=repository,
        checksum=_migration_checksum(module),
        batch=batch,
    )


# --------------------------------------------------------------------------- #
# Runner (also the importable public API)
# --------------------------------------------------------------------------- #
def _legend(action: str) -> None:
    console.print(
        f"[bold]{action}:[/] "
        f"[green]{cdti.MigrationStatus.OK.value} success[/] | "
        f"[red]{cdti.MigrationStatus.ERROR.value} error[/] | "
        f"[yellow]{cdti.MigrationStatus.SKIPPED.value} skipped[/]"
    )
    console.rule(style="dim")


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
        table_exists = await repository.control_table_exists()
        applied = (
            set(await repository.get_executed_migrations()) if table_exists else set()
        )
        pending = [name for name in names if name not in applied]
        if step is not None:
            pending = pending[:step]
        # Everything applied in this run shares the next batch number. The
        # control table may not exist yet (created lazily by the first
        # migration), so only query the current batch when it is present.
        if pending:
            current = await repository.get_current_batch() if table_exists else 0
            batch = current + 1
        else:
            batch = None
        for name in pending:
            migration = _build_migration(name, repository, batch=batch)
            await migration.migrate()
    finally:
        await repository.release_migration_lock()


async def _rollback(step: int, assume_yes: bool, whole_batch: bool) -> None:
    path, names = _discover_migration_names()
    sys.path.append(path)
    repository = _load_migration_repository()
    applied = await _applied_migrations(repository)
    if not applied:
        typer.echo("No applied migrations to roll back.")
        return
    if whole_batch:
        # Undo every migration from the most recent batch, newest first.
        targets = list(reversed(await repository.get_last_batch_migrations()))
        if not targets:
            typer.echo("No batch information recorded; use --step instead.")
            return
    else:
        # Roll back the most-recently-applied migrations first, per the table.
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


async def _is_drifted(name: str, repository: cdti.IMigrateRepository) -> bool:
    """True if the migration file changed since it was applied (checksum differs)."""
    stored = await repository.get_migration_checksum(name)
    if stored is None:
        return False  # no checksum recorded (older install) — can't tell
    module = import_module(name)
    return _migration_checksum(module) != stored


async def _status() -> None:
    path, names = _discover_migration_names()
    sys.path.append(path)
    repository = _load_migration_repository()
    applied: set[str] = set()
    if await repository.control_table_exists():
        applied = set(await repository.get_executed_migrations())
    for name in names:
        if name not in applied:
            console.print(
                f"[yellow]{cdti.MigrationStatus.SKIPPED.value} {name}[/] [dim](pending)[/]"
            )
        elif await _is_drifted(name, repository):
            console.print(
                f"[red]{cdti.MigrationStatus.ERROR.value} {name}[/] "
                f"[red bold](applied, CHANGED since)[/]"
            )
        else:
            console.print(
                f"[green]{cdti.MigrationStatus.OK.value} {name}[/] [dim](applied)[/]"
            )
    for name in sorted(applied - set(names)):
        console.print(
            f"[red]{cdti.MigrationStatus.ERROR.value} {name} (applied, file missing)[/]"
        )


def _seed_allowed() -> bool:
    value = config("CLANDESTINO_ALLOW_SEED", default="")
    return str(value).strip().lower() in ("1", "true", "yes", "on")


def _build_seed(name: str):
    module = import_module(name)
    return module.Seed()


async def _run_seeds(once: bool) -> None:
    if not _seed_allowed():
        console.print(
            "[red]Seeding is disabled.[/] Set [bold]CLANDESTINO_ALLOW_SEED=1[/] "
            "to run seeds (guards against seeding production by accident)."
        )
        raise typer.Exit(code=1)
    path, names = _discover_seed_names()
    if not names:
        typer.echo("No seeds found in ./seeds.")
        return
    sys.path.append(path)
    _legend("Seeding")
    repository = _load_migration_repository() if once else None
    for name in names:
        lock_key = f"{SEED_LOCK_PREFIX}{name}"
        if once and repository is not None:
            if not await repository.control_table_exists():
                await repository.create_control_table()
            if await repository.migration_already_executed(migration_name=lock_key):
                console.print(
                    f"[yellow]{cdti.MigrationStatus.SKIPPED.value} {name}[/] [dim](once, already run)[/]"
                )
                continue
        console.print(f"-> seeding {name}", end="")
        try:
            await _build_seed(name).run()
            if once and repository is not None:
                await repository.register_migration_execution(migration_name=lock_key)
            console.print(f" {cdti.MigrationStatus.OK.value}")
        except Exception:
            console.print(f" {cdti.MigrationStatus.ERROR.value}")
            raise


def _create_seed(name: str) -> None:
    from .src import ref_seed

    path = _seeds_path()
    os.makedirs(path, exist_ok=True)
    file_name = _seed_file_name(name)
    destination = os.path.join(path, file_name)
    with open(destination, "w") as out_file, open(ref_seed.__file__) as template_file:
        out_file.write(template_file.read())
    typer.echo(f"Created {file_name} {cdti.MigrationStatus.OK.value}")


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
# Home screen (shown when `cdt` runs with no command)
# --------------------------------------------------------------------------- #
def _current_version() -> str:
    try:
        return version("clandestino")
    except PackageNotFoundError:
        return "dev"


def _home() -> None:
    """Welcome screen. Reads env + disk only — never connects to a database."""
    console.print(f"[magenta]{BANNER}[/magenta]")
    console.print(
        f"  [bold]clandestino[/] [dim]· v{_current_version()} · "
        f"async database migrations[/]\n"
    )

    backend = _configured_backend()
    installed = discover_backends()
    if backend is None:
        backend_line = "[yellow]not set[/] [dim](CLANDESTINO_MIGRATION_REPO)[/]"
    elif backend in installed:
        backend_line = f"[green]{backend.upper()} ✓ installed[/]"
    else:
        backend_line = f"[red]{backend.upper()} ✗ not installed[/]"

    path = _migrations_path()
    if os.path.isdir(path):
        count = len(_discover_migration_names()[1])
        mig_line = f"./migrations  [cyan]({count} file{'s' if count != 1 else ''})[/]"
    else:
        mig_line = "[dim]./migrations (not created yet)[/]"

    console.print(f"  [bold]Backend   [/] {backend_line}")
    console.print(f"  [bold]Migrations[/] {mig_line}")
    console.print(
        f"  [bold]Installed [/] {', '.join(sorted(installed)) or '[dim]none[/]'}\n"
    )

    table = Table(show_header=False, box=None, padding=(0, 3, 0, 2))
    table.add_row("[cyan]migrate[/]", "apply pending migrations")
    table.add_row("[cyan]status[/]", "applied vs pending")
    table.add_row("[cyan]rollback[/]", "undo the last applied migration")
    table.add_row("[cyan]create[/]", "scaffold a new migration (or --seed)")
    table.add_row("[cyan]seed[/]", "run data seeds from ./seeds")
    table.add_row("[cyan]list[/]", "list migration files")
    table.add_row("[cyan]backends[/]", "list installed backends")
    console.print(table)
    console.print("\n  [dim]Run 'cdt COMMAND --help' for details.[/]")


# --------------------------------------------------------------------------- #
# CLI commands
# --------------------------------------------------------------------------- #
@app.callback(invoke_without_command=True)
def _default(ctx: typer.Context) -> None:
    """Clandestino — async database migration tool."""
    if ctx.invoked_subcommand is None:
        _home()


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
    batch: bool = typer.Option(
        False, "--batch", "-b", help="Roll back the whole last batch instead of --step."
    ),
    yes: bool = typer.Option(
        False, "--yes", "-y", help="Skip the confirmation prompt (for CI)."
    ),
) -> None:
    """Roll back the most recently applied migrations (per the control table)."""
    asyncio.run(_rollback(step, yes, batch))


@app.command()
def create(
    name: str = typer.Argument(..., help="Migration (or seed) name."),
    migration_type: str = typer.Option(
        None, "--type", "-t", help="Backend template to use (e.g. postgres)."
    ),
    seed: bool = typer.Option(
        False, "--seed", "-s", help="Scaffold a seed in ./seeds instead of a migration."
    ),
) -> None:
    """Create a new migration (or, with --seed, a seed) from a template."""
    if seed:
        _create_seed(name)
    else:
        _create_migration(name, migration_type)


@app.command()
def seed(
    once: bool = typer.Option(
        False, "--once", help="Track each seed and run it only once."
    ),
) -> None:
    """Run data seeds from ./seeds (requires CLANDESTINO_ALLOW_SEED)."""
    asyncio.run(_run_seeds(once))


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
