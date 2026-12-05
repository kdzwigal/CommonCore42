"""Independent turn-by-turn validator for simulation outputs."""

from __future__ import annotations

from collections import Counter

from fly_in.engine.simulation import DroneMove, SimulationResult
from fly_in.models.drone import Drone
from fly_in.models.network import Connection, DroneNetwork, ZoneType


class SimulationValidationError(Exception):
    """Raised when a simulation violates movement or capacity rules."""


class SimulationValidator:
    """Independently verifies that a simulation obeys all Fly-in rules."""

    def __init__(self, network: DroneNetwork) -> None:
        """Initialize validator with a static network definition.

        Args:
            network: Validated DroneNetwork.
        """
        self._network = network
        self._conn_by_name: dict[str, Connection] = {
            conn.name: conn for conn in network.connections
        }
        self._conn_by_key: dict[frozenset[str], Connection] = {
            conn.key: conn for conn in network.connections
        }

    def validate(self, result: SimulationResult) -> None:
        """Replay and validate every turn of a simulation result.

        Args:
            result: SimulationResult to verify.

        Raises:
            SimulationValidationError: If any rule is violated.
        """
        drones: dict[int, Drone] = {
            drone_id: Drone(
                drone_id=drone_id,
                current_hub=self._network.start_name,
            )
            for drone_id in range(1, self._network.nb_drones + 1)
        }

        for record in result.turns:
            moves_by_drone = self._index_turn_moves(record.turn, record.moves)
            edge_usage: Counter[frozenset[str]] = Counter()

            for drone_id, drone in drones.items():
                move = moves_by_drone.get(drone_id)
                self._apply_drone_turn(
                    drone, move, record.turn, edge_usage
                )

            self._check_edge_capacities(record.turn, edge_usage)
            self._check_hub_capacities(record.turn, drones)

        undelivered = [
            drone.label
            for drone in drones.values()
            if not drone.delivered or drone.in_transit
        ]
        if undelivered:
            raise SimulationValidationError(
                f"Simulation ended with undelivered drones: "
                f"{', '.join(undelivered)}."
            )

    def _index_turn_moves(
        self,
        turn: int,
        moves: tuple[DroneMove, ...],
    ) -> dict[int, DroneMove]:
        """Map drone_id to its move in a turn and reject duplicates."""
        indexed: dict[int, DroneMove] = {}
        for move in moves:
            if not 1 <= move.drone_id <= self._network.nb_drones:
                raise SimulationValidationError(
                    f"Turn {turn}: unknown drone D{move.drone_id}."
                )
            if move.drone_id in indexed:
                raise SimulationValidationError(
                    f"Turn {turn}: duplicate move for D{move.drone_id}."
                )
            indexed[move.drone_id] = move
        return indexed

    def _apply_drone_turn(
        self,
        drone: Drone,
        move: DroneMove | None,
        turn: int,
        edge_usage: Counter[frozenset[str]],
    ) -> None:
        """Validate and apply a single drone's action for one turn."""
        if drone.delivered:
            if move is not None:
                raise SimulationValidationError(
                    f"Turn {turn}: delivered drone {drone.label} "
                    f"cannot move again."
                )
            return

        # Case 1: Drone is currently mid-flight toward a restricted zone.
        if drone.in_transit:
            if move is None or move.target != drone.transit_target:
                raise SimulationValidationError(
                    f"Turn {turn}: {drone.label} in transit must arrive "
                    f"at '{drone.transit_target}'."
                )
            drone.current_hub = move.target
            drone.transit_connection = None
            drone.transit_target = None
            if drone.current_hub == self._network.end_name:
                drone.delivered = True
            return

        # Case 2: Drone waits in its current hub.
        if move is None:
            return

        # Case 3: Drone enters a connection toward a restricted hub.
        if "-" in move.target:
            conn = self._conn_by_name.get(move.target)
            if conn is None:
                raise SimulationValidationError(
                    f"Turn {turn}: {drone.label} used unknown connection "
                    f"'{move.target}'."
                )
            if drone.current_hub == conn.hub_a:
                dest_name = conn.hub_b
            elif drone.current_hub == conn.hub_b:
                dest_name = conn.hub_a
            else:
                raise SimulationValidationError(
                    f"Turn {turn}: {drone.label} at '{drone.current_hub}' "
                    f"cannot use connection '{conn.name}'."
                )
            dest_hub = self._network.hubs[dest_name]
            if dest_hub.zone != ZoneType.RESTRICTED:
                raise SimulationValidationError(
                    f"Turn {turn}: {drone.label} entered transit toward "
                    f"non-restricted hub '{dest_name}'."
                )
            edge_usage[conn.key] += 1
            drone.transit_connection = conn.name
            drone.transit_target = dest_name
            return

        # Case 4: Drone moves directly to an adjacent non-restricted hub.
        if move.target not in self._network.hubs:
            raise SimulationValidationError(
                f"Turn {turn}: {drone.label} moved to unknown hub "
                f"'{move.target}'."
            )
        conn = self._network.get_connection(drone.current_hub, move.target)
        if conn is None:
            raise SimulationValidationError(
                f"Turn {turn}: no connection from '{drone.current_hub}' "
                f"to '{move.target}' for {drone.label}."
            )
        dest_hub = self._network.hubs[move.target]
        if not dest_hub.is_passable:
            raise SimulationValidationError(
                f"Turn {turn}: {drone.label} entered blocked hub "
                f"'{move.target}'."
            )
        if dest_hub.zone == ZoneType.RESTRICTED:
            raise SimulationValidationError(
                f"Turn {turn}: {drone.label} entered restricted hub "
                f"'{move.target}' without 1-turn transit."
            )
        edge_usage[conn.key] += 1
        drone.current_hub = move.target
        if drone.current_hub == self._network.end_name:
            drone.delivered = True

    def _check_edge_capacities(
        self,
        turn: int,
        edge_usage: Counter[frozenset[str]],
    ) -> None:
        """Ensure no connection exceeds its max_link_capacity in a turn."""
        for edge_key, count in edge_usage.items():
            conn = self._conn_by_key[edge_key]
            if count > conn.max_link_capacity:
                raise SimulationValidationError(
                    f"Turn {turn}: connection '{conn.name}' exceeded "
                    f"capacity ({count}/{conn.max_link_capacity})."
                )

    def _check_hub_capacities(
        self,
        turn: int,
        drones: dict[int, Drone],
    ) -> None:
        """Ensure no non-unlimited hub exceeds max_drones at turn end."""
        hub_counts: Counter[str] = Counter(
            drone.current_hub
            for drone in drones.values()
            if not drone.in_transit
        )
        for hub_name, count in hub_counts.items():
            capacity = self._network.hubs[hub_name].effective_capacity
            if capacity is not None and count > capacity:
                raise SimulationValidationError(
                    f"Turn {turn}: hub '{hub_name}' exceeded capacity "
                    f"({count}/{capacity})."
                )
