"""Parser for Fly-in drone network map files."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from pydantic import ValidationError

from fly_in.models.network import (
    Connection,
    DroneNetwork,
    Hub,
    HubRole,
    ZoneType,
)

HUB_PREFIXES: dict[str, HubRole] = {
    "start_hub:": HubRole.START,
    "end_hub:": HubRole.END,
    "hub:": HubRole.REGULAR,
}

ALLOWED_HUB_META: frozenset[str] = frozenset(
    {"zone", "color", "max_drones"}
)
ALLOWED_CONN_META: frozenset[str] = frozenset({"max_link_capacity"})


class MapParseError(Exception):
    """Raised when a map file violates syntax or schema rules."""

    def __init__(self, message: str, line_number: int | None = None) -> None:
        """Initialize parse error with optional source line number.

        Args:
            message: Human-readable explanation of the error.
            line_number: 1-based line number in the map file, if applicable.
        """
        self.line_number = line_number
        self.raw_message = message
        prefix = f"Line {line_number}: " if line_number is not None else ""
        super().__init__(f"{prefix}{message}")


class MapParser:
    """Parses map definitions into a validated DroneNetwork."""

    def parse_file(self, file_path: Path | str) -> DroneNetwork:
        """Read and parse a map file from disk.

        Args:
            file_path: Path to the input map file.

        Returns:
            Validated DroneNetwork instance.

        Raises:
            MapParseError: If the file cannot be read or contains errors.
        """
        path = Path(file_path)
        try:
            with path.open("r", encoding="utf-8") as handle:
                return self.parse_lines(handle)
        except OSError as exc:
            raise MapParseError(
                f"Cannot read map file '{path}': {exc.strerror or exc}"
            ) from exc

    def parse_lines(self, lines: Iterable[str]) -> DroneNetwork:
        """Parse an iterable of raw lines into a DroneNetwork.

        Args:
            lines: Sequence or stream of lines from a map file.

        Returns:
            Validated DroneNetwork instance.

        Raises:
            MapParseError: On any syntax or semantic validation failure.
        """
        nb_drones: int | None = None
        start_name: str | None = None
        end_name: str | None = None
        hubs: dict[str, Hub] = {}
        connections: list[Connection] = []
        seen_edges: set[frozenset[str]] = set()

        for line_no, raw_line in enumerate(lines, start=1):
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue

            if nb_drones is None:
                nb_drones = self._parse_nb_drones(line, line_no)
                continue

            if line.startswith("nb_drones:"):
                raise MapParseError(
                    "Duplicate 'nb_drones:' declaration.", line_no
                )

            if line.startswith("connection:"):
                conn = self._parse_connection(
                    line[len("connection:"):].strip(),
                    hubs,
                    seen_edges,
                    line_no,
                )
                seen_edges.add(conn.key)
                connections.append(conn)
                continue

            hub = self._parse_hub_line(line, hubs, line_no)
            if hub.role == HubRole.START:
                if start_name is not None:
                    raise MapParseError(
                        "Duplicate 'start_hub:' declaration.", line_no
                    )
                start_name = hub.name
            elif hub.role == HubRole.END:
                if end_name is not None:
                    raise MapParseError(
                        "Duplicate 'end_hub:' declaration.", line_no
                    )
                end_name = hub.name

            hubs[hub.name] = hub

        if nb_drones is None:
            raise MapParseError("Empty map file: missing 'nb_drones:'.")
        if start_name is None:
            raise MapParseError("Missing 'start_hub:' definition.")
        if end_name is None:
            raise MapParseError("Missing 'end_hub:' definition.")

        try:
            return DroneNetwork(
                nb_drones=nb_drones,
                start_name=start_name,
                end_name=end_name,
                hubs=hubs,
                connections=tuple(connections),
            )
        except ValidationError as exc:
            raise MapParseError(self._format_pydantic_error(exc)) from exc

    def _parse_nb_drones(self, line: str, line_no: int) -> int:
        """Parse the mandatory first 'nb_drones: <int>' line."""
        if not line.startswith("nb_drones:"):
            raise MapParseError(
                "First line must define 'nb_drones: <positive_integer>'.",
                line_no,
            )
        raw_value = line[len("nb_drones:"):].strip()
        return self._parse_positive_int(raw_value, "nb_drones", line_no)

    def _parse_hub_line(
        self,
        line: str,
        existing_hubs: dict[str, Hub],
        line_no: int,
    ) -> Hub:
        """Parse a start_hub, end_hub, or regular hub line."""
        role: HubRole | None = None
        body = ""
        for prefix, mapped_role in HUB_PREFIXES.items():
            if line.startswith(prefix):
                role = mapped_role
                body = line[len(prefix):].strip()
                break

        if role is None:
            raise MapParseError(
                f"Unknown directive: '{line.split()[0]}'.", line_no
            )

        main_part, meta = self._split_metadata(body, ALLOWED_HUB_META, line_no)
        tokens = main_part.split()
        if len(tokens) != 3:
            raise MapParseError(
                "Hub definition must have '<name> <x> <y>'.", line_no
            )

        name, raw_x, raw_y = tokens
        if name in existing_hubs:
            raise MapParseError(f"Duplicate hub name '{name}'.", line_no)

        x = self._parse_int(raw_x, "x coordinate", line_no)
        y = self._parse_int(raw_y, "y coordinate", line_no)

        zone = self._parse_zone_type(meta.get("zone"), line_no)
        color = meta.get("color")
        max_drones = 1
        if "max_drones" in meta:
            max_drones = self._parse_positive_int(
                meta["max_drones"], "max_drones", line_no
            )

        try:
            return Hub(
                name=name,
                x=x,
                y=y,
                role=role,
                zone=zone,
                color=color,
                max_drones=max_drones,
            )
        except ValidationError as exc:
            raise MapParseError(
                self._format_pydantic_error(exc), line_no
            ) from exc

    def _parse_connection(
        self,
        body: str,
        existing_hubs: dict[str, Hub],
        seen_edges: set[frozenset[str]],
        line_no: int,
    ) -> Connection:
        """Parse a 'connection: <zone1>-<zone2> [metadata]' line."""
        main_part, meta = self._split_metadata(
            body, ALLOWED_CONN_META, line_no
        )
        tokens = main_part.split()
        if len(tokens) != 1:
            raise MapParseError(
                "Connection must have format '<zone1>-<zone2>'.", line_no
            )

        parts = tokens[0].split("-")
        if len(parts) != 2 or not parts[0] or not parts[1]:
            raise MapParseError(
                f"Invalid connection endpoints '{tokens[0]}'.", line_no
            )

        hub_a, hub_b = parts
        if hub_a not in existing_hubs:
            raise MapParseError(
                f"Connection references undefined hub '{hub_a}'.", line_no
            )
        if hub_b not in existing_hubs:
            raise MapParseError(
                f"Connection references undefined hub '{hub_b}'.", line_no
            )

        edge_key = frozenset((hub_a, hub_b))
        if edge_key in seen_edges:
            raise MapParseError(
                f"Duplicate connection '{hub_a}-{hub_b}'.", line_no
            )

        capacity = 1
        if "max_link_capacity" in meta:
            capacity = self._parse_positive_int(
                meta["max_link_capacity"], "max_link_capacity", line_no
            )

        try:
            return Connection(
                hub_a=hub_a,
                hub_b=hub_b,
                max_link_capacity=capacity,
            )
        except ValidationError as exc:
            raise MapParseError(
                self._format_pydantic_error(exc), line_no
            ) from exc

    def _split_metadata(
        self,
        body: str,
        allowed_keys: frozenset[str],
        line_no: int,
    ) -> tuple[str, dict[str, str]]:
        """Separate main declaration from optional '[key=value ...]' block."""
        if "[" not in body and "]" not in body:
            return body, {}

        open_idx = body.find("[")
        close_idx = body.rfind("]")
        if open_idx == -1 or close_idx == -1 or close_idx < open_idx:
            raise MapParseError("Unmatched brackets in metadata.", line_no)
        if body[close_idx + 1:].strip():
            raise MapParseError(
                "Unexpected trailing characters after metadata block.",
                line_no,
            )

        raw_meta = body[open_idx + 1:close_idx].strip()
        if "[" in raw_meta or "]" in raw_meta:
            raise MapParseError("Nested brackets in metadata.", line_no)

        meta: dict[str, str] = {}
        for token in raw_meta.split():
            if "=" not in token:
                raise MapParseError(
                    f"Invalid metadata token '{token}': expected key=value.",
                    line_no,
                )
            key, value = token.split("=", maxsplit=1)
            if not key or not value:
                raise MapParseError(
                    f"Empty key or value in metadata token '{token}'.",
                    line_no,
                )
            if key not in allowed_keys:
                raise MapParseError(
                    f"Unknown metadata key '{key}'.", line_no
                )
            if key in meta:
                raise MapParseError(
                    f"Duplicate metadata key '{key}'.", line_no
                )
            meta[key] = value

        return body[:open_idx].strip(), meta

    def _parse_zone_type(
        self,
        raw_zone: str | None,
        line_no: int,
    ) -> ZoneType:
        """Convert optional zone metadata string to ZoneType enum."""
        if raw_zone is None:
            return ZoneType.NORMAL
        try:
            return ZoneType(raw_zone)
        except ValueError as exc:
            raise MapParseError(
                f"Invalid zone type '{raw_zone}'.", line_no
            ) from exc

    def _parse_int(self, raw: str, field_name: str, line_no: int) -> int:
        """Parse an integer value or raise MapParseError."""
        try:
            return int(raw)
        except ValueError as exc:
            raise MapParseError(
                f"Invalid integer for {field_name}: '{raw}'.", line_no
            ) from exc

    def _parse_positive_int(
        self,
        raw: str,
        field_name: str,
        line_no: int,
    ) -> int:
        """Parse a strictly positive integer or raise MapParseError."""
        value = self._parse_int(raw, field_name, line_no)
        if value <= 0:
            raise MapParseError(
                f"{field_name} must be a positive integer, got {value}.",
                line_no,
            )
        return value

    @staticmethod
    def _format_pydantic_error(exc: ValidationError) -> str:
        """Extract concise error message from a Pydantic ValidationError."""
        errors = exc.errors()
        if not errors:
            return str(exc)
        return str(errors[0].get("msg", str(exc)))
