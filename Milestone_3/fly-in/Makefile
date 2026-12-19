PYTHON := uv run python
FLAKE8 := uv run flake8
MYPY := uv run mypy
PYTEST := uv run pytest

SRC := main.py fly_in
MAP ?= maps/easy/01_linear_path.txt
FLAGS ?=

MAP_EASY1 := maps/easy/01_linear_path.txt
MAP_EASY2 := maps/easy/02_simple_fork.txt
MAP_EASY3 := maps/easy/03_basic_capacity.txt
MAP_MEDIUM1 := maps/medium/01_dead_end_trap.txt
MAP_MEDIUM2 := maps/medium/02_circular_loop.txt
MAP_MEDIUM3 := maps/medium/03_priority_puzzle.txt
MAP_HARD1 := maps/hard/01_maze_nightmare.txt
MAP_HARD2 := maps/hard/02_capacity_hell.txt
MAP_HARD3 := maps/hard/03_ultimate_challenge.txt
MAP_CHALLENGER1 := maps/challenger/01_the_impossible_dream.txt
SUBJECT := maps/new/subject.txt

.PHONY: install run debug clean lint lint-strict test \
	easy1 easy2 easy3 \
	medium1 medium2 medium3 \
	hard1 hard2 hard3 \
	challenger challenger1

install:
	uv sync

run:
	$(PYTHON) main.py $(MAP) $(FLAGS)

debug:
	$(PYTHON) -m pdb main.py $(MAP) $(FLAGS)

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

easy1:
	$(PYTHON) main.py $(MAP_EASY1) $(FLAGS)

easy2:
	$(PYTHON) main.py $(MAP_EASY2) $(FLAGS)

easy3:
	$(PYTHON) main.py $(MAP_EASY3) $(FLAGS)

medium1:
	$(PYTHON) main.py $(MAP_MEDIUM1) $(FLAGS)

medium2:
	$(PYTHON) main.py $(MAP_MEDIUM2) $(FLAGS)

medium3:
	$(PYTHON) main.py $(MAP_MEDIUM3) $(FLAGS)

hard1:
	$(PYTHON) main.py $(MAP_HARD1) $(FLAGS)

hard2:
	$(PYTHON) main.py $(MAP_HARD2) $(FLAGS)

hard3:
	$(PYTHON) main.py $(MAP_HARD3) $(FLAGS)

challenger challenger1:
	$(PYTHON) main.py $(MAP_CHALLENGER1) $(FLAGS)

subject:
	$(PYTHON) main.py $(SUBJECT) $(FLAGS)
