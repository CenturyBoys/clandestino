# Clandestino

A simple, **async**, multi-backend database migration tool for Python. It ships
a CLI (`cdt`) plus a single importable coroutine (`migrate_database`). The core
package has no database driver of its own — each backend lives in a separate,
optionally-installed package.

## Install

Clandestino is distributed as a core package plus one extra per backend:

```bash
pip install 'clandestino[postgres]'
# or, with uv:
uv add 'clandestino[postgres]'
```

Available extras: `postgres`, `mongo`, `elasticsearch`, `sqlite`, `minio`,
`qdrant`. See [Backends](backends.md) for the environment variables each one
needs.

## Configure

Set the backend via environment variable (or a local `.env`, read with
`python-decouple`):

```bash
CLANDESTINO_MIGRATION_REPO=POSTGRES
CLANDESTINO_POSTGRES_CONNECTION_STRING=postgresql://user:pass@host/db
```

## Quick start

```bash
cdt create add_users --type postgres   # scaffold ./migrations/migration_*_add_users.py
cdt status                             # applied vs pending
cdt migrate                            # apply all pending
cdt rollback --step 1 --yes            # undo the last applied migration
```

A migration is a Python file exposing an async `up()` / `down()`:

```python
from clandestino_interfaces import AbstractMigration


class Migration(AbstractMigration):
    async def up(self) -> None:
        """Apply the change."""

    async def down(self) -> None:
        """Undo the change."""
```

See the [CLI reference](cli.md) for every command.
