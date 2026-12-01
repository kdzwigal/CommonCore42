"""Unit tests for MapParser and Pydantic network models."""

from pathlib import Path

import pytest

from fly_in.models.network import HubRole, ZoneType
from fly_in.parser.map_parser import MapParseError, MapParser

VALID_MAP = """\
# Leading comment and blank line

nb_drones: 5
start_hub: hub 0 0 [color=green max_drones=1]
end_hub: goal 10 -5 [color=yellow max_drones=2]
hub: roof1 3 4 [zone=restricted color=red]
hub: roof2 6 2 [color=blue zone=normal]
hub: corridorA 4 3 [max_drones=2 color=cyan zone=priority]
hub: obstacleX 5 5 [zone=blocked color=gray]
connection: hub-roof1
connection: hub-corridorA
connection: roof1-roof2
connection: roof2-goal
connection: corridorA-goal [max_link_capacity=2]
connection: hub-obstacleX
"""


@pytest.fixture
def parser() -> MapParser:
    """Provide a fresh MapParser instance."""
    return MapParser()


def test_parse_valid_map(parser: MapParser) -> None:
    """Verify full parsing of hubs, metadata order, and connections."""
    net = parser.parse_lines(VALID_MAP.splitlines())

    assert net.nb_drones == 5
    assert net.start_hub.name == "hub"
    assert net.start_hub.role == HubRole.START
    assert net.end_hub.name == "goal"
    assert net.end_hub.role == HubRole.END
    assert net.end_hub.y == -5

    # start_hub and end_hub ignore max_drones limits
    assert net.start_hub.effective_capacity is None
    assert net.end_hub.effective_capacity is None

    # Regular hubs preserve costs and capacities
    assert net.hubs["roof1"].zone == ZoneType.RESTRICTED
    assert net.hubs["roof1"].move_cost == 2
    assert net.hubs["corridorA"].zone == ZoneType.PRIORITY
    assert net.hubs["corridorA"].move_cost == 1
    assert net.hubs["corridorA"].effective_capacity == 2

    # Connection capacity and bidirectional lookup
    conn = net.get_connection("corridorA", "goal")
    assert conn is not None
    assert conn.max_link_capacity == 2
    assert net.get_connection("goal", "corridorA") == conn


def test_blocked_zone_is_excluded_from_passable_neighbors(
    parser: MapParser,
) -> None:
    """Blocked hubs exist in graph but are skipped by passable_neighbors."""
    net = parser.parse_lines(VALID_MAP.splitlines())
    obstacle = net.hubs["obstacleX"]

    assert obstacle.zone == ZoneType.BLOCKED
    assert obstacle.is_passable is False
    assert obstacle.move_cost is None

    assert "obstacleX" in net.neighbors("hub")
    assert "obstacleX" not in net.passable_neighbors("hub")


def test_disconnected_graph_is_valid_parse(parser: MapParser) -> None:
    """Disconnected map is syntactically valid (unsolvable, not parse err)."""
    lines = [
        "nb_drones: 2",
        "start_hub: a 0 0",
        "end_hub: b 1 1",
    ]
    net = parser.parse_lines(lines)
    assert net.nb_drones == 2
    assert net.connections == ()


def test_parse_file_success_and_missing_file(
    parser: MapParser,
    tmp_path: Path,
) -> None:
    """Verify reading from disk and graceful OSError handling."""
    map_file = tmp_path / "sample.txt"
    map_file.write_text(VALID_MAP, encoding="utf-8")

    net = parser.parse_file(map_file)
    assert net.nb_drones == 5

    missing = tmp_path / "does_not_exist.txt"
    with pytest.raises(MapParseError, match="Cannot read map file"):
        parser.parse_file(missing)


