import datetime

from clandestino_interfaces import IMigrateRepository
from elasticsearch import NotFoundError

from .infra import ElasticsearchInfra


class ElasticsearchMigrateRepository(IMigrateRepository, ElasticsearchInfra):
    @classmethod
    def get_control_index(cls):
        return "clandestino"

    @classmethod
    async def create_control_table(cls) -> None:
        async with cls.get_client() as es_client:
            await es_client.index(
                index=cls.get_control_index(),
                id="init",
                document={"name": "clandestino init"},
            )

    @classmethod
    async def control_table_exists(cls) -> bool:
        async with cls.get_client() as es_client:
            result = await es_client.indices.exists(index=cls.get_control_index())
            return bool(result)

    @classmethod
    async def register_migration_execution(
        cls, migration_name: str, checksum: str | None = None
    ) -> None:
        async with cls.get_client() as es_client:
            await es_client.index(
                index=cls.get_control_index(),
                id=migration_name,
                document={
                    "name": migration_name,
                    "checksum": checksum,
                    "created_at": str(datetime.datetime.now(datetime.UTC)),
                },
            )

    @classmethod
    async def get_migration_checksum(cls, migration_name: str) -> str | None:
        async with cls.get_client() as es_client:
            try:
                result = await es_client.get(
                    index=cls.get_control_index(),
                    id=migration_name,
                )
            except NotFoundError:
                return None
        return result["_source"].get("checksum")

    @classmethod
    async def remove_migration_execution(cls, migration_name: str) -> None:
        async with cls.get_client() as es_client:
            await es_client.delete(
                index=cls.get_control_index(),
                id=migration_name,
            )

    @classmethod
    async def migration_already_executed(cls, migration_name: str) -> bool:
        async with cls.get_client() as es_client:
            try:
                result = await es_client.get(
                    index=cls.get_control_index(),
                    id=migration_name,
                )
                return bool(result)
            except NotFoundError:
                return False

    @classmethod
    async def get_executed_migrations(cls) -> list[str]:
        async with cls.get_client() as es_client:
            response = await es_client.search(
                index=cls.get_control_index(),
                size=10000,
                query={"match_all": {}},
            )
        documents = [
            hit["_source"] for hit in response["hits"]["hits"] if hit["_id"] != "init"
        ]
        documents.sort(key=lambda document: document.get("created_at", ""))
        return [document["name"] for document in documents]
