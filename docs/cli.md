# CLI

The `cdt` command is built on [Typer](https://typer.tiangolo.com/). Run
`cdt --help` for the full list; none of the commands requires a configured
backend just to show help.

| Command | Description |
|---|---|
| `cdt migrate` | Apply all pending migrations. |
| `cdt migrate --step N` | Apply only the next `N` pending migrations. |
| `cdt status` | Show applied vs pending migrations, cross-checking the files on disk against the control table. |
| `cdt list` | List migration files in `./migrations`. |
| `cdt rollback` | Roll back the most recently applied migration (per the control table). |
| `cdt rollback --step N` | Roll back the last `N` applied migrations, newest first. |
| `cdt rollback --batch` | Roll back the entire most recent batch (one `migrate` run). |
| `cdt rollback --yes` | Skip the confirmation prompt (use in CI). |
| `cdt create NAME --type BACKEND` | Scaffold a new migration from a backend template. |
| `cdt create NAME --seed` | Scaffold a data seed in `./seeds`. |
| `cdt seed` | Run data seeds (see [Seeds](seeds.md); needs `CLANDESTINO_ALLOW_SEED`). |
| `cdt backends` | List installed backends (discovered via entry points). |

## Ordering

Migrations run in a deterministic, sorted order by filename. Because filenames
are `migration_<UTC-timestamp>_<name>.py`, lexical order equals chronological
order.

## Rollback uses the control table

`rollback` targets the migrations recorded as applied in the database (most
recent first), **not** whatever file happens to be last on disk. If an applied
migration's file is missing it is reported and skipped.

## Concurrency

On backends that support it (Postgres), the run takes a cross-process lock so
two deploys migrating at once serialize instead of racing.

## Transactions

Where the backend supports it (SQLite, Postgres), each migration runs inside a
transaction: if `up()` fails, the change **and** the control-table record are
rolled back atomically, leaving no partial state. Other backends fall back to a
best-effort `down()` on failure.

## Checksums & drift

Each migration's file is hashed (sha256) when applied. `cdt status` flags an
applied migration as **CHANGED since** if its file no longer matches what was
recorded — a guard against editing a migration after it has run.

## Batches

Every migration applied in one `cdt migrate` run shares a batch number.
`cdt rollback --batch` undoes the whole most-recent batch, while
`cdt rollback --step N` undoes the last N applied migrations individually.

## Home screen

Running `cdt` with no command shows a welcome screen: the configured backend
(from the environment), how many migration files are on disk, and the installed
backends. It reads only the environment and the filesystem — it never opens a
database connection, so it is safe to run anywhere.
