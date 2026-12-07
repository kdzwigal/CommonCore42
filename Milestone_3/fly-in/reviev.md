# Fly-in Project Review (`Milestone_3/fly-in`)

Source of truth: `FlyIn.pdf` (Version 3.1).

---

## 1. Blocking Issues (Must Fix Before Submission)

These directly violate mandatory/blocking rules in `FlyIn.pdf`:

1. **Missing root `README.md` (Chapters VIII & X)**
   - There is no `README.md` at `Milestone_3/fly-in/README.md` (only `maps/README.md`).
   - Required contents:
     - Italicized first line: `*This project has been created as part of the 42 curriculum by <login1>[, <login2>[...]].*`
     - `Description` section
     - `Instructions` section (installation, compilation, execution)
     - `Resources` section (classic references + AI usage disclosure specifying which tasks and parts of the project)
     - Detailed description of algorithm choices and implementation strategy
     - Documentation of visual representation features and how they enhance user experience
     - Example input and expected output
     - Written in English

2. **`flake8` and `mypy` failures — Blocking Condition (Chapters III.1, III.2, V)**
   - Even `make lint` (`flake8 main.py fly_in`) currently **fails** (exit code 1) due to `fly_in/visualizer/pygame_visualizer2.py`:
     - Line 83: `E303 too many blank lines (3)`
     - Line 385: `E303 too many blank lines (2)`
   - Running the exact commands required by Chapter III.2 (`flake8 .` and `mypy . ...`) **fails** on:
     - `flyinnn.py`: leftover broken prototype file — 9 `flake8` errors (`E302`, `E305`, `F821 undefined name 'Zone'`) and 1 `mypy` error (`Name "Zone" is not defined` at line 31). Also lacks docstrings.
     - `fly_in/visualizer/pygame_visualizer2.py`: unused duplicate of `fly_in/visualizer/pygame_visualizer.py` (not imported anywhere).
     - `tests/test_parser.py` (line 264): `W292 no newline at end of file`.
   - In `Makefile` (lines 36–42), `lint` and `lint-strict` check `$(SRC)` (`main.py fly_in`) instead of `.` as specified in Chapter III.2 (`flake8 .` and `mypy . --warn-return-any --warn-unused-ignores --ignore-missing-imports --disallow-untyped-defs --check-untyped-defs`).
   - Note: `main.py` and the active `fly_in/` modules themselves pass `mypy --strict` cleanly (0 issues in 16 files).

3. **Unhandled GUI exception in `FlyInApp.execute` (`main.py`, lines 32–62) (Chapter III.1)**
   - `PygameVisualizer(network, result).run()` (lines 60–61) is called **outside** the `try...except` block.
   - Verified in a headless environment (`DISPLAY` / `WAYLAND_DISPLAY` unavailable): after printing the simulation output, the program crashes with an unhandled traceback (`pygame.error: x11 not available`). A `KeyboardInterrupt` during the GUI loop would also crash unhandled.

---

## 2. Allowed Functions, Libraries & Constraints (Chapter V)

| Constraint | Status | Details |
| :--- | :--- | :--- |
| **No graph libraries** (`networkx`, `graphlib`, etc.) | **PASS** | Dependencies in `pyproject.toml` are only `pydantic` (data models/validation) and `pygame-ce` (GUI). Stdlib imports are `argparse`, `collections`, `collections.abc`, `dataclasses`, `enum`, `heapq`, `math`, `os`, `pathlib`, `sys`. All graph, BFS, Dijkstra, Space-Time A*, reservation, simulation, and validation logic is built from scratch. |
| **Python >= 3.10** | **PASS** | Configured in `pyproject.toml` (`>=3.10`) and `[tool.mypy] python_version = "3.10"`. Uses `from __future__ import annotations` consistently. |
| **Completely object-oriented** | **PASS** | All domain logic is encapsulated in classes: `Hub`, `Connection`, `DroneNetwork`, `Drone`, `MapParser`, `ReservationTable`, `DroneRouter`, `SimulationEngine`, `SimulationValidator`, `PygameVisualizer`, `FlyInApp`. Only thin CLI entry wrappers `parse_args` and `main` in `main.py` are module-level functions. |
| **Typesafe (`flake8` + `mypy`)** | **FAIL** | Active codebase is clean under `mypy --strict`, but blocked by `flyinnn.py`, `pygame_visualizer2.py`, and `tests/test_parser.py` as noted above. |

