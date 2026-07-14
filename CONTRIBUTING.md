# Contributing

Thanks for your interest. This repository is primarily a **test-driven teaching
course**: its git history is the lesson plan, one chapter per commit tagged
`chNN`. Contributions are welcome, especially fixes, clearer explanations, and
well-scoped extensions.

Please read [AGENTS.md](AGENTS.md) first - it is the single source of context for
the project (architecture, conventions, and the ground rules below in full).

## Development setup

You need Python 3.12 or newer.

```bash
python3 -m venv .venv
source .venv/bin/activate
make install          # editable install with dev tools
pre-commit install    # run the checks automatically before each commit
```

## The checks

Every change must leave `make check` green:

```bash
make fmt              # ruff format
make lint             # ruff check --fix
make type             # mypy (strict)
make test             # unit tests with the 100% coverage gate
make check            # all of the above, exactly what CI runs
make test-integration # tests that open real sockets or need a cluster (run locally)
```

CI runs `make check` on Python 3.12 and 3.13 for every pull request.

## Ground rules

- **Test first.** Write or update the failing test, then the code.
- **Keep the coverage gate at 100 percent** on the deterministic core. New code
  that only touches the outside world (sockets, threads, servers) goes in a thin
  module added to the `omit` list in `pyproject.toml`, with a comment saying why,
  and is covered by an `integration`-marked test.
- **Standard library only** for runtime code - no new runtime dependencies.
- **Plain ASCII, no em dashes** anywhere (prose, comments, commit messages); use
  " - " or a comma. No AI-assistant attribution in commits.
- **Type hints and Google-style docstrings** on public functions and modules.

## Pull requests

Keep PRs focused. Explain what changed and why, and make sure `make check`
passes. If your change adds a self-contained feature, consider adding it as a new
chapter (a `chapters/NN-*/README.md` plus one commit) and updating `PROGRESS.md`,
`CHANGELOG.md`, and the chapter table in `README.md`.
