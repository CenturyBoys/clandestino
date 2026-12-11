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
| `cdt rollback --yes` | Skip the confirmation prompt (use in CI). |
| `cdt create NAME --type BACKEND` | Scaffold a new migration from a backend template. |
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

## Home screen

Running `cdt` with no command shows a welcome screen: the configured backend
(from the environment), how many migration files are on disk, and the installed
backends. It reads only the environment and the filesystem — it never opens a
database connection, so it is safe to run anywhere.