---

## 3. Project Structure & Makefile (Chapters III.2, III.3, X)

- **Package layout** is clean and modular (`models`, `parser`, `pathfinding`, `engine`, `visualizer`).
- **`Makefile`** includes all required targets: `install` (`uv sync`), `run`, `debug` (`python -m pdb`), `clean`, `lint`, and optional `lint-strict`, plus convenience targets (`test`, `easy1..3`, `medium1..3`, `hard1..3`, `challenger`).
- **`.gitignore`** properly excludes `__pycache__/`, `*.py[cod]`, `.venv/`, `.mypy_cache/`, `.pytest_cache/`, etc.
- **Git / cleanliness notes**:
  - `fly_in/__init__.py` is currently untracked in git (`??`). Make sure it is committed when submitting.
  - `flyinnn.py` and `fly_in/visualizer/pygame_visualizer2.py` are dead/duplicate files and should be removed.
  - `Drone.planned_path` in `fly_in/models/drone.py` (line 26) is unused dead code.

---

## 4. Performance Benchmarks & Simulation Correctness (Chapter VII.6 & IX)

All 10 maps shipped with the subject were executed (`main.py <map> --no-gui`) and independently verified by `SimulationValidator` and manual trace:

| Map | Drones | Turns | PDF Optimum | 1.25x Limit | Status | Runtime |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `easy/01_linear_path.txt` | 2 | **4** | 4 | 5.00 | **EXACT** | ~97 ms |
| `easy/02_simple_fork.txt` | 4 | **4** | 4 | 5.00 | **EXACT** | ~93 ms |
| `easy/03_basic_capacity.txt` | 4 | **4** | 4 | 5.00 | **EXACT** | ~96 ms |
| `medium/01_dead_end_trap.txt` | 5 | **8** | 8 | 10.00 | **EXACT** | ~96 ms |
| `medium/02_circular_loop.txt` | 6 | **10** | 10 | 12.50 | **EXACT** | ~99 ms |
| `medium/03_priority_puzzle.txt` | 5 | **6** | 6 | 7.50 | **EXACT** | ~97 ms |
| `hard/01_maze_nightmare.txt` | 8 | **13** | 13 | 16.25 | **EXACT** | ~98 ms |
| `hard/02_capacity_hell.txt` | 12 | **16** | 16 | 20.00 | **EXACT** | ~102 ms |
| `hard/03_ultimate_challenge.txt` | 15 | **26** | 26 | 32.50 | **EXACT** | ~103 ms |
| `challenger/01_the_impossible_dream.txt` | 25 | **43** | 43 | 53.75 | **EXACT (Bonus)** | ~100 ms |

Every single mandatory map **and** the optional Challenger map hit the **exact optimum**, meeting both the mandatory benchmark (<= 1.25x optimum) and the Chapter IX bonus criteria.

---

## 5. Logic, Parser & Edge-Case Audit (Chapters VI & VII)

### What is solid
- **Parser (`MapParser` & `DroneNetwork`)**:
  - Enforces `nb_drones: <positive_integer>` as the first non-comment/non-blank directive.
  - Enforces unique `start_hub:`, unique `end_hub:`, unique zone names without dashes/spaces, integer coordinates (including negatives), valid zone types (`normal`, `blocked`, `restricted`, `priority`), any single-word `color`, positive integer capacities, arbitrary tag ordering in `[...]`, no duplicate metadata keys, and no unknown metadata keys.
  - Ignores `max_drones` on `start_hub` and `end_hub` without raising a validation error (`Hub.effective_capacity`).
  - Rejects forward-referenced connections, duplicate undirected connections (`a-b` and `b-a`), and self-loops (`a-a`).
  - Reports line number and clear cause in `MapParseError`.
  - Properly distinguishes syntactically valid disconnected maps from parse errors (handled by `DroneRouter.check_reachability` -> `UnsolvableMapError`).
  - All 30 unit tests in `tests/test_parser.py` pass.

