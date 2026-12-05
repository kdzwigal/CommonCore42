"""Simulation engine converting planned paths into turn-by-turn output."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from fly_in.models.network import DroneNetwork
from fly_in.pathfinding.reservations import PathStep


@dataclass(frozen=True)
class DroneMove:
    """Single drone movement emitted within a simulation turn.

    Attributes:
        drone_id: 1-based drone identifier.
        target: Destination hub name or restricted connection name.
        is_transit: True if the drone is mid-flight toward a restricted hub.
    """

    drone_id: int
    target: str
    is_transit: bool = False

    @property
    def formatted(self) -> str:
        """Return movement token in required 'D<ID>-<target>' format."""
        return f"D{self.drone_id}-{self.target}"


@dataclass(frozen=True)
class TurnRecord:
    """All drone movements occurring simultaneously in a single turn."""

    turn: int
    moves: tuple[DroneMove, ...]

    @property
    def line(self) -> str:
        """Return space-separated movements line for this turn."""
        return " ".join(move.formatted for move in self.moves)


@dataclass(frozen=True)
class SimulationResult:
    """Complete turn-by-turn transcript of a finished simulation."""

    turns: tuple[TurnRecord, ...]

    @property
    def total_turns(self) -> int:
        """Return total number of simulation turns."""
        return len(self.turns)

    def format_output(self) -> str:
        """Return full multi-line simulation output."""
        return "\n".join(record.line for record in self.turns)


class SimulationEngine:
    """Builds a synchronized turn-by-turn simulation from planned paths."""

    def __init__(self, network: DroneNetwork) -> None:
        """Initialize the simulation engine for a validated network.

        Args:
            network: Static drone network.
        """
        self._network = network

    def run(self, plans: dict[int, list[PathStep]]) -> SimulationResult:
        """Convert per-drone path plans into ordered simulation turns.

        Args:
            plans: Mapping of 1-based drone_id to its list of PathStep items.

        Returns:
            SimulationResult containing all turns and movements.

        Raises:
            ValueError: If plans do not match the expected drone count.
        """
        expected_ids = set(range(1, self._network.nb_drones + 1))
        if set(plans.keys()) != expected_ids:
            raise ValueError(
                f"Expected plans for {self._network.nb_drones} drones, "
                f"got {len(plans)}."
            )

        turn_buckets: dict[int, list[DroneMove]] = defaultdict(list)
        max_turn = 0

        for drone_id in sorted(plans):
            for step in plans[drone_id]:
                if step.turn > max_turn:
                    max_turn = step.turn
                if step.is_wait:
                    continue

                if step.transit_connection is not None:
                    turn_buckets[step.turn - 1].append(
                        DroneMove(
                            drone_id=drone_id,
                            target=step.transit_connection,
                            is_transit=True,
                        )
                    )
                turn_buckets[step.turn].append(
                    DroneMove(
                        drone_id=drone_id,
                        target=step.target_hub,
                        is_transit=False,
                    )
                )

        records = tuple(
            TurnRecord(
                turn=turn_idx,
                moves=tuple(
                    sorted(
                        turn_buckets.get(turn_idx, []),
                        key=lambda move: move.drone_id,
                    )
                ),
            )
            for turn_idx in range(1, max_turn + 1)
        )
        return SimulationResult(turns=records)
