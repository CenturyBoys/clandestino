"""Smoke tests: the workspace imports and the public surface is stable."""

import importlib

import pytest


def test_core_imports():
    import clandestino

    assert hasattr(clandestino, "migrate_database")


def test_interfaces_public_surface():
    import clandestino_interfaces as cdti

    assert set(cdti.__all__) == {
        "IMigrateRepository",
        "MigrationStatus",
        "AbstractMigration",
    }


@pytest.mark.parametrize(
    "module",
    [
        "clandestino_postgres",
        "clandestino_mongo",
        "clandestino_elasticsearch",
        "clandestino_sqlite",
        "clandestino_minio",
        "clandestino_qdrant",
    ],
)
def test_backend_imports(module):
    mod = importlib.import_module(module)
    assert mod is not None
