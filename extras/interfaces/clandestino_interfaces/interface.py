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
        cls,
        migration_name: str,
        checksum: str | None = None,
        batch: int | None = None,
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
    async def get_current_batch(cls) -> int:
        """Return the highest batch number recorded, or 0 if none.

        Default implementation returns 0 (no batch tracking); backends that
        persist a batch override this.
        """
        return 0

    @classmethod
    async def get_last_batch_migrations(cls) -> list[str]:
        """Return the migration names in the most recent batch, oldest first.

        Default implementation returns an empty list; backends that persist a
        batch override this.
        """
        return []

    @classmethod
    def supports_transactions(cls) -> bool:
        """Whether this backend runs each migration inside a transaction.

        Default is False; transactional backends (e.g. SQLite, Postgres)
        override this and the begin/commit/rollback hooks below.
        """
        return False

    @classmethod
    async def begin_transaction(cls) -> None:
        """Start a transaction. Default is a no-op."""
        return None

    @classmethod
    async def commit_transaction(cls) -> None:
        """Commit the current transaction. Default is a no-op."""
        return None

    @classmethod
    async def rollback_transaction(cls) -> None:
        """Roll back the current transaction. Default is a no-op."""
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
