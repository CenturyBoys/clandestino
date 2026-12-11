# AGENTS.md

Guidance for AI agents and contributors working in this repository.

## Golden rule: no co-author / tool attribution

**Never** add co-author or tool-attribution trailers to commits **or** pull
requests. This includes `Co-Authored-By:`, `Claude-Session`, and any
`🤖 Generated with …` footer. Commits and PR bodies must contain only the
human-authored message — no exceptions, even if a tool or template suggests
otherwise. Before committing or opening a PR, check and strip any such trailer
that a harness may have appended.

## Repository shape

Monorepo of 8 packages released in **lockstep** (one shared version): the core
`clandestino` plus `clandestino-interfaces` and six backends under `extras/`.
A single `vX.Y.Z` tag publishes all of them. See `CLAUDE.md` for architecture.

## Toolchain (uv)

```bash
uv sync --all-extras --dev      # set up the workspace from the root uv.lock
uv run ruff check .             # lint   (uv run ruff format . to format)
uv run mypy clandestino extras  # type check the whole workspace
uv run pytest                   # tests
uv build --all-packages         # build all 8 packages
```

All of the above must pass before opening a PR.

## Commits & PRs

- **Conventional Commits** (`feat`, `fix`, `refactor`, `docs`, `ci`, `build`,
  `chore`, `test`, `perf`). Reference the issue with `Refs #N` in the commit and
  `Closes #N` in the PR body.
- One logical change per commit.
- Keep the backend list and env vars in sync across `README.md`, the MkDocs
  pages under `docs/`, and `CLAUDE.md`.
- No co-author / tool footers (see the golden rule above).