@pytest.mark.parametrize(
    ("lines", "expected_line", "expected_msg"),
    [
        # Empty / missing required sections
        ([], None, "Empty map file"),
        (["# only comments", "   "], None, "Empty map file"),
        (
            ["start_hub: a 0 0", "end_hub: b 1 1"],
            1,
            "First line must define 'nb_drones:",
        ),
        (
            ["nb_drones: 2", "end_hub: b 1 1"],
            None,
            "Missing 'start_hub:'",
        ),
        (
            ["nb_drones: 2", "start_hub: a 0 0"],
            None,
            "Missing 'end_hub:'",
        ),
        # Invalid nb_drones
        (["nb_drones: 0"], 1, "positive integer"),
        (["nb_drones: -3"], 1, "positive integer"),
        (["nb_drones: abc"], 1, "Invalid integer"),
        (
            ["nb_drones: 2", "nb_drones: 3"],
            2,
            "Duplicate 'nb_drones:'",
        ),
        # Duplicate start / end / hub names
        (
            ["nb_drones: 1", "start_hub: a 0 0", "start_hub: b 1 1"],
            3,
            "Duplicate 'start_hub:'",
        ),
        (
            ["nb_drones: 1", "end_hub: a 0 0", "end_hub: b 1 1"],
            3,
            "Duplicate 'end_hub:'",
        ),
        (
            ["nb_drones: 1", "start_hub: a 0 0", "hub: a 1 1"],
            3,
            "Duplicate hub name 'a'",
        ),
        # Invalid hub syntax, names, coordinates, metadata
        (
            ["nb_drones: 1", "start_hub: bad-name 0 0", "end_hub: b 1 1"],
            2,
            "dashes and spaces are forbidden",
        ),
        (
            ["nb_drones: 1", "start_hub: a 0.5 0", "end_hub: b 1 1"],
            2,
            "Invalid integer for x coordinate",
        ),
        (
            ["nb_drones: 1", "hub: a 1 2 3"],
            2,
            "must have '<name> <x> <y>'",
        ),
        (
            ["nb_drones: 1", "hub: a 0 0 [zone=lava]"],
            2,
            "Invalid zone type 'lava'",
        ),
        (
            ["nb_drones: 1", "hub: a 0 0 [max_drones=0]"],
            2,
            "positive integer",
        ),
        (
            ["nb_drones: 1", "hub: a 0 0 [unknown=1]"],
            2,
            "Unknown metadata key 'unknown'",
        ),
        (
            ["nb_drones: 1", "hub: a 0 0 [color=red color=blue]"],
            2,
            "Duplicate metadata key 'color'",
        ),
        (
            ["nb_drones: 1", "hub: a 0 0 [color=red"],
            2,
            "Unmatched brackets",
        ),
        (
            ["nb_drones: 1", "hub: a 0 0 [color=red] extra"],
            2,
            "Unexpected trailing characters",
        ),
        # Connection errors: forward ref, duplicates (a-b / b-a), self-loop
        (
            [
                "nb_drones: 1",
                "start_hub: a 0 0",
                "connection: a-b",
                "end_hub: b 1 1",
            ],
            3,
            "undefined hub 'b'",
        ),
        (
            [
                "nb_drones: 1",
                "start_hub: a 0 0",
                "end_hub: b 1 1",
                "connection: a-b",
                "connection: b-a",
            ],
            5,
            "Duplicate connection",
        ),
        (
            [
                "nb_drones: 1",
                "start_hub: a 0 0",
                "end_hub: b 1 1",
                "connection: a-a",
            ],
            4,
            "Self-loop",
        ),
        (
            [
                "nb_drones: 1",
                "start_hub: a 0 0",
                "end_hub: b 1 1",
                "connection: a-b [max_link_capacity=-1]",
            ],
            4,
            "positive integer",
        ),
        (
            [
                "nb_drones: 1",
                "start_hub: a 0 0",
                "end_hub: b 1 1",
                "connection: a-b [zone=normal]",
            ],
            4,
            "Unknown metadata key 'zone'",
        ),
    ],
)
def test_parse_errors_report_line_and_cause(
    parser: MapParser,
    lines: list[str],
    expected_line: int | None,
    expected_msg: str,
) -> None:
    """Verify syntax and semantic errors raise MapParseError with line no."""
    with pytest.raises(MapParseError) as exc_info:
        parser.parse_lines(lines)

    assert exc_info.value.line_number == expected_line
    assert expected_msg in str(exc_info.value)