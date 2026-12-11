"""Real-service integration tests for every backend.

These run only when CLANDESTINO_RUN_INTEGRATION is set (the CI `integration`
job provides the services and the per-backend connection env vars). Locally,
without that flag, the whole module is skipped so `pytest` stays green with no
containers.

Each backend is driven through the full IMigrateRepository contract — create,
exists, register (with checksum + batch), already-executed, get-executed,
checksum, current-batch, last-batch, remove — against a live server.
"""

import asyncio
import os

import pytest

pytestmark = pytest.mark.skipif(
    os.environ.get("CLANDESTINO_RUN_INTEGRATION", "").lower()
    not in ("1", "true", "yes", "on"),
    reason="integration services not available (set CLANDESTINO_RUN_INTEGRATION=1)",
)

NAME = "migration_integration_0001_probe"
CHECKSUM = "abc123def456"


def _load_repository(backend: str):
    if backend == "postgres":
        from clandestino_postgres.repository import PostgresMigrateRepository

        return PostgresMigrateRepository
    if backend == "mongo":
        from clandestino_mongo.repository import MongoMigrateRepository

        return MongoMigrateRepository
    if backend == "elasticsearch":
        from clandestino_elasticsearch.repository import (
            ElasticsearchMigrateRepository,
        )

        return ElasticsearchMigrateRepository
    if backend == "minio":
        from clandestino_minio.repository import MinIOMigrateRepository

        return MinIOMigrateRepository
    if backend == "qdrant":
        from clandestino_qdrant.repository import QdrantMigrateRepository

        return QdrantMigrateRepository
    raise AssertionError(backend)


async def _eventually(check, tries: int = 20, delay: float = 0.5) -> bool:
    """Poll an async predicate, tolerating eventual-consistency backends (ES)."""
    for _ in range(tries):
        if await check():
            return True
        await asyncio.sleep(delay)
    return False


@pytest.mark.parametrize(
    "backend",
    ["postgres", "mongo", "elasticsearch", "minio", "qdrant"],
)
async def test_control_store_lifecycle(backend):
    if backend == "minio" and os.environ.get("MINIO_AVAILABLE", "").lower() not in (
        "1",
        "true",
        "yes",
        "on",
    ):
        pytest.skip("MinIO service not available")
    repo = _load_repository(backend)

    # Clean slate for the probe record (control store may persist across runs).
    if await repo.control_table_exists():
        try:
            await repo.remove_migration_execution(NAME)
        except Exception:
            pass
    else:
        await repo.create_control_table()
    assert await repo.control_table_exists() is True

    await repo.register_migration_execution(NAME, checksum=CHECKSUM, batch=1)

    assert await repo.migration_already_executed(NAME) is True
    assert await repo.get_migration_checksum(NAME) == CHECKSUM

    # Search-backed reads may lag (Elasticsearch near-real-time); poll.
    assert await _eventually(lambda: _contains_name(repo))
    assert await _eventually(lambda: _batch_is_one(repo))

    await repo.remove_migration_execution(NAME)
    assert await _eventually(lambda: _absent(repo))


async def _contains_name(repo) -> bool:
    return NAME in await repo.get_executed_migrations()


async def _batch_is_one(repo) -> bool:
    return await repo.get_current_batch() == 1 and NAME in (
        await repo.get_last_batch_migrations()
    )


async def _absent(repo) -> bool:
    return await repo.migration_already_executed(NAME) is False
