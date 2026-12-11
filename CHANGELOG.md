# Changelog

All notable changes to this project are documented here. The format is based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project
adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

All eight packages (the core, `clandestino-interfaces`, and the six backends)
are released in lockstep under a single version.

## [0.4.0] - 2026-12-11

### Added
- **`cdt seed`**: data seeding from `./seeds/seed_*.py` (`Seed` class with an
  async `run()`). Default runs every seed on each invocation (write them
  idempotently); `--once` tracks each seed in the control store and runs it
  only once. Gated behind `CLANDESTINO_ALLOW_SEED` so production is not seeded
  by accident. `cdt create <name> --seed` scaffolds a seed.
- **Integration CI**: a dedicated `integration` job runs Postgres, MongoDB,
  Elasticsearch, MinIO, and Qdrant as service containers and exercises each
  backend through the full `IMigrateRepository` contract against the live
  service — closing the gap where only SQLite was tested end-to-end.

### Note
- Clandestino remains an imperative migration runner, not an ORM: it does not
  model your schema or infer relationships. Ordering (migrations and seeds) and
  foreign keys are expressed in the code you write; the tool guarantees order,
  atomicity, checksums, and bookkeeping.

## [0.3.0] - 2026-12-11

### Added
- **Transactional migrations**: each migration's `up()` and its control-table
  write run inside a transaction where the backend supports it (SQLite and
  Postgres). A failure rolls back atomically — no partial state. Non-SQL
  backends keep the previous best-effort `down()` on failure.
- **Per-migration checksums**: the sha256 of each migration file is recorded on
  apply, and `cdt status` flags an applied migration as "CHANGED since" when its
  file no longer matches (Flyway-style drift detection).
- **Batch grouping**: every migration applied in one `cdt migrate` run shares a
  batch number; `cdt rollback --batch` undoes the whole last batch
  (Laravel-style), alongside the existing `--step N`.
- Python 3.14 added to the CI test matrix.

### Changed
- `IMigrateRepository` gains `get_migration_checksum`, `get_current_batch`,
  `get_last_batch_migrations`, and the transaction hooks
  (`supports_transactions`, `begin_transaction`, `commit_transaction`,
  `rollback_transaction`) — all as concrete defaults, so custom repositories
  keep working. `register_migration_execution` takes optional `checksum` and
  `batch` arguments.
- The control store schema gains `checksum` and `batch` fields. Fresh installs
  get them automatically; upgrading an existing 0.2.x control table requires
  adding the two columns (or re-initialising it).

### Note
- Only the SQLite backend is exercised end-to-end in CI; the other five
  backends implement the same contract and are reviewed, not live-tested.

## [0.2.1] - 2026-12-11

### Added
- A welcome/home screen when `cdt` runs with no command: ASCII banner, the
  configured backend, migration-file count, and installed backends. It reads
  only the environment and filesystem — it never connects to a database.
- Colored, rich terminal output for `migrate`, `status`, and `rollback`.
- MkDocs **Architecture** page with Mermaid diagrams (migrate flow and backend
  discovery); Mermaid rendering enabled site-wide.

### Changed
- `rich` is now a direct dependency of the core package.

## [0.2.0] - 2026-12-11

### Added
- `cdt status` cross-checks migration files on disk against the control table,
  reporting applied, pending, and applied-but-missing-from-disk migrations.
- `migrate --step N` applies only the next N pending migrations;
  `rollback --step N` rolls back the last N applied migrations.
- `rollback --yes` for non-interactive use in CI.
- `cdt backends` lists installed backends.
- `IMigrateRepository.get_executed_migrations()` and optional
  `acquire_migration_lock()` / `release_migration_lock()` hooks.
- Postgres session-level advisory lock so concurrent runs serialize.
- GitHub Actions CI (ruff + mypy + pytest on a 3.11–3.13 matrix) and lockstep
  PyPI publishing via OIDC Trusted Publishing.
- MkDocs Material documentation deployed to GitHub Pages (versioned with mike),
  `SECURITY.md`, `CHANGELOG.md`, and `CLAUDE.md`.

### Changed
- **Build**: migrated from Poetry to a uv workspace built on hatchling; a single
  root `uv.lock` resolves all eight packages, versioned in lockstep.
- Backends are now discovered at runtime via the `clandestino.backends` entry
  point group instead of a hard-wired loader — installing a backend package is
  enough to register it.
- Rewrote the CLI on Typer with real subcommands.
- Migrations now run in deterministic sorted order; rollback targets the last
  *applied* migration per the control table, not the last file on disk.
- Postgres `control_table_exists` is scoped to the active search-path schemas;
  `create_control_table` is now idempotent (`CREATE TABLE IF NOT EXISTS`).
- Adopted ruff (lint + format) and mypy across the whole workspace.

### Fixed
- Self-implemented `./migrations/repository.py` now loads correctly (it was
  passed to `import_module` as a filesystem path and always failed).
- MinIO `migration_already_executed` no longer swallows arbitrary errors as
  "not applied"; only a genuine not-found is treated as such.
- Replaced `except BaseException` with `except Exception` so Ctrl-C and
  `SystemExit` are not swallowed mid-migration.
- Replaced deprecated `datetime.utcnow()` with timezone-aware `datetime`.
- Error logs use the class name instead of the metaclass.

### Removed / Breaking
- The CLI moved from short flags (`-m`, `-lm`, `-rm`, `-cm`) to subcommands
  (`migrate`, `list`, `status`, `rollback`, `create`).
- `IMigrateRepository` gained an abstract `get_executed_migrations()`; custom
  repositories must implement it.

### Deferred to 0.3.0
- Transactional DDL (wrap each migration in a transaction with automatic
  rollback) and per-migration checksums to detect edits after apply. Both need
  backend-specific schema/connection rework; the new concurrency lock already
  removes the most dangerous failure mode.
- Laravel-style batch grouping (step-based rollback covers the common need).
- Python 3.14 in the CI matrix, pending backend-driver wheels.
