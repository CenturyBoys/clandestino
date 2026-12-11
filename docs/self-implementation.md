# Self-implementation

You are not limited to the bundled backends. To use your own storage, drop a
`repository.py` into your `./migrations` directory with a class named
`MigrateRepository` that implements
`clandestino_interfaces.IMigrateRepository`. When present, it takes precedence
over any installed backend.

```python
from clandestino_interfaces import IMigrateRepository


class MigrateRepository(IMigrateRepository):
    @classmethod
    async def create_control_table(cls) -> None: ...

    @classmethod
    async def control_table_exists(cls) -> bool: ...

    @classmethod
    async def register_migration_execution(cls, migration_name: str) -> None: ...

    @classmethod
    async def migration_already_executed(cls, migration_name: str) -> bool: ...

    @classmethod
    async def remove_migration_execution(cls, migration_name: str) -> None: ...

    @classmethod
    async def get_executed_migrations(cls) -> list[str]:
        """Applied migration names, oldest first."""
        ...
```

Optionally override `acquire_migration_lock()` / `release_migration_lock()`
(both default to no-ops) if your store can provide a cross-process lock.

Your migrations are responsible for their own database connections.
