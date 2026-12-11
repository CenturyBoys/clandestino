# Security

## Reporting a vulnerability

Please open a private security advisory on the GitHub repository, or email the
maintainer, rather than filing a public issue.

## Trust boundary: migrations are executable code

Clandestino discovers and **imports** every `migration_*.py` file in your
`./migrations` directory and runs its `up()` / `down()` coroutines. A migration
is therefore arbitrary Python executed with the privileges of the process that
runs `cdt`. Treat the `migrations/` directory, and any `./migrations/repository.py`
self-implementation, as trusted source code:

- Keep them under version control and code review.
- Never run `cdt` against a `migrations/` directory you do not control.
- Backends are resolved through the `clandestino.backends` entry point group,
  i.e. from installed packages — only install backend packages you trust.

## Database identifiers and injection

The control table/collection/bucket name is a fixed constant (`clandestino`) and
is never taken from user input, so it is not an injection vector. All migration
*values* (e.g. migration names) are passed as bound query parameters, never
string-interpolated into SQL. If you fork a backend and make the control-table
name configurable, validate/quote the identifier before interpolating it.

## Secrets

Connection strings and credentials are read from environment variables (or a
local `.env`) via `python-decouple`. Keep `.env` out of version control
(`.gitignore` already excludes it) and prefer real environment variables or a
secrets manager in CI/CD.
