# Convenience targets for the course. Run `make help` to see them all.
# These assume a virtual environment. Create one with:
#   python3 -m venv .venv && source .venv/bin/activate

.PHONY: help install fmt lint type test test-integration check run monitor clean

help:  ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "  %-16s %s\n", $$1, $$2}'

install:  ## Install the package and dev tools in editable mode
	pip install -e ".[dev]"

fmt:  ## Format the code with ruff
	ruff format src tests

lint:  ## Lint the code with ruff (autofix where safe)
	ruff check --fix src tests

type:  ## Type-check with mypy (strict)
	mypy

test:  ## Run the unit test suite with coverage
	pytest -m "not integration"

test-integration:  ## Run the tests that open real sockets or need a cluster
	pytest -m integration --no-cov

check: lint type test  ## Run lint, type check, and unit tests (what CI runs)

run:  ## Show the command-line help (available from chapter 10)
	swim-cluster --help

monitor:  ## Watch a running local Cardano testnet (available from chapter 10)
	swim-cluster monitor

clean:  ## Remove caches and build artifacts
	rm -rf .pytest_cache .mypy_cache .ruff_cache htmlcov .coverage coverage.xml
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
