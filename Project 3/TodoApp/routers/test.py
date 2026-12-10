"""Dungeon generator and terminal renderer.

Generation is binary space partitioning: recursively cut the map in half,
inset a room into every leaf, then connect sibling rooms with L-shaped
corridors.

Rendering targets the terminal directly. A character cell is roughly twice as
tall as it is wide, so one tile per cell would stretch the dungeon vertically.
Each cell therefore carries two tiles: the upper half block (U+2580) paints the
upper tile as the foreground colour and the lower tile as the background
colour. Tiles come out square.

Sections, top to bottom: tiles, generation, rendering, CLI. Generation never
touches colour or text; rendering never mutates or generates a grid.
"""

import argparse
import random
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import TypeAlias

WALL = "#"
FLOOR = "."


WIDTH, HEIGHT = 80, 48

Grid: TypeAlias = list[list[str]]
Point: TypeAlias = tuple[int, int]



MIN_PARTITION_SIZE = 8
MAX_DEPTH = 4


@dataclass(frozen=True, slots=True)
class Room:
    """Axis-aligned rectangle, anchored at its top-left tile."""

    x: int
    y: int
    width: int
    height: int

    def __post_init__(self) -> None:
        if self.width < 1 or self.height < 1:
            raise ValueError(f"room must be at least 1x1, got {self.width}x{self.height}")

    @classmethod
    def inset(
        cls,
        x: int,
        y: int,
        width: int,
        height: int,
        rng: random.Random,
    ) -> Room:
        """Shrink a partition by a random 1-2 tile margin on every side."""
        left, right, top, bottom = (rng.randint(1, 2) for _ in range(4))
        return cls(
            x=x + left,
            y=y + top,
            width=width - left - right,
            height=height - top - bottom,
        )

    @property
    def center(self) -> Point:
        return self.x + self.width // 2, self.y + self.height // 2


@dataclass(frozen=True, slots=True)
class Split:
    """Interior BSP node: two children separated by one cut."""

    first: Node
    second: Node


Node: TypeAlias = Room | Split


def split(
    x: int,
    y: int,
    width: int,
    height: int,
    rng: random.Random,
    depth: int = 0,
) -> Node:
    """Recursively subdivide a partition until the depth limit or minimum size."""
    can_cut_horizontally = height >= MIN_PARTITION_SIZE * 2
    can_cut_vertically = width >= MIN_PARTITION_SIZE * 2

    if depth >= MAX_DEPTH or not (can_cut_horizontally or can_cut_vertically):
        return Room.inset(x, y, width, height, rng)

    cut_horizontally = can_cut_horizontally and (not can_cut_vertically or rng.random() < 0.5)

    if cut_horizontally:
        cut = rng.randint(MIN_PARTITION_SIZE, height - MIN_PARTITION_SIZE)
        first = split(x, y, width, cut, rng, depth + 1)
        second = split(x, y + cut, width, height - cut, rng, depth + 1)
    else:
        cut = rng.randint(MIN_PARTITION_SIZE, width - MIN_PARTITION_SIZE)
        first = split(x, y, cut, height, rng, depth + 1)
        second = split(x + cut, y, width - cut, height, rng, depth + 1)

    return Split(first, second)


def _carve_horizontal(grid: Grid, y: int, x_from: int, x_to: int) -> None:
    """Turn the inclusive horizontal span into floor."""
    grid[y][x_from : x_to + 1] = [FLOOR] * (x_to - x_from + 1)


def carve_room(grid: Grid, room: Room) -> None:
    for y in range(room.y, room.y + room.height):
        _carve_horizontal(grid, y, room.x, room.x + room.width - 1)


def carve_corridor(grid: Grid, start: Point, end: Point) -> None:
    """Carve an L-shaped corridor: horizontally from start, then vertically to end."""
    start_x, start_y = start
    end_x, end_y = end

    left, right = sorted((start_x, end_x))
    _carve_horizontal(grid, start_y, left, right)

    top, bottom = sorted((start_y, end_y))
    for y in range(top, bottom + 1):
        grid[y][end_x] = FLOOR


