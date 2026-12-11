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
        cls,
        migration_name: str,
        checksum: str | None = None,
        batch: int | None = None,
    ) -> None:
        async with cls.get_client() as es_client:
            await es_client.index(
                index=cls.get_control_index(),
                id=migration_name,
                document={
                    "name": migration_name,
                    "checksum": checksum,
                    "batch": batch,
                    "created_at": str(datetime.datetime.now(datetime.UTC)),
                },
            )

    @classmethod
    async def _all_records(cls) -> list[dict]:
        async with cls.get_client() as es_client:
            response = await es_client.search(
                index=cls.get_control_index(),
                size=10000,
                query={"match_all": {}},
            )
        return [
            hit["_source"] for hit in response["hits"]["hits"] if hit["_id"] != "init"
        ]

    @classmethod
    async def get_current_batch(cls) -> int:
        batches = [
            r["batch"] for r in await cls._all_records() if r.get("batch") is not None
        ]
        return max(batches) if batches else 0

    @classmethod
    async def get_last_batch_migrations(cls) -> list[str]:
        last_batch = await cls.get_current_batch()
        if last_batch == 0:
            return []
        records = [r for r in await cls._all_records() if r.get("batch") == last_batch]
        records.sort(key=lambda r: r.get("created_at", ""))
        return [r["name"] for r in records]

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
