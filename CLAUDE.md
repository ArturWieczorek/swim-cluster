# CLAUDE.md

Guidance for working in this repository.

## What this is

A teaching repository: a SWIM gossip membership tool built as a test-driven
course. The git history is the lesson plan. Each chapter is one commit tagged
`chNN` with a matching `chapters/NN-*/README.md`.

## Ground rules

- Keep it beginner-friendly. Prefer clear, small steps over clever code.
- Test-driven: write or update the failing test first, then the code.
- Every chapter must leave `make check` (lint, type check, unit tests) green.
- One chapter per commit, tagged `chNN`. Do not squash chapters together.
- Standard library only. A membership protocol is small messages on a socket,
  and `socket`, `struct`, `threading`, and `http.server` are all we need. Do not
  add a runtime dependency.
- Tests never open real sockets in `make check`. The deterministic core is
  driven by a fake clock and a fake transport. Anything that touches the network
  or a live cluster is marked `integration` and runs only with
  `make test-integration`.
- Tests never sleep on the real clock. Inject the fake clock from `clock.py`.
- Plain ASCII only. No em dashes anywhere (prose, comments, commit messages);
  use " - " or a comma instead.

## Commands

```bash
make install            # editable install with dev tools
make fmt                # ruff format
make lint               # ruff check --fix
make type               # mypy (strict)
make test               # pytest, unit tests only, with coverage
make test-integration   # the tests that open real sockets or need a cluster
make check              # lint + type + unit tests, same as CI
```

## Layout

- `src/swimcluster/` - the package, roughly one module per chapter.
- `tests/` - one test module per source module.
- `chapters/` - the written course, one folder per chapter.
- `web/` - the single-file browser dashboard (from chapter 10).
