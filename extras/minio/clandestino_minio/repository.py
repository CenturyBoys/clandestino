import io
import json

from clandestino_interfaces import IMigrateRepository
from miniopy_async.error import S3Error

from .infra import MinioInfra


class MinIOMigrateRepository(IMigrateRepository, MinioInfra):
    @classmethod
    def get_control_bucket(cls):
        return "clandestino"

    @classmethod
    async def create_control_table(cls) -> None:
        control_bucket = cls.get_control_bucket()
        async with cls.get_client() as client:
            await client.make_bucket(control_bucket)

    @classmethod
    async def control_table_exists(cls) -> bool:
        control_bucket = cls.get_control_bucket()
        async with cls.get_client() as client:
            exits = await client.bucket_exists(control_bucket)
            return bool(exits)

    @classmethod
    async def register_migration_execution(
        cls,
        migration_name: str,
        checksum: str | None = None,
        batch: int | None = None,
    ) -> None:
        control_bucket = cls.get_control_bucket()
        body = json.dumps({"checksum": checksum, "batch": batch}).encode("utf-8")
        async with cls.get_client() as client:
            await client.put_object(
                control_bucket,
                migration_name,
                io.BytesIO(body),
                len(body),
            )

    @classmethod
    async def _read_record(cls, client, migration_name: str) -> dict | None:
        try:
            response = await client.get_object(cls.get_control_bucket(), migration_name)
            data = await response.read()
        except S3Error as error:
            if error.code in ("NoSuchKey", "NoSuchObject"):
                return None
            raise
        text = data.decode("utf-8")
        if not text:
            return {}
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            # Legacy object written before JSON metadata: body was the checksum.
            return {"checksum": text, "batch": None}

    @classmethod
    async def get_migration_checksum(cls, migration_name: str) -> str | None:
        async with cls.get_client() as client:
            record = await cls._read_record(client, migration_name)
        return record.get("checksum") if record else None

    @classmethod
    async def get_current_batch(cls) -> int:
        names = await cls.get_executed_migrations()
        async with cls.get_client() as client:
            batches = []
            for name in names:
                record = await cls._read_record(client, name)
                if record and record.get("batch") is not None:
                    batches.append(record["batch"])
        return max(batches) if batches else 0

    @classmethod
    async def get_last_batch_migrations(cls) -> list[str]:
        last_batch = await cls.get_current_batch()
        if last_batch == 0:
            return []
        names = await cls.get_executed_migrations()
        async with cls.get_client() as client:
            result = []
            for name in names:
                record = await cls._read_record(client, name)
                if record and record.get("batch") == last_batch:
                    result.append(name)
        return result

    @classmethod
    async def remove_migration_execution(cls, migration_name: str) -> None:
        control_bucket = cls.get_control_bucket()
        async with cls.get_client() as client:
            await client.remove_object(control_bucket, migration_name)

    @classmethod
    async def migration_already_executed(cls, migration_name: str) -> bool:
        control_bucket = cls.get_control_bucket()
        async with cls.get_client() as client:
            try:
                await client.stat_object(control_bucket, migration_name)
                return True
            except S3Error as error:
                if error.code in ("NoSuchKey", "NoSuchObject"):
                    return False
                raise

    @classmethod
    async def get_executed_migrations(cls) -> list[str]:
        control_bucket = cls.get_control_bucket()
        async with cls.get_client() as client:
            objects = [
                obj async for obj in client.list_objects(control_bucket, recursive=True)
            ]
        objects.sort(key=lambda obj: obj.last_modified)
        return [obj.object_name for obj in objects]
