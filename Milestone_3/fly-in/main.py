"""CLI entry point for the Fly-in drone routing simulation."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

from fly_in.engine.simulation import SimulationEngine
from fly_in.engine.validator import (
    SimulationValidationError,
    SimulationValidator,
)
from fly_in.parser.map_parser import MapParseError, MapParser
from fly_in.pathfinding.router import DroneRouter, UnsolvableMapError
from fly_in.visualizer.pygame_visualizer import PygameVisualizer


class FlyInApp:
    """Orchestrates parsing, routing, validation, and Pygame visualization."""

    def __init__(self, map_path: Path, show_gui: bool = True) -> None:
        """Configure the application runner.

        Args:
            map_path: Path to the input map file.
            show_gui: Whether to open the interactive Pygame window.
        """
        self._map_path = map_path
        self._show_gui = show_gui

    def execute(self) -> int:
        """Run the full simulation pipeline and return an exit code.

        Returns:
            0 on success, non-zero on handled errors.
        """
        try:
            network = MapParser().parse_file(self._map_path)
            plans = DroneRouter(network).plan_all_drones()
            result = SimulationEngine(network).run(plans)
            SimulationValidator(network).validate(result)
        except MapParseError as exc:
            print(f"Parse error: {exc}", file=sys.stderr)
            return 1
        except UnsolvableMapError as exc:
            print(f"Unsolvable map: {exc}", file=sys.stderr)
            return 1
        except SimulationValidationError as exc:
            print(f"Validation error: {exc}", file=sys.stderr)
            return 1
        except KeyboardInterrupt:
            print("\nSimulation interrupted.", file=sys.stderr)
            return 130
        except Exception as exc:  # noqa: BLE001
            print(f"Unexpected error: {exc}", file=sys.stderr)
            return 1

        print(result.format_output())
        if self._show_gui:
            PygameVisualizer(network, result).run()
        return 0


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse command-line arguments.

    Args:
        argv: Optional list of CLI arguments (defaults to sys.argv[1:]).

    Returns:
        Parsed argparse Namespace.
    """
    arg_parser = argparse.ArgumentParser(
        description="Fly-in: multi-drone network routing simulation."
    )
    arg_parser.add_argument(
        "map_file",
        type=Path,
        help="Path to the drone network map file.",
    )
    arg_parser.add_argument(
        "--no-gui",
        action="store_true",
        help="Print simulation output without launching the Pygame window.",
    )
    return arg_parser.parse_args(argv)


def main() -> int:
    """Entry point for CLI execution."""
    args = parse_args()
    app = FlyInApp(
        map_path=args.map_file,
        show_gui=not args.no_gui,
    )
    return app.execute()


if __name__ == "__main__":
    raise SystemExit(main())
