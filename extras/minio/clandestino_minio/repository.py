import io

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
        cls, migration_name: str, checksum: str | None = None
    ) -> None:
        control_bucket = cls.get_control_bucket()
        body = (checksum or "").encode("utf-8")
        async with cls.get_client() as client:
            await client.put_object(
                control_bucket,
                migration_name,
                io.BytesIO(body),
                len(body),
            )

    @classmethod
    async def get_migration_checksum(cls, migration_name: str) -> str | None:
        control_bucket = cls.get_control_bucket()
        async with cls.get_client() as client:
            try:
                response = await client.get_object(control_bucket, migration_name)
                data = await response.read()
            except S3Error as error:
                if error.code in ("NoSuchKey", "NoSuchObject"):
                    return None
                raise
        text = data.decode("utf-8")
        return text or None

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
