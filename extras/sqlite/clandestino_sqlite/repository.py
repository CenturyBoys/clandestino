from clandestino_interfaces import IMigrateRepository

from .infra import SQLiteInfra


class SQLiteMigrateRepository(IMigrateRepository, SQLiteInfra):
    @classmethod
    def get_control_table(cls):
        return "clandestino"

    @classmethod
    def supports_transactions(cls) -> bool:
        return True

    @classmethod
    async def begin_transaction(cls) -> None:
        await cls._begin_tx()

    @classmethod
    async def commit_transaction(cls) -> None:
        await cls._commit_tx()

    @classmethod
    async def rollback_transaction(cls) -> None:
        await cls._rollback_tx()

    @classmethod
    async def create_control_table(cls) -> None:
        control_table = cls.get_control_table()
        sql = f"""
            CREATE TABLE IF NOT EXISTS {control_table} (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                migration_name TEXT UNIQUE NOT NULL,
                checksum TEXT,
                batch INTEGER,
                created_on TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """
        async with cls.get_cursor() as cursor:
            cursor.execute(sql)

    @classmethod
    async def control_table_exists(cls) -> bool:
        control_table = cls.get_control_table()
        sql = """
            SELECT name FROM sqlite_master
            WHERE type='table' AND name=?
        """
        async with cls.get_cursor() as cursor:
            cursor.execute(sql, [control_table])
            result = cursor.fetchone()
        return bool(result)

    @classmethod
    async def register_migration_execution(
        cls,
        migration_name: str,
        checksum: str | None = None,
        batch: int | None = None,
    ) -> None:
        control_table = cls.get_control_table()
        sql = f"""
            INSERT INTO {control_table} (migration_name, checksum, batch)
            VALUES (?, ?, ?)
        """
        async with cls.get_cursor() as cursor:
            cursor.execute(sql, [migration_name, checksum, batch])

    @classmethod
    async def get_current_batch(cls) -> int:
        control_table = cls.get_control_table()
        sql = f"SELECT COALESCE(MAX(batch), 0) FROM {control_table}"
        async with cls.get_cursor() as cursor:
            cursor.execute(sql)
            result = cursor.fetchone()
        return int(result[0]) if result and result[0] is not None else 0

    @classmethod
    async def get_last_batch_migrations(cls) -> list[str]:
        control_table = cls.get_control_table()
        sql = f"""
            SELECT migration_name FROM {control_table}
            WHERE batch = (SELECT MAX(batch) FROM {control_table})
            ORDER BY id ASC
        """
        async with cls.get_cursor() as cursor:
            cursor.execute(sql)
            rows = cursor.fetchall()
        return [row[0] for row in rows]

    @classmethod
    async def get_migration_checksum(cls, migration_name: str) -> str | None:
        control_table = cls.get_control_table()
        sql = f"""
            SELECT checksum FROM {control_table}
            WHERE migration_name = ?
        """
        async with cls.get_cursor() as cursor:
            cursor.execute(sql, [migration_name])
            result = cursor.fetchone()
        return result[0] if result else None

    @classmethod
    async def remove_migration_execution(cls, migration_name: str) -> None:
        control_table = cls.get_control_table()
        sql = f"""
            DELETE FROM {control_table} WHERE migration_name = ?
        """
        async with cls.get_cursor() as cursor:
            cursor.execute(sql, [migration_name])

    @classmethod
    async def migration_already_executed(cls, migration_name: str) -> bool:
        control_table = cls.get_control_table()
        sql = f"""
            SELECT EXISTS (
                SELECT 1 FROM {control_table}
                WHERE migration_name = ?
            )
        """
        async with cls.get_cursor() as cursor:
            cursor.execute(sql, [migration_name])
            result = cursor.fetchone()
        return bool(result[0])

    @classmethod
    async def get_executed_migrations(cls) -> list[str]:
        control_table = cls.get_control_table()
        sql = f"""
            SELECT migration_name FROM {control_table}
            ORDER BY id ASC
        """
        async with cls.get_cursor() as cursor:
            cursor.execute(sql)
            rows = cursor.fetchall()
        return [row[0] for row in rows]
