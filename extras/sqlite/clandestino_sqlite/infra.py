import os
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from sqlite3 import Connection, Cursor

from decouple import AutoConfig

config = AutoConfig(search_path=os.getcwd())


class SQLiteInfra:
    # When a transaction is active, every cursor shares this connection and no
    # intermediate commit/close happens until commit/rollback is called.
    _tx_connection: Connection | None = None

    @classmethod
    async def __get_connection(cls) -> Connection:
        str_connection = config("CLANDESTINO_SQLITE_DB_PATH")
        _connection = sqlite3.connect(str_connection)
        return _connection

    @classmethod
    @asynccontextmanager
    async def get_cursor(cls) -> AsyncIterator[Cursor]:
        # Transaction state lives on SQLiteInfra itself so it is shared whether
        # it is reached through the repository subclass or SQLiteInfra directly.
        if SQLiteInfra._tx_connection is not None:
            tx_cursor = SQLiteInfra._tx_connection.cursor()
            try:
                yield tx_cursor
            finally:
                tx_cursor.close()
            return
        connection: Connection | None = None
        cursor: Cursor | None = None
        try:
            connection = await cls.__get_connection()
            cursor = connection.cursor()
            yield cursor
        except Exception as e:
            print(f"{cls.__name__}::get_cursor")
            raise e
        finally:
            if connection:
                connection.commit()
                if cursor:
                    cursor.close()
                connection.close()

    @classmethod
    async def _begin_tx(cls) -> None:
        # isolation_level=None disables the stdlib's implicit transaction
        # handling so an explicit BEGIN wraps DDL too (CREATE TABLE would
        # otherwise auto-commit under the legacy isolation level).
        str_connection = config("CLANDESTINO_SQLITE_DB_PATH")
        connection = sqlite3.connect(str_connection, isolation_level=None)
        connection.execute("BEGIN")
        SQLiteInfra._tx_connection = connection

    @classmethod
    async def _commit_tx(cls) -> None:
        if SQLiteInfra._tx_connection is not None:
            SQLiteInfra._tx_connection.execute("COMMIT")
            SQLiteInfra._tx_connection.close()
            SQLiteInfra._tx_connection = None

    @classmethod
    async def _rollback_tx(cls) -> None:
        if SQLiteInfra._tx_connection is not None:
            SQLiteInfra._tx_connection.execute("ROLLBACK")
            SQLiteInfra._tx_connection.close()
            SQLiteInfra._tx_connection = None
