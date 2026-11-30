PYTHON := uv run python
FLAKE8 := uv run flake8
MYPY := uv run mypy
PYTEST := uv run pytest

SRC := main.py fly_in
MAP ?= maps/easy_1.txt

.PHONY: install run debug clean lint lint-strict test

install:
	uv sync

run:
	$(PYTHON) main.py $(MAP)

debug:
	$(PYTHON) -m pdb main.py $(MAP)

lint:
	$(FLAKE8) $(SRC)
	$(MYPY) --warn-return-any --warn-unused-ignores --ignore-missing-imports --disallow-untyped-defs --check-untyped-defs $(SRC)

lint-strict:
	$(FLAKE8) $(SRC)
	$(MYPY) --strict $(SRC)

test:
	$(PYTEST)

clean:
	rm -rf .mypy_cache .pytest_cache .ruff_cache build dist *.egg-info
	find . -type d -name "__pycache__" -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete