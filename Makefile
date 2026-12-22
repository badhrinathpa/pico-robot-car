SRC := contracts/src
PY_PATHS := $(SRC) tests scripts

.PHONY: sync fmt lint type test cc arch snapshots check

sync:
	uv sync --all-packages

fmt:
	uv run ruff check --fix $(PY_PATHS)
	uv run black $(PY_PATHS)

lint:
	uv run ruff check $(PY_PATHS)
	uv run black --check $(PY_PATHS)

type:
	uv run mypy $(PY_PATHS)

test:
	uv run pytest --cov --cov-report=term-missing

# Radon grade A everywhere (CC <= 5); MI >= 75 unless exempted with a written
# justification in [tool.pico.mi] (pyproject.toml).
cc:
	uv run xenon --max-absolute A --max-modules A --max-average A $(SRC) scripts
	uv run python scripts/check_mi.py $(SRC)

arch:
	uv run lint-imports

# Regenerate JSON-schema snapshots. Only after bumping CONTRACT_VERSION.
snapshots:
	uv run python scripts/snapshot_schemas.py

check: lint type test cc arch
