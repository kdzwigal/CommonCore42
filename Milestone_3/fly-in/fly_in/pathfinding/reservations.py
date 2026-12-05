"""Space-time occupancy tracking for hubs and connections."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from fly_in.models.network import Connection, DroneNetwork


@dataclass(frozen=True)
class PathStep:
    """Single scheduled transition for a drone.

    Attributes:
        turn: Turn number when this action completes (1-based).
        target_hub: Hub occupied at the end of this step.
        transit_connection: Connection name if entering a restricted zone
            (emitted at turn - 1), otherwise None.
        is_wait: True when the drone stays in its current hub.
    """

    turn: int
    target_hub: str
    transit_connection: str | None = None
    is_wait: bool = False


class ReservationTable:
    """Tracks per-turn occupancy of hubs and bidirectional connections."""

    def __init__(self, network: DroneNetwork) -> None:
        """Initialize empty reservation counters for a network.

        Args:
            network: Validated static drone network.
        """
        self._network = network
        self._hub_usage: dict[tuple[int, str], int] = defaultdict(int)
        self._edge_usage: dict[tuple[int, frozenset[str]], int] = (
            defaultdict(int)
        )

    def can_occupy_hub(self, turn: int, hub_name: str) -> bool:
        """Check whether a hub has free capacity at the given turn."""
        hub = self._network.hubs[hub_name]
        if not hub.is_passable:
            return False
        capacity = hub.effective_capacity
        if capacity is None:
            return True
        return self._hub_usage[(turn, hub_name)] < capacity

    def can_use_edge(self, turn: int, conn: Connection) -> bool:
        """Check whether a connection has free capacity at the given turn."""
        return self._edge_usage[(turn, conn.key)] < conn.max_link_capacity

    def can_move(
        self,
        from_hub: str,
        to_hub: str,
        start_turn: int,
    ) -> bool:
        """Check whether a move starting after start_turn is legal.

        Args:
            from_hub: Origin hub name at start_turn.
            to_hub: Adjacent destination hub name.
            start_turn: Turn index before taking the move.

        Returns:
            True if both edge and destination hub capacities allow the move.
        """
        conn = self._network.get_connection(from_hub, to_hub)
        if conn is None:
            return False

        dest = self._network.hubs[to_hub]
        cost = dest.move_cost
        if cost is None:
            return False

        if not self.can_use_edge(start_turn + 1, conn):
            return False
        return self.can_occupy_hub(start_turn + cost, to_hub)

    def reserve_path(
        self,
        start_hub: str,
        steps: list[PathStep],
    ) -> None:
        """Commit a drone's full path into the reservation table.

        Args:
            start_hub: Initial hub name at turn 0.
            steps: Ordered list of scheduled steps to reserve.
        """
        current_hub = start_hub
        current_turn = 0

        for step in steps:
            if step.is_wait:
                self._hub_usage[(step.turn, step.target_hub)] += 1
            else:
                conn = self._network.get_connection(
                    current_hub, step.target_hub
                )
                if conn is None:
                    raise ValueError(
                        f"No connection between '{current_hub}' "
                        f"and '{step.target_hub}'."
                    )
                self._edge_usage[(current_turn + 1, conn.key)] += 1
                self._hub_usage[(step.turn, step.target_hub)] += 1

            current_hub = step.target_hub
            current_turn = step.turn
