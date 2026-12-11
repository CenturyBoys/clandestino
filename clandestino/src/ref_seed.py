class Seed:
    """A data seed.

    By default `cdt seed` runs every seed on each invocation, so write `run`
    idempotently (upsert / insert-if-absent). Use `cdt seed --once` to track
    seeds in the control store and run each only a single time.
    """

    async def run(self) -> None:
        """Populate data. Manage your own database connection here."""
        pass
