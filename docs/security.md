# Security

!!! warning "Migrations are executable code"
    Clandestino imports and runs every `migration_*.py` in `./migrations`. A
    migration is arbitrary Python executed with the privileges of the `cdt`
    process. Keep `migrations/` under version control and review, and never run
    `cdt` against a directory you don't control.

## Identifiers and injection

The control store name is the fixed constant `clandestino` and is never taken
from user input. All migration values are passed as bound query parameters,
never string-interpolated into SQL.

## Secrets

Connection strings and credentials come from environment variables (or a local
`.env`, read with `python-decouple`). Keep `.env` out of version control and
prefer real environment variables or a secrets manager in CI/CD.

The full policy lives in
[`SECURITY.md`](https://github.com/CenturyBoys/clandestino/blob/main/SECURITY.md).
