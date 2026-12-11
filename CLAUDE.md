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

> Toolchain today is **Poetry**. Migration to a **uv workspace** is tracked in #7 (see "Modernization" below).

```bash
# Install the core + one backend extra
poetry add clandestino -E postgres          # or: pip install 'clandestino[postgres]'

# CLI (entry point `cdt`)
cdt -h                                       # help
cdt -m                                       # apply pending migrations in ./migrations
cdt -lm                                      # list migration files
cdt -rm                                      # roll back the last migration (interactive Y/n)
cdt -cm <name> <type>                        # create a migration from a backend template
```

Configuration is read from env vars / a local `.env` via `python-decouple`:

- `CLANDESTINO_MIGRATION_REPO` — one of `POSTGRES | MONGO | ELASTICSEARCH | SQLITE | MINIO | QDRANT`
- Per-backend connection vars (e.g. `CLANDESTINO_POSTGRES_CONNECTION_STRING`) — see each `extras/*/README.md`

## Architecture

**Control flow** (`clandestino/clandestino.py`):
1. `main()` parses `sys.argv` by hand and dispatches to one of the `-h/-m/-lm/-rm/-cm` coroutines.
2. `load()` tries to import every backend package and caches each into a module-level global
   (`_cdtp`, `_cdtm`, ...). If `CLANDESTINO_MIGRATION_REPO` names a backend whose package is missing,
   it raises.
3. `_load_migration_repository()` picks the concrete `IMigrateRepository` for the configured backend
   (or a user-provided `./migrations/repository.py`).
4. Migrations are discovered by scanning `./migrations` with `pkgutil.iter_modules` for files
   starting with `migration`, imported dynamically, instantiated as `Migration(...)`, and run.

**Interfaces** (`extras/interfaces/clandestino_interfaces/`):
- `IMigrateRepository` — the control-table contract: `create_control_table`, `control_table_exists`,
  `register_migration_execution`, `migration_already_executed`, `remove_migration_execution`.
- `AbstractMigration` — base class each migration inherits; declares `async up()` / `async down()`,
  and drives the "already applied? → run → record" lifecycle in `migrate()` / `roll_back_migration()`.
- `MigrationStatus` — `OK ✅ / ERROR ⚠️ / SKIPPED ⏭️`.

**A backend package** (`extras/<name>/clandestino_<name>/`) always has:
- `infra.py` — connection/client lifecycle (usually a classmethod `get_cursor()` / `get_client()`).
- `repository.py` — the `IMigrateRepository` implementation; the control table/bucket is named
  `clandestino`.
- `ref.py` — the migration-file template copied by `cdt -cm`.

**Migration file** — created in `./migrations/migration_<utc-ts>_<name>.py`:

```python
from clandestino_interfaces import AbstractMigration


class Migration(AbstractMigration):
    async def up(self) -> None: ...
    async def down(self) -> None: ...
```

## Key Patterns

- **Adding a backend (today):** create `extras/<name>/`, implement `IMigrateRepository` over an
  `infra.py`, add a `ref.py` template, then wire it into the core's `load()` + the two `if/elif`
  ladders (`_load_migration_repository`, `_get_ref_migration`). This hard-wiring is what #14 removes
  in favor of entry-point discovery.
- **Control-table convention:** one row/object per applied migration, keyed by migration name; the
  presence of the row means "already applied".
- **Everything is async:** repositories and migrations are coroutines; the CLI wraps calls in
  `asyncio.run`.

## Modernization (in-flight)

A full modernization is tracked under umbrella **#3** with three epics:
- **Infra #4** — uv workspace (#7), CI/CD + PyPI OIDC (#8), MkDocs/Pages + CHANGELOG (#9).
- **Conceito #5** — state from the control table (#10), batches/step rollback (#11), lock + transactional DDL + checksum (#12).
- **Código #6** — critical fixes (#13), entry-point backends + Typer CLI (#14), connection/security hardening (#15).

Decisions already made: **uv workspace** (single root `uv.lock`) and **lockstep versioning** (all 8
packages share one version; a `vX.Y.Z` tag publishes them together).

Known gotchas being fixed: migration order isn't sorted; `-rm` rolls back the last file on disk
(not the last *applied*); self-implemented `repository.py` loading is broken; several `except
BaseException`; `datetime.utcnow()` is deprecated.
