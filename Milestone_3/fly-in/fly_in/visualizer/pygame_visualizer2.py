"""Interactive Pygame graph visualizer with capacities and zone styles."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
import math
import os

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame  # noqa: E402

from fly_in.engine.simulation import SimulationResult  # noqa: E402
from fly_in.models.drone import Drone  # noqa: E402
from fly_in.models.network import (  # noqa: E402
    Connection,
    DroneNetwork,
    Hub,
    HubRole,
    ZoneType,
)

RGB = tuple[int, int, int]
Point = tuple[float, float]

BG_COLOR: RGB = (255, 255, 255)
GRID_COLOR: RGB = (226, 226, 226)
EDGE_COLOR: RGB = (150, 150, 150)
BORDER_COLOR: RGB = (48, 48, 48)
DRONE_FILL: RGB = (78, 78, 78)
DRONE_BORDER: RGB = (30, 30, 30)
HUD_BG: RGB = (245, 245, 245)
HUD_TEXT: RGB = (35, 35, 35)
PRIORITY_RING: RGB = (230, 175, 15)
RESTRICTED_RING: RGB = (210, 40, 40)
BLOCKED_CROSS: RGB = (60, 60, 60)

NAMED_RGB: dict[str, RGB] = {
    "black": (55, 55, 55),
    "red": (220, 42, 32),
    "darkred": (150, 25, 25),
    "crimson": (195, 30, 55),
    "green": (46, 125, 30),
    "darkgreen": (25, 95, 25),
    "lime": (130, 200, 45),
    "yellow": (250, 242, 70),
    "gold": (235, 195, 35),
    "orange": (235, 150, 45),
    "blue": (12, 24, 235),
    "darkblue": (25, 45, 145),
    "navy": (20, 35, 110),
    "cyan": (115, 230, 235),
    "teal": (35, 155, 150),
    "purple": (135, 55, 185),
    "magenta": (205, 45, 175),
    "violet": (155, 85, 215),
    "pink": (235, 130, 185),
    "brown": (145, 90, 50),
    "maroon": (125, 30, 45),
    "gray": (160, 160, 160),
    "grey": (160, 160, 160),
    "silver": (200, 200, 200),
    "white": (245, 245, 245),
    "rainbow": (215, 105, 200),
}


Resource = tuple[str, str]


@dataclass(frozen=True)
class TurnSnapshot:
    """Visual state of all drones, hubs, and edges at a single turn."""

    drone_positions: dict[int, Point]
    hub_counts: dict[str, int]
    edge_counts: dict[frozenset[str], int]
    move_windows: dict[int, tuple[float, float]]



class PygameVisualizer:
    """Renders an animated 2D network and drone fleet using Pygame."""

    def __init__(
        self,
        network: DroneNetwork,
        result: SimulationResult,
        width: int = 1280,
        height: int = 760,
    ) -> None:
        """Initialize the Pygame visualizer.

        Args:
            network: Validated static drone network.
            result: Completed turn-by-turn simulation result.
            width: Initial window width in pixels.
            height: Initial window height in pixels.
        """
        self._network = network
        self._result = result
        self._width = width
        self._height = height
        self._hud_height = 78
        self._conn_by_name: dict[str, Connection] = {
            conn.name: conn for conn in network.connections
        }
        self._hub_positions: dict[str, Point] = {}
        self._hub_radii: dict[str, int] = {}
        self._snapshots: list[TurnSnapshot] = []

    def run(self) -> None:
        """Open the Pygame window and run the interactive animation loop."""
        pygame.init()
        try:
            screen = pygame.display.set_mode(
                (self._width, self._height), pygame.RESIZABLE
            )
            pygame.display.set_caption("Fly-in — Drone Routing Simulation")
            clock = pygame.time.Clock()

            font_hub = pygame.font.SysFont("monospace", 15, bold=False)
            font_badge = pygame.font.SysFont("monospace", 12, bold=True)
            font_drone = pygame.font.SysFont("monospace", 12, bold=True)
            font_hud = pygame.font.SysFont("monospace", 14, bold=True)

            self._rebuild_layout()

            playing = True
            running = True
            turns_per_sec = 1.2
            progress = 0.0
            max_turn = float(self._result.total_turns)

            while running:
                dt = clock.tick(60) / 1000.0
                for event in pygame.event.get():
                    if event.type == pygame.QUIT:
                        running = False
                    elif event.type == pygame.VIDEORESIZE:
                        self._width = max(event.w, 640)
                        self._height = max(event.h, 420)
                        screen = pygame.display.set_mode(
                            (self._width, self._height), pygame.RESIZABLE
                        )
                        self._rebuild_layout()
                    elif event.type == pygame.KEYDOWN:
                        if event.key in (pygame.K_ESCAPE, pygame.K_q):
                            running = False
                        elif event.key == pygame.K_SPACE:
                            playing = not playing
                            if playing and progress >= max_turn:
                                progress = 0.0
                        elif event.key == pygame.K_r:
                            progress = 0.0
                            playing = True
                        elif event.key == pygame.K_RIGHT:
                            playing = False
                            progress = min(
                                max_turn, math.floor(progress) + 1.0
                            )
                        elif event.key == pygame.K_LEFT:
                            playing = False
                            progress = max(0.0, math.ceil(progress) - 1.0)
                        elif event.key in (pygame.K_PLUS, pygame.K_EQUALS):
                            turns_per_sec = min(6.0, turns_per_sec * 1.25)
                        elif event.key == pygame.K_MINUS:
                            turns_per_sec = max(0.25, turns_per_sec / 1.25)

                if playing and max_turn > 0.0:
                    progress = min(max_turn, progress + dt * turns_per_sec)
                    if progress >= max_turn:
                        playing = False

                self._render_frame(
                    screen,
                    progress,
                    playing,
                    turns_per_sec,
                    font_hub,
                    font_badge,
                    font_drone,
                    font_hud,
                )
                pygame.display.flip()
        finally:
            pygame.quit()

    def _rebuild_layout(self) -> None:
        """Compute screen coordinates, hub radii, and turn snapshots."""
        hubs = list(self._network.hubs.values())
        xs = [hub.x for hub in hubs]
        ys = [hub.y for hub in hubs]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)

        pad_x = 115.0
        pad_top = float(self._hud_height + 70)
        pad_bottom = 85.0
        usable_w = max(1.0, self._width - 2.0 * pad_x)
        usable_h = max(1.0, self._height - pad_top - pad_bottom)

        span_x = max_x - min_x
        span_y = max_y - min_y

        self._hub_positions = {}
        for hub in hubs:
            if span_x == 0:
                sx = self._width / 2.0
            else:
                sx = pad_x + ((hub.x - min_x) / span_x) * usable_w

            if span_y == 0:
                sy = pad_top + usable_h / 2.0
            else:
                sy = pad_top + ((max_y - hub.y) / span_y) * usable_h

            self._hub_positions[hub.name] = (sx, sy)

        min_dist = float("inf")
        pos_list = list(self._hub_positions.values())
        for idx, p1 in enumerate(pos_list):
            for p2 in pos_list[idx + 1:]:
                dist = math.hypot(p1[0] - p2[0], p1[1] - p2[1])
                if dist > 1.0:
                    min_dist = min(min_dist, dist)

        base_r = 36 if min_dist == float("inf") else int(min_dist * 0.23)
        base_r = max(20, min(42, base_r))

        self._hub_radii = {}
        for hub in hubs:
            if hub.role in (HubRole.START, HubRole.END):
                self._hub_radii[hub.name] = int(base_r * 1.18)
            elif hub.max_drones > 1:
                self._hub_radii[hub.name] = int(base_r * 1.08)
            else:
                self._hub_radii[hub.name] = base_r

        self._snapshots = self._build_snapshots()

    def _build_snapshots(self) -> list[TurnSnapshot]:
        """Precompute drone positions, occupancy counts, and move phases."""
        drones: dict[int, Drone] = {
            drone_id: Drone(
                drone_id=drone_id,
                current_hub=self._network.start_name,
            )
            for drone_id in range(1, self._network.nb_drones + 1)
        }
        snapshots: list[TurnSnapshot] = [
            self._make_snapshot(drones, Counter(), {})
        ]

        for record in self._result.turns:
            edge_usage: Counter[frozenset[str]] = Counter()
            origins: dict[int, Resource] = {}
            dests: dict[int, Resource] = {}

            for move in record.moves:
                drone = drones[move.drone_id]
                if drone.in_transit and drone.transit_connection is not None:
                    origins[move.drone_id] = ("edge", drone.transit_connection)
                else:
                    origins[move.drone_id] = ("hub", drone.current_hub)

                if move.is_transit:
                    dests[move.drone_id] = ("edge", move.target)
                    conn = self._conn_by_name[move.target]
                    edge_usage[conn.key] += 1
                    dest = (
                        conn.hub_b
                        if drone.current_hub == conn.hub_a
                        else conn.hub_a
                    )
                    drone.transit_connection = conn.name
                    drone.transit_target = dest
                else:
                    dests[move.drone_id] = ("hub", move.target)
                    if not drone.in_transit:
                        direct = self._network.get_connection(
                            drone.current_hub, move.target
                        )
                        if direct is not None:
                            edge_usage[direct.key] += 1
                    drone.current_hub = move.target
                    drone.transit_connection = None
                    drone.transit_target = None
                    if drone.current_hub == self._network.end_name:
                        drone.delivered = True

            windows = self._compute_move_windows(origins, dests)
            snapshots.append(
                self._make_snapshot(drones, edge_usage, windows)
            )

        return snapshots

    @staticmethod
    def _compute_move_windows(
            origins: dict[int, Resource],
            dests: dict[int, Resource],
    ) -> dict[int, tuple[float, float]]:
        """Stagger movement phases so vacating drones clear slots first."""
        vacating: dict[Resource, list[int]] = defaultdict(list)
        for drone_id, origin in origins.items():
            vacating[origin].append(drone_id)

        waves: dict[int, int] = {}
        visiting: set[int] = set()

        def resolve_wave(drone_id: int) -> int:
            if drone_id in waves:
                return waves[drone_id]
            if drone_id in visiting:
                return 0
            visiting.add(drone_id)
            blockers = [
                other
                for other in vacating.get(dests[drone_id], [])
                if other != drone_id
            ]
            level = (
                1 + max(resolve_wave(other) for other in blockers)
                if blockers
                else 0
            )
            visiting.remove(drone_id)
            waves[drone_id] = level
            return level

        for drone_id in dests:
            resolve_wave(drone_id)

        if not waves:
            return {}

        num_waves = max(waves.values()) + 1
        return {
            drone_id: (level / num_waves, (level + 1) / num_waves)
            for drone_id, level in waves.items()
        }

    def _make_snapshot(
            self,
            drones: dict[int, Drone],
            edge_usage: Counter[frozenset[str]],
            move_windows: dict[int, tuple[float, float]],
    ) -> TurnSnapshot:
        """Build a TurnSnapshot from current drone states and edge usage."""
        grouped_hub: dict[str, list[int]] = defaultdict(list)
        grouped_edge: dict[str, list[int]] = defaultdict(list)

        for drone_id, drone in sorted(drones.items()):
            if drone.in_transit and drone.transit_connection is not None:
                grouped_edge[drone.transit_connection].append(drone_id)
            else:
                grouped_hub[drone.current_hub].append(drone_id)

        positions: dict[int, Point] = {}
        hub_counts: dict[str, int] = {}

        for hub_name, ids in grouped_hub.items():
            hub_counts[hub_name] = len(ids)
            cx, cy = self._hub_positions[hub_name]
            radius = self._hub_radii[hub_name]
            positions.update(self._spread_group(cx, cy, radius * 0.45, ids))

        for conn_name, ids in grouped_edge.items():
            conn = self._conn_by_name[conn_name]
            p1 = self._hub_positions[conn.hub_a]
            p2 = self._hub_positions[conn.hub_b]
            mx, my = (p1[0] + p2[0]) / 2.0, (p1[1] + p2[1]) / 2.0
            positions.update(self._spread_group(mx, my, 16.0, ids))

        return TurnSnapshot(
            drone_positions=positions,
            hub_counts=hub_counts,
            edge_counts=dict(edge_usage),
            move_windows=move_windows,
        )


    @staticmethod
    def _spread_group(
        cx: float,
        cy: float,
        spread_r: float,
        ids: list[int],
    ) -> dict[int, Point]:
        """Arrange multiple drones around a center point in a small ring."""
        if len(ids) == 1:
            return {ids[0]: (cx, cy)}
        result: dict[int, Point] = {}
        count = len(ids)
        for idx, drone_id in enumerate(ids):
            angle = (2.0 * math.pi * idx) / count - math.pi / 2.0
            ox = cx + math.cos(angle) * spread_r
            oy = cy + math.sin(angle) * spread_r
            result[drone_id] = (ox, oy)
        return result

    def _render_frame(
        self,
        screen: pygame.Surface,
        progress: float,
        playing: bool,
        speed: float,
        font_hub: pygame.font.Font,
        font_badge: pygame.font.Font,
        font_drone: pygame.font.Font,
        font_hud: pygame.font.Font,
    ) -> None:
        """Draw grid, edges, hubs, capacities, zone badges, drones, HUD."""
        active_idx = min(
            len(self._snapshots) - 1, int(math.ceil(progress))
        )
        active_snap = self._snapshots[active_idx]
        is_finished = (
                self._result.total_turns > 0
                and progress >= float(self._result.total_turns)
        )
        edge_counts = {} if is_finished else active_snap.edge_counts

        screen.fill(BG_COLOR)
        self._draw_grid(screen)
        self._draw_connections(screen, edge_counts, font_badge)
        self._draw_hubs(screen, active_snap.hub_counts, font_hub, font_badge)
        self._draw_drones(screen, progress, font_drone)
        self._draw_hud(screen, progress, playing, speed, font_hud)

    def _draw_grid(self, screen: pygame.Surface) -> None:
        """Draw subtle light-gray grid lines aligned with hub coordinates."""
        xs = sorted({round(pos[0]) for pos in self._hub_positions.values()})
        ys = sorted({round(pos[1]) for pos in self._hub_positions.values()})

        for x in xs:
            pygame.draw.line(
                screen, GRID_COLOR, (x, self._hud_height), (x, self._height), 1
            )
        for y in ys:
            pygame.draw.line(
                screen, GRID_COLOR, (0, y), (self._width, y), 1
            )

    def _draw_connections(
        self,
        screen: pygame.Surface,
        edge_counts: dict[frozenset[str], int],
        font_badge: pygame.font.Font,
    ) -> None:
        """Draw edges with capacity-scaled width, arrowheads, and pills."""
        for conn in self._network.connections:
            p1 = self._hub_positions[conn.hub_a]
            p2 = self._hub_positions[conn.hub_b]
            r1 = self._hub_radii[conn.hub_a]
            r2 = self._hub_radii[conn.hub_b]

            dx = p2[0] - p1[0]
            dy = p2[1] - p1[1]
            dist = math.hypot(dx, dy)
            if dist <= r1 + r2 + 4:
                continue

            ux, uy = dx / dist, dy / dist
            start_pt = (p1[0] + ux * (r1 + 3), p1[1] + uy * (r1 + 3))
            end_pt = (p2[0] - ux * (r2 + 5), p2[1] - uy * (r2 + 5))

            used = edge_counts.get(conn.key, 0)
            cap = conn.max_link_capacity
            if used >= cap:
                color: RGB = (195, 55, 55)
            elif used > 0:
                color = (45, 115, 200)
            else:
                color = EDGE_COLOR

            width = min(10, 2 + cap * 2)
            arrow_len = 12.0 + cap * 1.5
            line_end = (
                end_pt[0] - ux * (arrow_len * 0.7),
                end_pt[1] - uy * (arrow_len * 0.7),
            )

            pygame.draw.line(screen, color, start_pt, line_end, width)
            self._draw_arrowhead(screen, end_pt, ux, uy, arrow_len, color)

            # Edge capacity pill at midpoint.
            mx = (start_pt[0] + end_pt[0]) / 2.0
            my = (start_pt[1] + end_pt[1]) / 2.0
            pill_bg: RGB = (255, 238, 238) if used >= cap else (248, 248, 248)
            pill_fg: RGB = (180, 30, 30) if used >= cap else (70, 70, 70)
            if 0 < used < cap:
                pill_bg = (232, 242, 255)
                pill_fg = (25, 85, 175)
            self._draw_pill(
                screen,
                f"{used}/{cap}",
                (mx, my - 12.0),
                font_badge,
                pill_bg,
                pill_fg,
                color,
            )

    @staticmethod
    def _draw_arrowhead(
        screen: pygame.Surface,
        tip: Point,
        ux: float,
        uy: float,
        size: float,
        color: RGB,
    ) -> None:
        """Draw a filled triangle arrowhead at the destination end of edge."""
        base_x = tip[0] - ux * size
        base_y = tip[1] - uy * size
        perp_x = -uy * (size * 0.55)
        perp_y = ux * (size * 0.55)
        points = [
            tip,
            (base_x + perp_x, base_y + perp_y),
            (base_x - perp_x, base_y - perp_y),
        ]
        pygame.draw.polygon(screen, color, points)

    def _draw_hubs(
        self,
        screen: pygame.Surface,
        hub_counts: dict[str, int],
        font_hub: pygame.font.Font,
        font_badge: pygame.font.Font,
    ) -> None:
        """Draw hubs with zone-type visual markers and capacity badges."""
        for hub in self._network.hubs.values():
            cx, cy = self._hub_positions[hub.name]
            radius = self._hub_radii[hub.name]
            fill = self._resolve_rgb(hub)
            center = (int(cx), int(cy))

            if hub.zone == ZoneType.PRIORITY:
                pygame.draw.circle(
                    screen, PRIORITY_RING, center, radius + 6, 4
                )
            elif hub.zone == ZoneType.RESTRICTED:
                self._draw_dashed_ring(
                    screen, center, radius + 6, RESTRICTED_RING, 12
                )

            if hub.zone == ZoneType.BLOCKED:
                fill = (
                    (fill[0] + 200) // 2,
                    (fill[1] + 200) // 2,
                    (fill[2] + 200) // 2,
                )

            pygame.draw.circle(screen, fill, center, radius)
            pygame.draw.circle(screen, BORDER_COLOR, center, radius, 4)

            if hub.zone == ZoneType.BLOCKED:
                offset = int(radius * 0.62)
                pygame.draw.line(
                    screen,
                    BLOCKED_CROSS,
                    (center[0] - offset, center[1] - offset),
                    (center[0] + offset, center[1] + offset),
                    4,
                )
                pygame.draw.line(
                    screen,
                    BLOCKED_CROSS,
                    (center[0] - offset, center[1] + offset),
                    (center[0] + offset, center[1] - offset),
                    4,
                )

            text_color = self._contrasting_text_color(fill)
            label = font_hub.render(hub.name, True, text_color)
            if label.get_width() > radius * 1.85:
                scale = (radius * 1.85) / label.get_width()
                new_size = (
                    max(1, int(label.get_width() * scale)),
                    max(1, int(label.get_height() * scale)),
                )
                label = pygame.transform.smoothscale(label, new_size)
            screen.blit(label, label.get_rect(center=center))

            # Zone badge on top-right corner of special zones.
            if hub.zone == ZoneType.RESTRICTED:
                self._draw_pill(
                    screen,
                    "2T",
                    (cx + radius * 0.78, cy - radius * 0.78),
                    font_badge,
                    RESTRICTED_RING,
                    (255, 255, 255),
                    BORDER_COLOR,
                )
            elif hub.zone == ZoneType.PRIORITY:
                self._draw_pill(
                    screen,
                    "P",
                    (cx + radius * 0.78, cy - radius * 0.78),
                    font_badge,
                    PRIORITY_RING,
                    (25, 25, 25),
                    BORDER_COLOR,
                )

            # Live capacity pill directly below the hub.
            self._draw_hub_capacity_pill(
                screen, hub, hub_counts.get(hub.name, 0), cx, cy, radius,
                font_badge
            )

    def _draw_hub_capacity_pill(
        self,
        screen: pygame.Surface,
        hub: Hub,
        count: int,
        cx: float,
        cy: float,
        radius: int,
        font_badge: pygame.font.Font,
    ) -> None:
        """Render occupancy/capacity pill below a hub circle."""
        pill_pos = (cx, cy + radius + 15.0)
        if hub.zone == ZoneType.BLOCKED:
            self._draw_pill(
                screen,
                "BLOCKED",
                pill_pos,
                font_badge,
                (235, 235, 235),
                (70, 70, 70),
                (120, 120, 120),
            )
            return

        cap = hub.effective_capacity
        cap_str = "inf" if cap is None else str(cap)
        is_full = cap is not None and count >= cap
        bg: RGB = (255, 230, 230) if is_full else (246, 246, 246)
        fg: RGB = (180, 25, 25) if is_full else (45, 45, 45)
        border: RGB = (200, 50, 50) if is_full else (160, 160, 160)
        self._draw_pill(
            screen,
            f"{count}/{cap_str}",
            pill_pos,
            font_badge,
            bg,
            fg,
            border,
        )

    @staticmethod
    def _draw_dashed_ring(
        screen: pygame.Surface,
        center: tuple[int, int],
        radius: int,
        color: RGB,
        segments: int,
    ) -> None:
        """Draw a dashed outer ring to highlight restricted hubs."""
        rect = pygame.Rect(
            center[0] - radius,
            center[1] - radius,
            radius * 2,
            radius * 2,
        )
        step = (2.0 * math.pi) / segments
        for idx in range(segments):
            start_a = idx * step
            end_a = start_a + step * 0.58
            pygame.draw.arc(screen, color, rect, start_a, end_a, 4)

    @staticmethod
    def _draw_pill(
        screen: pygame.Surface,
        text: str,
        center: Point,
        font: pygame.font.Font,
        bg: RGB,
        fg: RGB,
        border: RGB,
    ) -> None:
        """Draw a compact rounded badge centered at the given coordinates."""
        surf = font.render(text, True, fg)
        rect = surf.get_rect(center=(int(center[0]), int(center[1])))
        box = rect.inflate(10, 4)
        pygame.draw.rect(screen, bg, box, border_radius=6)
        pygame.draw.rect(screen, border, box, 1, border_radius=6)
        screen.blit(surf, rect)

    def _draw_drones(
        self,
        screen: pygame.Surface,
        progress: float,
        font: pygame.font.Font,
    ) -> None:
        """Draw drones smoothly interpolated within their staggered windows."""
        if not self._snapshots:
            return

        turn_idx = int(math.floor(progress))
        next_idx = min(len(self._snapshots) - 1, turn_idx + 1)
        alpha = progress - turn_idx

        curr_pos = self._snapshots[turn_idx].drone_positions
        next_snap = self._snapshots[next_idx]
        next_pos = next_snap.drone_positions
        half = 14.0

        for drone_id in range(1, self._network.nb_drones + 1):
            t0, t1 = next_snap.move_windows.get(drone_id, (0.0, 1.0))
            if alpha <= t0:
                local_a = 0.0
            elif alpha >= t1:
                local_a = 1.0
            else:
                local_a = (alpha - t0) / (t1 - t0)
                local_a = local_a * local_a * (3.0 - 2.0 * local_a)

            x0, y0 = curr_pos[drone_id]
            x1, y1 = next_pos[drone_id]
            x = x0 + (x1 - x0) * local_a
            y = y0 + (y1 - y0) * local_a

            diamond = [
                (x, y - half),
                (x + half, y),
                (x, y + half),
                (x - half, y),
            ]
            pygame.draw.polygon(screen, DRONE_FILL, diamond)
            pygame.draw.polygon(screen, DRONE_BORDER, diamond, 2)

            label = font.render(f"D{drone_id}", True, (255, 255, 255))
            rect = label.get_rect(center=(int(x), int(y)))
            screen.blit(label, rect)

    def _draw_hud(
        self,
        screen: pygame.Surface,
        progress: float,
        playing: bool,
        speed: float,
        font: pygame.font.Font,
    ) -> None:
        """Render top bar with controls, legend, and active turn moves."""
        hud_rect = pygame.Rect(0, 0, self._width, self._hud_height)
        pygame.draw.rect(screen, HUD_BG, hud_rect)
        pygame.draw.line(
            screen,
            GRID_COLOR,
            (0, self._hud_height),
            (self._width, self._hud_height),
            2,
        )

        curr_turn = int(math.ceil(progress))
        state = "PLAY" if playing else "PAUSE"
        info = (
            f"Turn: {curr_turn}/{self._result.total_turns} | {state} | "
            f"Speed: {speed:.2f}x | [SPACE] Play [<-|->] Step "
            f"[+/-] Speed [R] Reset"
        )
        screen.blit(font.render(info, True, HUD_TEXT), (14, 8))

        legend = (
            "Zones: [Gold ring + P] Priority  |  "
            "[Dashed red + 2T] Restricted (2 turns)  |  "
            "[X] Blocked  |  Pills: used/cap"
        )
        screen.blit(font.render(legend, True, (95, 95, 95)), (14, 30))

        if 1 <= curr_turn <= self._result.total_turns:
            moves_line = self._result.turns[curr_turn - 1].line
            screen.blit(font.render(moves_line, True, (40, 80, 140)), (14, 52))

    @staticmethod
    def _resolve_rgb(hub: Hub) -> RGB:
        """Map hub color string to an RGB tuple with deterministic fallback."""
        if hub.color is None:
            return (180, 180, 180)
        key = hub.color.lower()
        if key in NAMED_RGB:
            return NAMED_RGB[key]
        checksum = sum(ord(ch) for ch in key)
        return (
            80 + (checksum * 37) % 150,
            80 + (checksum * 73) % 150,
            80 + (checksum * 109) % 150,
        )

    @staticmethod
    def _contrasting_text_color(bg: RGB) -> RGB:
        """Return black or white text color based on background luminance."""
        luminance = 0.299 * bg[0] + 0.587 * bg[1] + 0.114 * bg[2]
        return (15, 15, 15) if luminance > 155 else (255, 255, 255)