- **Turn, occupancy, and restricted-zone mechanics (`ReservationTable`, `DroneRouter`, `SimulationEngine`, `SimulationValidator`)**:
  - Simultaneous turn evaluation works correctly: vacating a hub or restricted connection frees capacity on that same turn.
  - Restricted transit (`2` turns) reserves the edge on `start_turn + 1` and destination hub on `start_turn + 2`, frees the connection on the arrival turn, emits `D<ID>-<connection>` then `D<ID>-<zone>`, and never waits on a connection.
  - Verified on edge cases: restricted `end_hub`, blocked `start_hub`, blocked bridge, reverse traversal of bidirectional connections into restricted hubs, and `priority` zone tie-breaking (both first-hop and late-hop, even when normal zones sort alphabetically earlier).
  - Output format matches Chapter VII.5 (`D<ID>-<zone>` / `D<ID>-<connection>`, space-separated per turn, waiting/delivered drones omitted).
  - Scalability check: `03_ultimate_challenge.txt` scaled to `100` drones solves validly in ~281 ms (111 turns).

- **Visual representation (`PygameVisualizer`)**:
  - Renders hub colors from map metadata (with deterministic RGB fallback for arbitrary single-word colors), zone styles (priority gold ring + `P`, restricted dashed red ring + `2T`, blocked cross), live hub/edge `used/cap` badges, smooth drone animation, and interactive controls (`SPACE`, `<-`/`->`, `+/-`, `R`, `Q`/`ESC`).

### Minor Gaps & Edge Cases Worth Noting
- **Non-UTF-8 input files**: `MapParser.parse_file` catches `OSError` but not `UnicodeDecodeError`. In `main.py` it is caught by `except Exception`, so it won't crash the CLI, but callers of `MapParser` directly would get `UnicodeDecodeError` instead of `MapParseError`.
- **Empty metadata brackets `[]`**: `MapParser._split_metadata` silently accepts empty brackets (e.g., `hub: a 0 0 []`). Depending on evaluator strictness, you may want to reject empty brackets.
- **`color=none` in visualizer**: If a map explicitly writes `[color=none]`, `PygameVisualizer._resolve_rgb` hashes `"none"` into a fallback color instead of using default gray `(180, 180, 180)`.
- **Bidirectional arrows in visualizer**: `_draw_connections` draws a one-way arrowhead from `hub_a` to `hub_b` even though connections are bidirectional (this does match the figures in `FlyIn.pdf`, though).
- **Docstring nitpicks (PEP 257)**: Several one-line docstrings in `fly_in/models/network.py` and `fly_in/pathfinding/router.py` have their closing `"""` on the next line.
- **Test coverage**: Only parser/models are covered in `tests/test_parser.py`; there are no automated unit tests for `DroneRouter`, `ReservationTable`, `SimulationEngine`, or `SimulationValidator` (optional per Chapter III.3, since tests are not graded, but helpful).
- **Peer-review defense note**: Because `DroneRouter.plan_all_drones` uses sequential prioritized Space-Time A* (`D1..Dn` greedily against prior reservations), be ready to explain its complexity (`O(N * T * (V + E) * log(T * V))` worst-case), why it cannot deadlock (`start_hub` has unlimited capacity, so any drone can wait and pipeline), and that while it reaches exact optimum on all 10 provided maps, pathological custom topologies could theoretically need conflict-based search (CBS) or min-cost max-flow for guaranteed global optimality.
