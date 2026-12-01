"""Dynamic simulation state for individual drones."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field


@dataclass
class Drone:
    """Mutable state of a single drone during simulation.

    Attributes:
        drone_id: Numeric identifier starting at 1 (formatted as D<id>).
        current_hub: Name of the hub currently occupied (or origin in transit).
        transit_connection: Connection name while crossing to a restricted hub.
        transit_target: Destination restricted hub name while in transit.
        planned_path: Queue of upcoming hub names to visit.
        delivered: True once the drone has reached the end_hub.
    """

    drone_id: int
    current_hub: str
    transit_connection: str | None = None
    transit_target: str | None = None
    planned_path: deque[str] = field(default_factory=deque)
    delivered: bool = False

    @property
    def label(self) -> str:
        """Return drone label in simulation output format."""
        return f"D{self.drone_id}"

    @property
    def in_transit(self) -> bool:
        """Check whether the drone is mid-flight toward a restricted zone."""
        return self.transit_connection is not None
