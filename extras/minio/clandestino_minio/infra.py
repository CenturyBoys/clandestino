import os

from contextlib import asynccontextmanager

from decouple import AutoConfig
from miniopy_async import Minio

config = AutoConfig(search_path=os.getcwd())


class MinioInfra:
    __client: Minio | None = None

    @classmethod
    def __get_client(cls) -> Minio:
        if cls.__client is None:
            _bucket_url: str = config("CLANDESTINO_BUCKET_CONNECTION_STRING")
            _access_key: str | None = config(
                "CLANDESTINO_BUCKET_ACCESS_KEY", default=None
            )
            _secret_key: str | None = config(
                "CLANDESTINO_BUCKET_SECRET_KEY", default=None
            )
            cls.__client = Minio(
                _bucket_url,
                _access_key,
                _secret_key,
                secure=_bucket_url.startswith("https"),
            )
        return cls.__client

    @classmethod
    @asynccontextmanager
    async def get_client(cls) -> Minio:
        try:
            yield cls.__get_client()
        except Exception as e:
            print(f"{cls.__class__}::get_client")
            raise e
