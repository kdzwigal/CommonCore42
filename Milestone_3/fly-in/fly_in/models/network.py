"""Static network models validated with Pydantic."""

from __future__ import annotations

from enum import Enum

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PrivateAttr,
    field_validator,
    model_validator,
)


class ZoneType(str, Enum):
    """Allowed zone types defining movement cost and accessibility."""

    NORMAL = "normal"
    BLOCKED = "blocked"
    RESTRICTED = "restricted"
    PRIORITY = "priority"


class HubRole(str, Enum):
    """Role of a hub in the drone network."""

    START = "start"
    END = "end"
    REGULAR = "regular"


class Hub(BaseModel):
    """Single node (zone) in the drone network."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    x: int
    y: int
    role: HubRole = HubRole.REGULAR
    zone: ZoneType = ZoneType.NORMAL
    color: str | None = None
    max_drones: int = Field(default=1, gt=0)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        """Ensure hub name is non-empty and has no dashes or whitespace.

        Args:
            value: Raw hub name.

        Returns:
            Validated hub name.
        """
        if not value:
            raise ValueError("Hub name cannot be empty.")
        if "-" in value or any(ch.isspace() for ch in value):
            raise ValueError(
                f"Invalid hub name '{value}': dashes and spaces are forbidden."
            )
        return value

    @field_validator("color")
    @classmethod
    def validate_color(cls, value: str | None) -> str | None:
        """Ensure color is a single-word string when provided.

        Args:
            value: Optional color name.

        Returns:
            Validated color name or None.
        """
        if value is None:
            return None
        if not value or any(ch.isspace() for ch in value):
            raise ValueError(
                f"Invalid color '{value}': must be a single word."
            )
        return value

    @property
    def is_passable(self) -> bool:
        """Check whether drones are allowed to enter this hub."""
        return self.zone != ZoneType.BLOCKED

    @property
    def move_cost(self) -> int | None:
        """Return turn cost to enter this hub.

        Returns:
            2 for restricted zones, 1 for normal/priority zones.

        Raises:
            ValueError: If called on a blocked zone.
        """
        if self.zone == ZoneType.BLOCKED:
            return None
        if self.zone == ZoneType.RESTRICTED:
            return 2
        return 1

    @property
    def is_unlimited(self) -> bool:
        """Check whether capacity limits are ignored for this hub.

        Returns:
            True for start and end hubs, False otherwise.
        """
        return self.role in (HubRole.START, HubRole.END)

    @property
    def effective_capacity(self) -> int | None:
        """Return maximum concurrent drones, or None if unlimited.

        Returns:
            None for start/end hubs, otherwise max_drones.
        """
        if self.is_unlimited:
            return None
        return self.max_drones


class Connection(BaseModel):
    """Bidirectional link between two hubs."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    hub_a: str
    hub_b: str
    max_link_capacity: int = Field(default=1, gt=0)

    @model_validator(mode="after")
    def validate_endpoints(self) -> Connection:
        """Reject self-loop connections.

        Returns:
            Validated Connection instance.
        """
        if self.hub_a == self.hub_b:
            raise ValueError(
                f"Self-loop connection is not allowed: '{self.hub_a}'."
            )
        return self

    @property
    def key(self) -> frozenset[str]:
        """Return order-independent identifier for duplicate detection.

        Returns:
            Frozenset containing both endpoint hub names.
        """
        return frozenset((self.hub_a, self.hub_b))

    @property
    def name(self) -> str:
        """Return formatted connection name for simulation output.

        Returns:
            String formatted as '<hub_a>-<hub_b>'.
        """
        return f"{self.hub_a}-{self.hub_b}"


class DroneNetwork(BaseModel):
    """Complete validated graph of hubs and connections."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    nb_drones: int = Field(gt=0)
    hubs: dict[str, Hub]
    connections: tuple[Connection, ...]

    _start_name: str = PrivateAttr(default="")
    _end_name: str = PrivateAttr(default="")
    _adjacency: dict[str, dict[str, Connection]] = PrivateAttr(
        default_factory=dict
    )

    @model_validator(mode="after")
    def validate_and_index(self) -> DroneNetwork:
        """Validate graph invariants and build adjacency map.

        Returns:
            Validated DroneNetwork instance.
        """
        starts: list[str] = []
        ends: list[str] = []

        for key, hub in self.hubs.items():
            if key != hub.name:
                raise ValueError(
                    f"Hub key '{key}' does not match hub.name '{hub.name}'."
                )
            if hub.role == HubRole.START:
                starts.append(hub.name)
            elif hub.role == HubRole.END:
                ends.append(hub.name)
            self._adjacency[hub.name] = {}

        if len(starts) != 1:
            raise ValueError(
                f"Expected exactly 1 start_hub, found {len(starts)}."
            )
        if len(ends) != 1:
            raise ValueError(
                f"Expected exactly 1 end_hub, found {len(ends)}."
            )

        self._start_name = starts[0]
        self._end_name = ends[0]

        seen_edges: set[frozenset[str]] = set()
        for conn in self.connections:
            if conn.hub_a not in self.hubs:
                raise ValueError(
                    f"Connection references unknown hub '{conn.hub_a}'."
                )
            if conn.hub_b not in self.hubs:
                raise ValueError(
                    f"Connection references unknown hub '{conn.hub_b}'."
                )
            if conn.key in seen_edges:
                raise ValueError(f"Duplicate connection: '{conn.name}'.")
            seen_edges.add(conn.key)
            self._adjacency[conn.hub_a][conn.hub_b] = conn
            self._adjacency[conn.hub_b][conn.hub_a] = conn

        return self

    @property
    def start_hub(self) -> Hub:
        """Return the unique starting hub."""
        return self.hubs[self._start_name]

    @property
    def end_hub(self) -> Hub:
        """Return the unique destination hub."""
        return self.hubs[self._end_name]

    def neighbors(self, hub_name: str) -> dict[str, Connection]:
        """Return adjacent hubs and their connecting edges.

        Args:
            hub_name: Name of the hub to query.

        Returns:
            Mapping of neighbor hub names to Connection objects.
        """
        return self._adjacency[hub_name]

    def passable_neighbors(self, hub_name: str) -> dict[str, Connection]:
        """Return adjacent non-blocked hubs and their connecting edges."""
        return {
            name: conn
            for name, conn in self._adjacency[hub_name].items()
            if self.hubs[name].is_passable
        }

    def get_connection(self, hub_a: str, hub_b: str) -> Connection | None:
        """Return the connection between two hubs if it exists.

        Args:
            hub_a: First hub name.
            hub_b: Second hub name.

        Returns:
            Connection instance or None if not directly linked.
        """
        return self._adjacency.get(hub_a, {}).get(hub_b)