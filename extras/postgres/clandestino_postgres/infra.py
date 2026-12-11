import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from decouple import AutoConfig
from psycopg import AsyncConnection, AsyncCursor

config = AutoConfig(search_path=os.getcwd())


class PostgresInfra:
    __connection: AsyncConnection | None = None
    # While a transaction is active, cursors do not auto-commit; the commit or
    # rollback happens once at the end of the migration.
    _in_tx: bool = False

    @classmethod
    async def __get_connection(cls) -> AsyncConnection:
        # Connection and transaction state live on PostgresInfra itself so they
        # are shared whether reached through the repository or PostgresInfra.
        if PostgresInfra.__connection is None:
            str_connection = config("CLANDESTINO_POSTGRES_CONNECTION_STRING")
            PostgresInfra.__connection = await AsyncConnection.connect(str_connection)
        return PostgresInfra.__connection

    @classmethod
    @asynccontextmanager
    async def get_cursor(cls) -> AsyncIterator[AsyncCursor]:
        async_connection = None
        try:
            async_connection = await cls.__get_connection()
            async with async_connection.cursor() as cursor:
                yield cursor
        except Exception as e:
            print(f"{cls.__name__}::get_cursor")
            raise e
        finally:
            if async_connection and not PostgresInfra._in_tx:
                await async_connection.commit()

    @classmethod
    async def _begin_tx(cls) -> None:
        await cls.__get_connection()
        PostgresInfra._in_tx = True

    @classmethod
    async def _commit_tx(cls) -> None:
        PostgresInfra._in_tx = False
        if PostgresInfra.__connection is not None:
            await PostgresInfra.__connection.commit()

    @classmethod
    async def _rollback_tx(cls) -> None:
        PostgresInfra._in_tx = False
        if PostgresInfra.__connection is not None:
            await PostgresInfra.__connection.rollback()
