import datetime
import hashlib
import uuid

from clandestino_interfaces import IMigrateRepository
from qdrant_client.http.models import MatchValue
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    PointStruct,
    VectorParams,
)

from .infra import QdrantInfra


class QdrantMigrateRepository(IMigrateRepository, QdrantInfra):
    @classmethod
    def get_control_collection(cls):
        return "clandestino"

    @classmethod
    async def create_control_table(cls) -> None:
        control_collection = cls.get_control_collection()
        async with cls.get_client() as client:
            await client.create_collection(
                collection_name=control_collection,
                vectors_config=VectorParams(size=1, distance=Distance.COSINE),
            )

    @classmethod
    async def control_table_exists(cls) -> bool:
        control_collection = cls.get_control_collection()
        async with cls.get_client() as client:
            try:
                await client.get_collection(collection_name=control_collection)
                return True
            except Exception:
                return False

    @staticmethod
    def hash_name(name: str):
        hash_object = hashlib.sha256(name.encode("utf-8"))
        hex_dig = hash_object.hexdigest()[:32]
        return str(uuid.UUID(hex=hex_dig))

    @classmethod
    async def register_migration_execution(
        cls, migration_name: str, checksum: str | None = None
    ) -> None:
        control_collection = cls.get_control_collection()
        async with cls.get_client() as client:
            await client.upsert(
                collection_name=control_collection,
                points=[
                    PointStruct(
                        id=cls.hash_name(migration_name),
                        vector=[1.0],
                        payload={
                            "name": migration_name,
                            "checksum": checksum,
                            "created_at": str(datetime.datetime.now(datetime.UTC)),
                        },
                    )
                ],
            )

    @classmethod
    async def remove_migration_execution(cls, migration_name: str) -> None:
        control_collection = cls.get_control_collection()
        async with cls.get_client() as client:
            await client.delete(
                collection_name=control_collection,
                points_selector=[cls.hash_name(migration_name)],
            )

    @classmethod
    async def migration_already_executed(cls, migration_name: str) -> bool:
        control_collection = cls.get_control_collection()
        async with cls.get_client() as client:
            result = await client.search(  # type: ignore[attr-defined]
                collection_name=control_collection,
                query_filter=Filter(
                    must=[
                        FieldCondition(
                            key="name",
                            match=MatchValue(
                                value=migration_name,
                            ),
                        )
                    ]
                ),
                query_vector=[1],
                limit=1,
            )
            return bool(result)

    @classmethod
    async def get_executed_migrations(cls) -> list[str]:
        control_collection = cls.get_control_collection()
        async with cls.get_client() as client:
            points, _ = await client.scroll(
                collection_name=control_collection,
                limit=10000,
                with_payload=True,
                with_vectors=False,
            )
        documents = [point.payload for point in points if point.payload]
        documents.sort(key=lambda document: document.get("created_at", ""))
        return [document["name"] for document in documents]

    @classmethod
    async def get_migration_checksum(cls, migration_name: str) -> str | None:
        control_collection = cls.get_control_collection()
        async with cls.get_client() as client:
            points = await client.retrieve(
                collection_name=control_collection,
                ids=[cls.hash_name(migration_name)],
                with_payload=True,
                with_vectors=False,
            )
        if not points or not points[0].payload:
            return None
        return points[0].payload.get("checksum")