def carve_branch(grid: Grid, node: Node, rng: random.Random) -> Point:
    """Carve a node and its descendants, joining siblings with corridors.

    Returns a room centre inside the node, which the parent uses to connect
    this branch to its sibling.
    """
    match node:
        case Room():
            carve_room(grid, node)
            return node.center
        case Split(first, second):
            first_anchor = carve_branch(grid, first, rng)
            second_anchor = carve_branch(grid, second, rng)
            carve_corridor(grid, first_anchor, second_anchor)
            return rng.choice((first_anchor, second_anchor))


def generate(
    seed: int | None = None,
    *,
    width: int = WIDTH,
    height: int = HEIGHT,
) -> Grid:
    """Build a dungeon; the same seed always yields the same dungeon."""
    rng = random.Random(seed)
    grid = [[WALL] * width for _ in range(height)]
    carve_branch(grid, split(0, 0, width, height, rng), rng)
    return grid



UPPER_HALF_BLOCK = "\u2580"
RESET = "\x1b[0m"


@dataclass(frozen=True, slots=True)
class Colour:
    """An sRGB colour, emitted as ANSI 24-bit escapes."""

    red: int
    green: int
    blue: int

    def __post_init__(self) -> None:
        for channel in (self.red, self.green, self.blue):
            if not 0 <= channel <= 255:
                raise ValueError(f"colour channel must be 0-255, got {channel}")

    @property
    def foreground(self) -> str:
        return f"\x1b[38;2;{self.red};{self.green};{self.blue}m"

    @property
    def background(self) -> str:
        return f"\x1b[48;2;{self.red};{self.green};{self.blue}m"


DEFAULT_PALETTE: Mapping[str, Colour] = {
    WALL: Colour(58, 54, 66),  # cold, dark stone
    FLOOR: Colour(198, 174, 128),  # warm torchlit sand
}


class HalfBlockPainter:
    """Paints rows of two-tile cells, tracking the active colours.

    ANSI codes are only emitted when a colour changes, so long runs of the same
    tile cost one escape sequence rather than one per cell.
    """

    def __init__(self, palette: Mapping[str, Colour]) -> None:
        self._palette = palette
        self._foreground: Colour | None = None
        self._background: Colour | None = None

    def paint_row(self, upper_row: Sequence[str], lower_row: Sequence[str]) -> str:
        """Render one line of character cells from two adjacent tile rows."""
        return "".join(
            self._paint_cell(upper_tile, lower_tile)
            for upper_tile, lower_tile in zip(upper_row, lower_row, strict=True)
        )

    def _paint_cell(self, upper_tile: str, lower_tile: str) -> str:
        return "".join(
            (
                self._switch_foreground(self._colour_for(upper_tile)),
                self._switch_background(self._colour_for(lower_tile)),
                UPPER_HALF_BLOCK,
            )
        )

    def _colour_for(self, tile: str) -> Colour:
        try:
            return self._palette[tile]
        except KeyError:
            raise ValueError(f"no colour configured for tile {tile!r}") from None

    def _switch_foreground(self, colour: Colour) -> str:
        if colour == self._foreground:
            return ""
        self._foreground = colour
        return colour.foreground

    def _switch_background(self, colour: Colour) -> str:
        if colour == self._background:
            return ""
        self._background = colour
        return colour.background


def _paired_rows(grid: Grid) -> Iterator[tuple[Sequence[str], Sequence[str]]]:
    """Yield adjacent row pairs; an unpaired final row is drawn as solid tiles."""
    rows = iter(grid)
    for upper_row in rows:
        yield upper_row, next(rows, upper_row)


def _validate(grid: Grid) -> None:
    if not grid:
        raise ValueError("cannot render an empty grid")

    expected_width = len(grid[0])
    for y, row in enumerate(grid):
        if len(row) != expected_width:
            raise ValueError(
                f"ragged grid: row {y} has {len(row)} tiles, expected {expected_width}"
            )


def render(grid: Grid, palette: Mapping[str, Colour] = DEFAULT_PALETTE) -> str:
    """Render a tile grid as ANSI text, two tiles per character cell."""
    _validate(grid)

    painter = HalfBlockPainter(palette)
    lines = [painter.paint_row(upper, lower) for upper, lower in _paired_rows(grid)]
    return "\n".join(lines) + RESET



def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate a dungeon and print it.")
    parser.add_argument("--seed", type=int, help="seed for a reproducible dungeon")
    arguments = parser.parse_args(argv)

    print(render(generate(arguments.seed)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())