"""Client-side state. Kept apart from Tk so it can be tested without a screen."""

from __future__ import annotations

from .game import FLEET, SIZE, Cell, in_bounds, ship_cells


class ClientModel:
    def __init__(self) -> None:
        self.phase = "connecting"  # waiting, placing, ready, playing, over, left, error
        self.fleet: list[tuple[str, int]] = list(FLEET)
        self.placed: list[list[Cell]] = []
        self.horizontal = True
        self.my_turn = False
        self.first = False
        self.won: bool | None = None
        self.shots_fired: dict[Cell, str] = {}  # on the enemy board: "hit" / "miss"
        self.shots_taken: dict[Cell, str] = {}  # on my board
        self.you_sank = 0
        self.they_sank = 0
        self.sunk_enemy: list[str] = []
        self.sunk_cells_enemy: set[Cell] = set()  # cells of enemy ships I sank
        self.sunk_cells_mine: set[Cell] = set()  # cells of my ships they sank
        self.status = "Connecting to the server..."
        self.notice = ""

    # ---- placing ships -------------------------------------------------
    @property
    def next_ship(self) -> tuple[str, int] | None:
        if len(self.placed) < len(self.fleet):
            return self.fleet[len(self.placed)]
        return None

    @property
    def my_cells(self) -> set[Cell]:
        return {cell for ship in self.placed for cell in ship}

    def preview(self, cell: Cell) -> tuple[list[Cell], bool]:
        """Cells the next ship would cover from `cell`, and whether it fits."""
        ship = self.next_ship
        if self.phase != "placing" or ship is None:
            return [], False
        cells = ship_cells(cell, ship[1], self.horizontal)
        fits = all(in_bounds(c) for c in cells) and not self.my_cells.intersection(cells)
        return [c for c in cells if in_bounds(c)], fits

    def place(self, cell: Cell) -> bool:
        cells, fits = self.preview(cell)
        if not fits:
            return False
        self.placed.append(cells)
        self._update_placing_status()
        return True

    def rotate(self) -> None:
        self.horizontal = not self.horizontal
        if self.phase == "placing":
            self._update_placing_status()

    def reset(self) -> None:
        if self.phase == "placing":
            self.placed = []
            self._update_placing_status()

    def can_submit(self) -> bool:
        return self.phase == "placing" and self.next_ship is None

    def fleet_message(self) -> dict:
        return {"type": "place", "ships": [[list(c) for c in ship] for ship in self.placed]}

    def submitted(self) -> None:
        self.phase = "ready"
        self.status = "Waiting for your opponent to place their ships..."
        self.notice = ""

    def _update_placing_status(self) -> None:
        ship = self.next_ship
        direction = "across" if self.horizontal else "down"
        if ship:
            self.status = f"Place your {ship[0]} ({ship[1]} cells, {direction})"
        else:
            self.status = "Fleet ready. Press Ready to start."

    # ---- firing --------------------------------------------------------
    def can_fire(self, cell: Cell) -> bool:
        return self.phase == "playing" and self.my_turn and cell not in self.shots_fired

    # ---- server messages -----------------------------------------------
    def apply(self, message: dict) -> None:
        kind = message.get("type")
        if kind == "waiting":
            self.phase = "waiting"
            self.status = "Waiting for an opponent to join..."
        elif kind == "start":
            self.phase = "placing"
            self.fleet = [(str(name), int(size)) for name, size in message.get("fleet", FLEET)]
            self.first = bool(message.get("first"))
            self.notice = "Click your board to place ships. Press R to rotate."
            self._update_placing_status()
        elif kind == "placed":
            self.submitted()
        elif kind == "turn":
            self.phase = "playing"
            self.my_turn = bool(message.get("yours"))
            self.status = "Your turn: fire at the enemy board" if self.my_turn else "Enemy's turn..."
        elif kind == "shot":
            cell = (int(message["cell"][0]), int(message["cell"][1]))
            mark = "hit" if message.get("hit") else "miss"
            sunk = message.get("sunk")
            sunk_cells = {(int(r), int(c)) for r, c in message.get("sunk_cells") or []}
            if message.get("by") == "you":
                self.sunk_cells_enemy |= sunk_cells
                self.shots_fired[cell] = mark
                if sunk:
                    self.sunk_enemy.append(sunk)
                self.notice = f"You sank their {sunk}!" if sunk else ("Hit!" if mark == "hit" else "Miss.")
            else:
                self.sunk_cells_mine |= sunk_cells
                self.shots_taken[cell] = mark
                self.notice = (
                    f"They sank your {sunk}." if sunk else ("They hit your ship." if mark == "hit" else "They missed.")
                )
            self.you_sank = int(message.get("you_sank", self.you_sank))
            self.they_sank = int(message.get("they_sank", self.they_sank))
        elif kind == "over":
            self.phase = "over"
            self.my_turn = False
            self.won = bool(message.get("won"))
            self.status = "You won!" if self.won else "You lost. Better luck next time."
        elif kind == "opponent_left":
            self.phase = "left"
            self.my_turn = False
            self.status = "Your opponent left the game."
        elif kind == "error":
            self.notice = str(message.get("message", "Something went wrong."))

    def disconnected(self, reason: str = "") -> None:
        if self.phase not in ("over", "left"):
            self.phase = "error"
            self.my_turn = False
            self.status = reason or "Lost connection to the server."


def cell_name(cell: Cell) -> str:
    """(0, 0) -> 'A1'. Rows are letters, columns are numbers."""
    return f"{'ABCDEFGHIJ'[cell[0]]}{cell[1] + 1}"


assert SIZE <= 10
