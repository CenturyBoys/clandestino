import datetime

from clandestino_interfaces import IMigrateRepository

from .infra import MongoInfra


class MongoMigrateRepository(IMigrateRepository, MongoInfra):
    @classmethod
    def get_control_collection(cls):
        return "clandestino"

    @classmethod
    async def create_control_table(cls) -> None:
        control_collection = cls.get_control_collection()
        query = {"name": "clandestino init"}
        async with cls.get_database() as database:
            collection = database[control_collection]
            await collection.insert_one(query)

    @classmethod
    async def control_table_exists(cls) -> bool:
        control_collection = cls.get_control_collection()
        async with cls.get_database() as database:
            collections = await database.list_collection_names()
            return control_collection in collections

    @classmethod
    async def register_migration_execution(
        cls, migration_name: str, checksum: str | None = None
    ) -> None:
        control_collection = cls.get_control_collection()
        query = {
            "name": migration_name,
            "checksum": checksum,
            "created_at": datetime.datetime.now(datetime.UTC),
        }
        async with cls.get_database() as database:
            collection = database[control_collection]
            await collection.insert_one(query)

    @classmethod
    async def get_migration_checksum(cls, migration_name: str) -> str | None:
        control_collection = cls.get_control_collection()
        async with cls.get_database() as database:
            collection = database[control_collection]
            result = await collection.find_one({"name": migration_name})
        return result.get("checksum") if result else None

    @classmethod
    async def remove_migration_execution(cls, migration_name: str) -> None:
        control_collection = cls.get_control_collection()
        query = {"name": migration_name}
        async with cls.get_database() as database:
            collection = database[control_collection]
            await collection.delete_one(query)

    @classmethod
    async def migration_already_executed(cls, migration_name: str) -> bool:
        control_collection = cls.get_control_collection()
        query = {"name": migration_name}
        async with cls.get_database() as database:
            collection = database[control_collection]
            result = await collection.find_one(query)
            return bool(result)

    @classmethod
    async def get_executed_migrations(cls) -> list[str]:
        control_collection = cls.get_control_collection()
        async with cls.get_database() as database:
            collection = database[control_collection]
            cursor = collection.find({"name": {"$ne": "clandestino init"}}).sort(
                "created_at", 1
            )
            return [document["name"] async for document in cursor]
