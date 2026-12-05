"""Pathfinding algorithms for multi-drone space-time routing."""

from __future__ import annotations

from collections import deque
import heapq

from fly_in.models.network import DroneNetwork, ZoneType
from fly_in.pathfinding.reservations import PathStep, ReservationTable

State = tuple[int, str]
# Heap entry: (f_score, priority_penalty, turn, hub_name)
HeapEntry = tuple[int, int, int, str]


class UnsolvableMapError(Exception):
    """Raised when no valid path connects start_hub to end_hub."""


class DroneRouter:
    """Computes collision-free space-time paths for a fleet of drones."""

    def __init__(self, network: DroneNetwork) -> None:
        """Initialize router for a validated drone network.

        Args:
            network: Validated static graph of hubs and connections.
        """
        self._network = network
        self._heuristics: dict[str, int] = {}

    def check_reachability(self) -> bool:
        """Verify with BFS whether end_hub is reachable from start_hub.

        Returns:
            True if a passable path exists, False otherwise.
        """
        start = self._network.start_hub
        end = self._network.end_hub
        if not start.is_passable or not end.is_passable:
            return False

        visited: set[str] = {start.name}
        queue: deque[str] = deque([start.name])

        while queue:
            current = queue.popleft()
            if current == end.name:
                return True
            for neighbor in self._network.passable_neighbors(current):
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append(neighbor)

        return False

    def plan_all_drones(self) -> dict[int, list[PathStep]]:
        """Plan conflict-free paths for all drones in the network.

        Returns:
            Mapping from 1-based drone_id to its list of PathStep actions.

        Raises:
            UnsolvableMapError: If the map is disconnected or unsolvable.
        """
        if not self.check_reachability():
            raise UnsolvableMapError(
                f"No passable path from '{self._network.start_name}' "
                f"to '{self._network.end_name}'."
            )

        self._heuristics = self._compute_heuristics()
        reservations = ReservationTable(self._network)
        plans: dict[int, list[PathStep]] = {}

        base_dist = self._heuristics[self._network.start_name]
        max_turns = max(
            (base_dist + self._network.nb_drones) * 4,
            50,
        )

        for drone_id in range(1, self._network.nb_drones + 1):
            steps = self._find_single_drone_path(reservations, max_turns)
            if steps is None:
                raise UnsolvableMapError(
                    f"Unable to schedule path for drone D{drone_id} "
                    f"within {max_turns} turns."
                )
            reservations.reserve_path(self._network.start_name, steps)
            plans[drone_id] = steps

        return plans

    def _compute_heuristics(self) -> dict[str, int]:
        """Compute minimum turn cost from every hub to end_hub via Dijkstra."""
        end_name = self._network.end_name
        distances: dict[str, int] = {end_name: 0}
        heap: list[tuple[int, str]] = [(0, end_name)]

        while heap:
            dist, current = heapq.heappop(heap)
            if dist > distances.get(current, dist + 1):
                continue

            # Moving from neighbor -> current costs current's move_cost.
            step_cost = self._network.hubs[current].move_cost
            if step_cost is None:
                continue

            for neighbor in self._network.passable_neighbors(current):
                new_dist = dist + step_cost
                if new_dist < distances.get(neighbor, new_dist + 1):
                    distances[neighbor] = new_dist
                    heapq.heappush(heap, (new_dist, neighbor))

        return distances

    def _find_single_drone_path(
        self,
        reservations: ReservationTable,
        max_turns: int,
    ) -> list[PathStep] | None:
        """Run Space-Time A* for a single drone against current reservations.
        """
        start_name = self._network.start_name
        end_name = self._network.end_name

        start_state: State = (0, start_name)
        start_h = self._heuristics[start_name]

        heap: list[HeapEntry] = [(start_h, 0, 0, start_name)]
        best_penalty: dict[State, int] = {start_state: 0}
        came_from: dict[State, tuple[State, PathStep]] = {}

        while heap:
            _, penalty, turn, hub_name = heapq.heappop(heap)
            state: State = (turn, hub_name)

            if penalty > best_penalty.get(state, penalty + 1):
                continue

            if hub_name == end_name:
                return self._reconstruct_path(state, came_from)

            if turn >= max_turns:
                continue

            # Option 1: Move to an adjacent passable hub.
            for neighbor, conn in (
                self._network.passable_neighbors(hub_name).items()
            ):
                if neighbor not in self._heuristics:
                    continue
                dest_hub = self._network.hubs[neighbor]
                cost = dest_hub.move_cost
                if cost is None:
                    continue

                next_turn = turn + cost
                if next_turn > max_turns:
                    continue
                if not reservations.can_move(hub_name, neighbor, turn):
                    continue

                # Prefer priority zones as a tie-breaker on equal turn count.
                move_penalty = 0 if dest_hub.zone == ZoneType.PRIORITY else 1
                next_penalty = penalty + move_penalty
                next_state: State = (next_turn, neighbor)

                if next_penalty < best_penalty.get(
                    next_state, next_penalty + 1
                ):
                    best_penalty[next_state] = next_penalty
                    transit = conn.name if cost == 2 else None
                    came_from[next_state] = (
                        state,
                        PathStep(
                            turn=next_turn,
                            target_hub=neighbor,
                            transit_connection=transit,
                            is_wait=False,
                        ),
                    )
                    f_score = next_turn + self._heuristics[neighbor]
                    heapq.heappush(
                        heap,
                        (f_score, next_penalty, next_turn, neighbor),
                    )

            # Option 2: Wait in current hub for 1 turn.
            wait_turn = turn + 1
            if reservations.can_occupy_hub(wait_turn, hub_name):
                wait_state: State = (wait_turn, hub_name)
                wait_penalty = penalty + 1
                if wait_penalty < best_penalty.get(
                    wait_state, wait_penalty + 1
                ):
                    best_penalty[wait_state] = wait_penalty
                    came_from[wait_state] = (
                        state,
                        PathStep(
                            turn=wait_turn,
                            target_hub=hub_name,
                            is_wait=True,
                        ),
                    )
                    f_score = wait_turn + self._heuristics[hub_name]
                    heapq.heappush(
                        heap,
                        (f_score, wait_penalty, wait_turn, hub_name),
                    )

        return None

    @staticmethod
    def _reconstruct_path(
        end_state: State,
        came_from: dict[State, tuple[State, PathStep]],
    ) -> list[PathStep]:
        """Rebuild ordered list of PathSteps from A* parent pointers."""
        steps: list[PathStep] = []
        cursor = end_state
        while cursor in came_from:
            prev_state, step = came_from[cursor]
            steps.append(step)
            cursor = prev_state
        steps.reverse()
        return steps
