# Seeds

Seeds populate data, kept separate from the schema migrations. They live in
`./seeds` as `seed_*.py` files, each exposing a `Seed` class with an async
`run()`:

```python
class Seed:
    async def run(self) -> None:
        # Manage your own database connection and insert data here.
        ...
```

Scaffold one with:

```bash
cdt create reference_countries --seed   # -> ./seeds/seed_<ts>_reference_countries.py
```

## Running

```bash
export CLANDESTINO_ALLOW_SEED=1
cdt seed            # run every seed, in filename order
cdt seed --once     # run each seed only once (tracked in the control store)
```

- **Default (`cdt seed`)** runs every seed on each invocation — write `run`
  idempotently (upsert / insert-if-absent).
- **`--once`** records each applied seed under a `seed:` key in the control
  store and skips ones already run, like a migration.

## Safety gate

Seeding refuses to run unless `CLANDESTINO_ALLOW_SEED` is set to a truthy value
(`1`, `true`, `yes`, `on`). Without it the command exits non-zero and touches
nothing — a guard against seeding production by accident.

## Ordering and relationships

Clandestino is not an ORM and does not know your schema. A seed that inserts
rows referencing other tables simply needs to run **after** the migrations that
created them — ordering is your responsibility, exactly as with migrations.
Run `cdt migrate` first, then `cdt seed`.
