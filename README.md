# Clandestino

![banner](docs/banner.jpeg)

[![PyPI version](https://img.shields.io/pypi/v/clandestino.svg)](https://pypi.org/project/clandestino/)
[![Python versions](https://img.shields.io/pypi/pyversions/clandestino.svg)](https://pypi.org/project/clandestino/)
[![License](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](LICENSE)
[![Docs](https://img.shields.io/badge/docs-github%20pages-informational)](https://centuryboys.github.io/clandestino)

```
By: CenturyBoys
```

A simple, **async**, multi-backend database migration tool for Python. It ships
a CLI (`cdt`) plus a single importable coroutine (`migrate_database`). The core
has no database driver of its own — each backend is a separate, optional package
discovered at runtime, so installing a backend is all it takes to enable it.

📚 **Full documentation: <https://centuryboys.github.io/clandestino>**

## Install

```bash
pip install 'clandestino[postgres]'
# or, with uv:
uv add 'clandestino[postgres]'
```

| Backend | Extra | Environment variables |
|---|---|---|
| PostgreSQL | `postgres` | `CLANDESTINO_POSTGRES_CONNECTION_STRING` |
| MongoDB | `mongo` | `CLANDESTINO_MONGO_CONNECTION_STRING` |
| Elasticsearch | `elasticsearch` | `CLANDESTINO_ELASTICSEARCH_CONNECTION_STRING` |
| SQLite | `sqlite` | `CLANDESTINO_SQLITE_DB_PATH` |
| MinIO | `minio` | `CLANDESTINO_BUCKET_CONNECTION_STRING`, `CLANDESTINO_BUCKET_ACCESS_KEY`*, `CLANDESTINO_BUCKET_SECRET_KEY`* |
| Qdrant | `qdrant` | `CLANDESTINO_QDRANT_CONNECTION_STRING`, `CLANDESTINO_QDRANT_API_KEY`* |

`*` optional.

## Configure

Set the active backend with `CLANDESTINO_MIGRATION_REPO` (env var or a local
`.env`, read via `python-decouple`):

```bash
CLANDESTINO_MIGRATION_REPO=POSTGRES
CLANDESTINO_POSTGRES_CONNECTION_STRING=postgresql://user:pass@host/db
```

## CLI

```bash
cdt create add_users --type postgres   # scaffold a migration
cdt status                             # applied vs pending
cdt migrate                            # apply all pending
cdt migrate --step 1                   # apply only the next pending migration
cdt rollback --step 1 --yes            # undo the last applied migration (no prompt)
cdt list                               # list migration files
cdt backends                           # list installed backends
```

Migrations run in deterministic sorted order, and `rollback` undoes the last
*applied* migration according to the control table — not whatever file is last
on disk. Run `cdt --help` for details.

## Migration file

```python
from clandestino_interfaces import AbstractMigration


class Migration(AbstractMigration):
    async def up(self) -> None:
        """Apply the change."""

    async def down(self) -> None:
        """Undo the change."""
```

## Self-implementation

Drop a `./migrations/repository.py` with a `MigrateRepository` class
implementing `clandestino_interfaces.IMigrateRepository` to plug in your own
storage; it takes precedence over any installed backend. See the
[docs](https://centuryboys.github.io/clandestino/self-implementation/).

## Versioning

All eight packages (core + `clandestino-interfaces` + six backends) are released
in lockstep under a single version; a `vX.Y.Z` git tag publishes them all to
PyPI. See [CHANGELOG.md](CHANGELOG.md).

## Development

```bash
uv sync --all-extras --dev   # set up the workspace
uv run ruff check .          # lint
uv run mypy clandestino extras
uv run pytest                # tests
```

Security policy: [SECURITY.md](SECURITY.md).
