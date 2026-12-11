from abc import ABC, abstractmethod


class IMigrateRepository(ABC):
    @classmethod
    @abstractmethod
    async def create_control_table(cls) -> None:
        pass

    @classmethod
    @abstractmethod
    async def control_table_exists(cls) -> bool:
        pass

    @classmethod
    @abstractmethod
    async def register_migration_execution(
        cls, migration_name: str, checksum: str | None = None
    ) -> None:
        pass

    @classmethod
    @abstractmethod
    async def migration_already_executed(cls, migration_name: str) -> bool:
        pass

    @classmethod
    @abstractmethod
    async def remove_migration_execution(cls, migration_name: str) -> None:
        pass

    @classmethod
    @abstractmethod
    async def get_executed_migrations(cls) -> list[str]:
        """Return the applied migration names, oldest first."""
        pass

    @classmethod
    async def get_migration_checksum(cls, migration_name: str) -> str | None:
        """Return the stored checksum for a migration, or None if unknown.

        Default implementation returns None (no checksum tracking); backends
        that persist a checksum override this.
        """
        return None

    @classmethod
    async def acquire_migration_lock(cls) -> None:
        """Take a cross-process lock so concurrent runs serialize.

        Default implementation is a no-op; backends that support locking
        (e.g. Postgres advisory locks) override this.
        """
        return None

    @classmethod
    async def release_migration_lock(cls) -> None:
        """Release the lock taken by :meth:`acquire_migration_lock`."""
        return None
