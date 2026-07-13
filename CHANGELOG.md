# Changelog

All notable changes to this project are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
one git tag per course chapter (`ch00`, `ch01`, ...).

## [Unreleased]

### Added

- ch00 - Project scaffold: `pyproject.toml` wiring ruff, mypy (strict), and
  pytest with a 100 percent coverage gate; a `Makefile`; pre-commit hooks; a CI
  workflow; and a single smoke test. The orientation chapter explains the plan.
- ch01 - The membership list: `Member` (address, state, incarnation),
  `MemberState`, and `Membership` with the merge rule that decides whose view
  wins when two nodes disagree.
