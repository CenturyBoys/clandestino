from clandestino_interfaces import IMigrateRepository

from .infra import PostgresInfra


class PostgresMigrateRepository(IMigrateRepository, PostgresInfra):
    # Arbitrary, stable key for the session-level advisory lock.
    LOCK_KEY = 8273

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
    async def acquire_migration_lock(cls) -> None:
        async with cls.get_cursor() as cursor:
            await cursor.execute("SELECT pg_advisory_lock(%s);", [cls.LOCK_KEY])

    @classmethod
    async def release_migration_lock(cls) -> None:
        async with cls.get_cursor() as cursor:
            await cursor.execute("SELECT pg_advisory_unlock(%s);", [cls.LOCK_KEY])

    @classmethod
    async def create_control_table(cls) -> None:
        control_table = cls.get_control_table()
        sql = f"""
            CREATE TABLE IF NOT EXISTS {control_table}(
                id serial PRIMARY KEY,
                migration_name VARCHAR ( 255 ) UNIQUE NOT NULL,
                checksum VARCHAR ( 64 ),
                batch INTEGER,
                created_on TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
        """
        async with cls.get_cursor() as cursor:
            await cursor.execute(sql)

    @classmethod
    async def control_table_exists(cls) -> bool:
        control_table = cls.get_control_table()
        sql = """
            SELECT EXISTS (
                SELECT FROM pg_tables
                WHERE tablename = %s
                AND schemaname = ANY(current_schemas(false))
            );
        """
        async with cls.get_cursor() as cursor:
            await cursor.execute(sql, [control_table])
            result = await cursor.fetchone()
        return bool(result and result[0])

    @classmethod
    async def register_migration_execution(
        cls,
        migration_name: str,
        checksum: str | None = None,
        batch: int | None = None,
    ) -> None:
        control_table = cls.get_control_table()
        sql = f"""
            INSERT INTO {control_table}(migration_name, checksum, batch)
            VALUES (%s, %s, %s);
        """
        async with cls.get_cursor() as cursor:
            await cursor.execute(sql, [migration_name, checksum, batch])

    @classmethod
    async def get_current_batch(cls) -> int:
        control_table = cls.get_control_table()
        sql = f"SELECT COALESCE(MAX(batch), 0) FROM {control_table};"
        async with cls.get_cursor() as cursor:
            await cursor.execute(sql)
            result = await cursor.fetchone()
        return int(result[0]) if result and result[0] is not None else 0

    @classmethod
    async def get_last_batch_migrations(cls) -> list[str]:
        control_table = cls.get_control_table()
        sql = f"""
            SELECT migration_name FROM {control_table}
            WHERE batch = (SELECT MAX(batch) FROM {control_table})
            ORDER BY id ASC;
        """
        async with cls.get_cursor() as cursor:
            await cursor.execute(sql)
            rows = await cursor.fetchall()
        return [row[0] for row in rows]

    @classmethod
    async def get_migration_checksum(cls, migration_name: str) -> str | None:
        control_table = cls.get_control_table()
        sql = f"""
            SELECT checksum FROM {control_table}
            WHERE migration_name = %s;
        """
        async with cls.get_cursor() as cursor:
            await cursor.execute(sql, [migration_name])
            result = await cursor.fetchone()
        return result[0] if result else None

    @classmethod
    async def remove_migration_execution(cls, migration_name: str) -> None:
        control_table = cls.get_control_table()
        sql = f"""
            DELETE FROM {control_table} WHERE migration_name = %s;
        """
        async with cls.get_cursor() as cursor:
            await cursor.execute(sql, [migration_name])

    @classmethod
    async def migration_already_executed(cls, migration_name: str) -> bool:
        control_table = cls.get_control_table()
        sql = f"""
            SELECT EXISTS (
                SELECT FROM {control_table}
                WHERE migration_name = %s
            );
        """
        async with cls.get_cursor() as cursor:
            await cursor.execute(sql, [migration_name])
            result = await cursor.fetchone()
        return bool(result and result[0])

    @classmethod
    async def get_executed_migrations(cls) -> list[str]:
        control_table = cls.get_control_table()
        sql = f"""
            SELECT migration_name FROM {control_table}
            ORDER BY id ASC;
        """
        async with cls.get_cursor() as cursor:
            await cursor.execute(sql)
            rows = await cursor.fetchall()
        return [row[0] for row in rows]
