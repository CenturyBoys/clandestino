# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Clandestino is a simple, async, multi-backend **database migration tool** for Python. It ships a
CLI (`cdt`) plus a single importable coroutine (`migrate_database`). The core package has no database
driver of its own — each backend lives in a separate, optionally-installed package under `extras/`.

The repository is a **monorepo of 8 independently published packages**:

| Package | Path | Role |
|---|---|---|
| `clandestino` | `clandestino/` | CLI + orchestration (the entry point `cdt`) |
| `clandestino-interfaces` | `extras/interfaces/` | `IMigrateRepository`, `AbstractMigration`, `MigrationStatus` — no deps |
| `clandestino-postgres` | `extras/postgres/` | Postgres backend (`psycopg`) |
| `clandestino-mongo` | `extras/mongo/` | MongoDB backend |
| `clandestino-elasticsearch` | `extras/elasticsearch/` | Elasticsearch backend |
| `clandestino-sqlite` | `extras/sqlite/` | SQLite backend (stdlib `sqlite3`) |
| `clandestino-minio` | `extras/minio/` | MinIO / object-storage backend |
| `clandestino-qdrant` | `extras/qdrant/` | Qdrant vector-db backend |

## Commands

The workspace uses **uv**. All packages share one version (lockstep).

```bash
uv sync --all-extras --dev     # set up the whole workspace from the root uv.lock
uv run ruff check .            # lint        (uv run ruff format . to format)
uv run mypy clandestino extras # type check  (whole workspace)
uv run pytest                  # tests
uv build --all-packages        # build all 8 packages

# CLI (entry point `cdt`, built on Typer)
cdt migrate                    # apply pending migrations ( --step N for only N )
cdt status                     # applied vs pending, cross-checked with the control table
cdt list                       # list migration files
cdt rollback --step 1 --yes    # roll back the last N applied migrations (per the DB)
cdt create <name> --type <backend>
cdt backends                   # list installed backends
```

Configuration is read from env vars / a local `.env` via `python-decouple`:

- `CLANDESTINO_MIGRATION_REPO` — one of `POSTGRES | MONGO | ELASTICSEARCH | SQLITE | MINIO | QDRANT`
- Per-backend connection vars (e.g. `CLANDESTINO_POSTGRES_CONNECTION_STRING`) — see each `extras/*/README.md`

## Architecture

**Control flow** (`clandestino/clandestino.py`):
1. `main()` runs a **Typer** app; subcommands dispatch to the runner coroutines.
2. Backends are discovered at runtime via the `clandestino.backends` **entry point group**
   (`discover_backends()`), so the core never imports backends by name. A user-provided
   `./migrations/repository.py` takes precedence over the configured backend.
3. Migrations are discovered by scanning `./migrations` with `pkgutil.iter_modules` for files
   starting with `migration`, **sorted deterministically**, imported dynamically, and run. Pending vs
   applied is derived from the control table via `get_executed_migrations()`.
4. `migrate`/`rollback` take an optional cross-process lock (`acquire_migration_lock()` /
   `release_migration_lock()`) around the run.

**Interfaces** (`extras/interfaces/clandestino_interfaces/`):
- `IMigrateRepository` — control-store contract: `create_control_table`, `control_table_exists`,
  `register_migration_execution`, `migration_already_executed`, `remove_migration_execution`,
  `get_executed_migrations`, plus optional no-op `acquire_migration_lock` / `release_migration_lock`.
- `AbstractMigration` — base class each migration inherits; declares `async up()` / `async down()`,
  and drives the "already applied? → run → record" lifecycle in `migrate()` / `roll_back_migration()`.
- `MigrationStatus` — `OK ✅ / ERROR ⚠️ / SKIPPED ⏭️`.

**A backend package** (`extras/<name>/clandestino_<name>/`) always has:
- `infra.py` — connection/client lifecycle (a classmethod `get_cursor()` / `get_client()` /
  `get_database()` returning an `AsyncIterator`).
- `repository.py` — the `IMigrateRepository` implementation; the control store is named `clandestino`.
- `ref.py` — the migration-file template copied by `cdt create`.
- an entry point in `pyproject.toml`: `[project.entry-points."clandestino.backends"]`.

**Migration file** — created in `./migrations/migration_<utc-ts>_<name>.py`:

```python
from clandestino_interfaces import AbstractMigration


class Migration(AbstractMigration):
    async def up(self) -> None: ...
    async def down(self) -> None: ...
```

## Key Patterns

- **Adding a backend:** create `extras/<name>/` with `infra.py`, `repository.py` (implementing
  `IMigrateRepository`), a `ref.py` template, and a `clandestino.backends` entry point. Nothing in the
  core package changes — discovery is automatic.
- **State lives in the control store:** one record per applied migration, keyed by name; `status` and
  `rollback` read applied order from it, never from the filesystem.
- **Everything is async:** repositories and migrations are coroutines; the CLI wraps calls in
  `asyncio.run`.

## Status

The 0.2.0 modernization (umbrella #3) is implemented: uv workspace + lockstep (#7), critical fixes
(#13), entry-point backends + Typer CLI (#14), control-table state + `status` (#10), step rollback
(#11), concurrency lock (#12), connection/security hardening (#15), CI/CD + OIDC (#8), and
MkDocs/Pages docs (#9). Deferred to 0.3.0: transactional DDL, per-migration checksums, Laravel-style
batch grouping, and Python 3.14 in CI.
