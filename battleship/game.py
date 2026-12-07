"""Game rules. No networking and no GUI, so everything here is unit tested."""

from __future__ import annotations

from dataclasses import dataclass, field

SIZE = 10
FLEET: tuple[tuple[str, int], ...] = (
    ("Destroyer", 4),
    ("Equalizer", 3),
    ("Tiger of the Ocean", 2),
)

Cell = tuple[int, int]


class GameError(Exception):
    """A move or message that breaks the rules. The message is safe to show."""


def in_bounds(cell: Cell) -> bool:
    row, col = cell
    return 0 <= row < SIZE and 0 <= col < SIZE


def ship_cells(start: Cell, length: int, horizontal: bool) -> list[Cell]:
    row, col = start
    if horizontal:
        return [(row, col + i) for i in range(length)]
    return [(row + i, col) for i in range(length)]


def parse_cell(value) -> Cell:
    """Turn [row, col] from the network into a checked (row, col) tuple."""
    if (
        not isinstance(value, (list, tuple))
        or len(value) != 2
        or not all(isinstance(v, int) and not isinstance(v, bool) for v in value)
    ):
        raise GameError("A cell must be [row, column].")
    cell = (value[0], value[1])
    if not in_bounds(cell):
        raise GameError("That cell is off the board.")
    return cell


def _is_straight_line(cells: list[Cell]) -> bool:
    rows = {r for r, _ in cells}
    cols = {c for _, c in cells}
    if len(rows) == 1:
        line = sorted(c for _, c in cells)
    elif len(cols) == 1:
        line = sorted(r for r, _ in cells)
    else:
        return False
    return line == list(range(line[0], line[0] + len(line)))


def validate_fleet(ships) -> list[list[Cell]]:
    """Check a player's ships against FLEET. Ships come in FLEET order."""
    if not isinstance(ships, list) or len(ships) != len(FLEET):
        raise GameError(f"Place exactly {len(FLEET)} ships.")
    taken: set[Cell] = set()
    fleet: list[list[Cell]] = []
    for (name, length), ship in zip(FLEET, ships, strict=True):
        if not isinstance(ship, list) or len(ship) != length:
            raise GameError(f"{name} must be {length} cells long.")
        cells = [parse_cell(c) for c in ship]
        if len(set(cells)) != length or not _is_straight_line(cells):
            raise GameError(f"{name} must be one straight line.")
        if taken.intersection(cells):
            raise GameError("Ships can't overlap.")
        taken.update(cells)
        fleet.append(cells)
    return fleet


@dataclass
class ShotResult:
    cell: Cell
    hit: bool
    sunk: str | None = None
    sunk_cells: list[Cell] = field(default_factory=list)
    fleet_destroyed: bool = False


@dataclass
class Board:
    ships: dict[str, set[Cell]]
    shots: set[Cell] = field(default_factory=set)

    @classmethod
    def from_fleet(cls, fleet: list[list[Cell]]) -> Board:
        return cls({name: set(cells) for (name, _), cells in zip(FLEET, fleet, strict=True)})

    def receive_shot(self, cell: Cell) -> ShotResult:
        if cell in self.shots:
            raise GameError("You already fired at that cell.")
        self.shots.add(cell)
        for name, cells in self.ships.items():
            if cell in cells:
                if cells <= self.shots:
                    return ShotResult(cell, True, name, sorted(cells), self.all_sunk())
                return ShotResult(cell, True)
        return ShotResult(cell, False)

    def sunk_count(self) -> int:
        return sum(1 for cells in self.ships.values() if cells <= self.shots)

    def all_sunk(self) -> bool:
        return self.sunk_count() == len(self.ships)


class Match:
    """One game between player 0 and player 1.

    Player 0 shoots first. A hit gives the shooter another turn; a miss passes
    the turn, as in the original game.
    """

    def __init__(self) -> None:
        self.boards: list[Board | None] = [None, None]
        self.turn = 0
        self.winner: int | None = None

    @property
    def started(self) -> bool:
        return all(b is not None for b in self.boards)

    @property
    def over(self) -> bool:
        return self.winner is not None

    def place(self, player: int, ships) -> None:
        if self.boards[player] is not None:
            raise GameError("Your ships are already placed.")
        self.boards[player] = Board.from_fleet(validate_fleet(ships))

    def fire(self, player: int, cell) -> ShotResult:
        if self.over:
            raise GameError("The game is over.")
        if not self.started:
            raise GameError("Wait until both players have placed their ships.")
        if player != self.turn:
            raise GameError("It's not your turn.")
        target = self.boards[1 - player]
        assert target is not None
        result = target.receive_shot(parse_cell(cell))
        if result.fleet_destroyed:
            self.winner = player
        elif not result.hit:
            self.turn = 1 - player
        return result

    def sunk_by(self, player: int) -> int:
        """How many of the opponent's ships this player has sunk."""
        board = self.boards[1 - player]
        return board.sunk_count() if board else 0
