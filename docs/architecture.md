# Architecture

## Migrate flow

What happens when you run `cdt migrate`:

```mermaid
flowchart TD
    A[cdt migrate] --> B[discover ./migrations<br/>sorted deterministically]
    B --> C[load repository<br/>self-impl or backend]
    C --> D[acquire migration lock]
    D --> E[read applied names<br/>from control table]
    E --> F{for each pending}
    F -->|already applied| G[skip ⏭️]
    F -->|not applied| H[run up]
    H --> I[record in control table ✅]
    F -->|all done| J[release lock]
    G --> F
    I --> F
```

`rollback` is the mirror image: it reads the applied migrations from the
control table (newest first), takes `--step N`, and runs each `down()`.

## Backend discovery

The core never imports a backend by name. Backends register themselves through
the `clandestino.backends` entry point group, so installing a package is enough
to make it available. A local `./migrations/repository.py` wins over everything.

```mermaid
flowchart LR
    CORE[clandestino core] -->|entry points:<br/>clandestino.backends| REG[(installed backends)]
    REG --> P[postgres]
    REG --> M[mongo]
    REG --> S[sqlite]
    REG --> E[elasticsearch]
    REG --> I[minio]
    REG --> Q[qdrant]
    SELF[./migrations/repository.py] -. takes precedence .-> CORE
```

See [Self-implementation](self-implementation.md) to plug in your own storage,
and [Backends](backends.md) for the per-backend capabilities.
