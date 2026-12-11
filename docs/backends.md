# Backends

Each backend is an independently installable package, discovered at runtime
through the `clandestino.backends` entry point group. Installing the extra is
all it takes — the core never imports backends by name.

| Backend | Extra | Environment variables |
|---|---|---|
| PostgreSQL | `postgres` | `CLANDESTINO_POSTGRES_CONNECTION_STRING` |
| MongoDB | `mongo` | `CLANDESTINO_MONGO_CONNECTION_STRING` |
| Elasticsearch | `elasticsearch` | `CLANDESTINO_ELASTICSEARCH_CONNECTION_STRING` |
| SQLite | `sqlite` | `CLANDESTINO_SQLITE_DB_PATH` |
| MinIO | `minio` | `CLANDESTINO_BUCKET_CONNECTION_STRING`, `CLANDESTINO_BUCKET_ACCESS_KEY`*, `CLANDESTINO_BUCKET_SECRET_KEY`* |
| Qdrant | `qdrant` | `CLANDESTINO_QDRANT_CONNECTION_STRING`, `CLANDESTINO_QDRANT_API_KEY`* |

`*` optional.

Select the active backend with `CLANDESTINO_MIGRATION_REPO`, e.g. `POSTGRES`,
`MONGO`, `ELASTICSEARCH`, `SQLITE`, `MINIO`, `QDRANT` (case-insensitive).

## Control store

Every backend keeps a control store named `clandestino` (a table, collection,
index, or bucket depending on the backend) with one record per applied
migration. The presence of a record means "already applied".

## Capabilities

| Capability | Postgres | SQLite | Mongo | Elasticsearch | MinIO | Qdrant |
|---|---|---|---|---|---|---|
| Applied-order tracking | ✅ | ✅ | ✅ | ✅ | ✅ (by mtime) | ✅ |
| Checksums & drift | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Batch grouping | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Transactional migrations | ✅ | ✅ | — | — | — | — |
| Cross-process lock | ✅ advisory | — | — | — | — | — |

!!! note
    Only SQLite is exercised end-to-end in CI; the other backends implement the
    same contract and are reviewed, not live-tested. Transactional migrations
    require a backend with real transactions (SQLite, Postgres).
