"""Battleship client window.

    python -m battleship.client [HOST] [PORT]

HOST defaults to 127.0.0.1 and PORT to 5050.
"""

from __future__ import annotations

import argparse
import queue
import socket
import threading
import tkinter as tk
from tkinter import font as tkfont

from . import protocol
from .game import SIZE, Cell
from .model import ClientModel

CELL = 34
PAD = 26  # room for row letters and column numbers

COLORS = {
    "bg": "#f4f6fb",
    "card": "#ffffff",
    "text": "#1f2937",
    "muted": "#6b7280",
    "accent": "#2563eb",
    "water": "#e3eefb",
    "line": "#c9d8ec",
    "ship": "#334155",
    "fits": "#93c5fd",
    "blocked": "#fca5a5",
    "hit": "#ef4444",
    "sunk": "#991b1b",
    "miss": "#94a3b8",
    "aim": "#bfdbfe",
    "win": "#16a34a",
    "lose": "#dc2626",
}


class Connection:
    """Socket plus a reader thread. Messages land on `inbox` for the Tk thread."""

    def __init__(self, host: str, port: int) -> None:
        self.host, self.port = host, port
        self.inbox: queue.Queue = queue.Queue()
        self.sock: socket.socket | None = None
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self) -> None:
        try:
            self.sock = socket.create_connection((self.host, self.port), timeout=10)
            self.sock.settimeout(None)
            reader = protocol.Reader(self.sock)
            while True:
                message = reader.read()
                if message is None:
                    break
                self.inbox.put(message)
        except (OSError, protocol.ProtocolError) as exc:
            self.inbox.put({"type": "_disconnected", "reason": f"Can't reach the server ({exc.__class__.__name__})."})
            return
        self.inbox.put({"type": "_disconnected", "reason": ""})

    def send(self, message: dict) -> None:
        if self.sock is not None:
            try:
                protocol.send(self.sock, message)
            except OSError:
                self.inbox.put({"type": "_disconnected", "reason": ""})

    def close(self) -> None:
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass


class Board(tk.Canvas):
    def __init__(self, master, title: str, on_click, on_hover) -> None:
        size = PAD + SIZE * CELL + 2
        super().__init__(master, width=size, height=size, bg=COLORS["card"], highlightthickness=0)
        self.title = title
        self.on_click, self.on_hover = on_click, on_hover
        self.bind("<Button-1>", self._click)
        self.bind("<Motion>", self._motion)
        self.bind("<Leave>", lambda _e: self.on_hover(None))
        small = (tkfont.nametofont("TkDefaultFont").actual("family"), 9)
        for i in range(SIZE):
            self.create_text(PAD + i * CELL + CELL / 2, PAD / 2, text=str(i + 1), fill=COLORS["muted"], font=small)
            self.create_text(PAD / 2, PAD + i * CELL + CELL / 2, text="ABCDEFGHIJ"[i], fill=COLORS["muted"], font=small)
        self.cells: dict[Cell, int] = {}
        self.marks: dict[Cell, int] = {}
        for r in range(SIZE):
            for c in range(SIZE):
                x, y = PAD + c * CELL, PAD + r * CELL
                self.cells[(r, c)] = self.create_rectangle(
                    x, y, x + CELL, y + CELL, fill=COLORS["water"], outline=COLORS["line"]
                )

    def _cell_at(self, event) -> Cell | None:
        c = (event.x - PAD) // CELL
        r = (event.y - PAD) // CELL
        if 0 <= r < SIZE and 0 <= c < SIZE:
            return (int(r), int(c))
        return None

    def _click(self, event) -> None:
        cell = self._cell_at(event)
        if cell is not None:
            self.on_click(cell)

    def _motion(self, event) -> None:
        self.on_hover(self._cell_at(event))

    def paint(self, fills: dict[Cell, str], marks: dict[Cell, str]) -> None:
        for cell, item in self.cells.items():
            self.itemconfigure(item, fill=fills.get(cell, COLORS["water"]))
        for item in self.marks.values():
            self.delete(item)
        self.marks = {}
        for (r, c), mark in marks.items():
            cx, cy = PAD + c * CELL + CELL / 2, PAD + r * CELL + CELL / 2
            if mark == "hit":
                d = CELL * 0.28
                self.marks[(r, c)] = self.create_line(
                    cx - d, cy - d, cx + d, cy + d, cx, cy, cx + d, cy - d, cx - d, cy + d, fill="#ffffff", width=3
                )
            else:
                d = 4
                self.marks[(r, c)] = self.create_oval(cx - d, cy - d, cx + d, cy + d, fill=COLORS["miss"], outline="")


class App:
    def __init__(self, root: tk.Tk, host: str, port: int, connect: bool = True) -> None:
        self.root, self.host, self.port = root, host, port
        root.title("Battleship")
        root.configure(bg=COLORS["bg"])
        root.resizable(False, False)
        # Plain font tuples, not Font objects: a Font's __del__ calls into Tk and
        # must not run on another thread during garbage collection.
        family = tkfont.nametofont("TkDefaultFont").actual("family")
        self.f_title = (family, 16, "bold")
        self.f_body = (family, 11)

        self.model = ClientModel()
        self.conn: Connection | None = None
        self.hover_mine: Cell | None = None
        self.hover_enemy: Cell | None = None
        self._build()
        root.bind("<KeyPress-r>", lambda _e: self.rotate())
        root.bind("<KeyPress-R>", lambda _e: self.rotate())
        if connect:
            self.connect()
        self._poll()

    # ---- layout --------------------------------------------------------
    def _build(self) -> None:
        bg = COLORS["bg"]
        outer = tk.Frame(self.root, bg=bg, padx=20, pady=16)
        outer.pack()
        self.status = tk.Label(outer, font=self.f_title, bg=bg, fg=COLORS["text"], anchor="w")
        self.status.pack(fill="x")
        self.notice = tk.Label(outer, font=self.f_body, bg=bg, fg=COLORS["muted"], anchor="w")
        self.notice.pack(fill="x", pady=(2, 12))

        boards = tk.Frame(outer, bg=bg)
        boards.pack()
        self.mine = self._board_card(boards, "Your fleet", self.click_mine, self.hover_on_mine, 0)
        self.enemy = self._board_card(boards, "Enemy waters", self.click_enemy, self.hover_on_enemy, 1)

        bar = tk.Frame(outer, bg=bg)
        bar.pack(fill="x", pady=(14, 0))
        self.score = tk.Label(bar, font=self.f_body, bg=bg, fg=COLORS["text"])
        self.score.pack(side="left")
        self.btn_ready = self._button(bar, "Ready", self.submit, primary=True)
        self.btn_reset = self._button(bar, "Reset", self.reset)
        self.btn_rotate = self._button(bar, "Rotate (R)", self.rotate)
        self.btn_again = self._button(bar, "Play again", self.play_again, primary=True)

    def _board_card(self, parent, title: str, on_click, on_hover, column: int) -> Board:
        card = tk.Frame(
            parent, bg=COLORS["card"], padx=12, pady=10, highlightbackground=COLORS["line"], highlightthickness=1
        )
        card.grid(row=0, column=column, padx=(0 if column == 0 else 16, 0))
        tk.Label(card, text=title, font=self.f_body, bg=COLORS["card"], fg=COLORS["text"]).pack(anchor="w")
        board = Board(card, title, on_click, on_hover)
        board.pack(pady=(6, 0))
        return board

    def _button(self, parent, text: str, command, primary: bool = False) -> tk.Button:
        colors = (COLORS["accent"], "#ffffff") if primary else (COLORS["card"], COLORS["text"])
        return tk.Button(
            parent,
            text=text,
            command=command,
            font=self.f_body,
            bg=colors[0],
            fg=colors[1],
            activebackground=colors[0],
            activeforeground=colors[1],
            relief="flat",
            padx=14,
            pady=6,
            cursor="hand2",
            highlightthickness=1,
            highlightbackground=COLORS["line"],
            disabledforeground="#ffffff" if primary else COLORS["muted"],
        )

    # ---- networking ----------------------------------------------------
    def connect(self) -> None:
        self.conn = Connection(self.host, self.port)

    def _poll(self) -> None:
        if self.conn is not None:
            while True:
                try:
                    message = self.conn.inbox.get_nowait()
                except queue.Empty:
                    break
                self.handle(message)
        self.root.after(50, self._poll)

    def handle(self, message: dict) -> None:
        if message.get("type") == "_disconnected":
            self.model.disconnected(message.get("reason", ""))
        else:
            self.model.apply(message)
        self.render()

    # ---- actions -------------------------------------------------------
    def click_mine(self, cell: Cell) -> None:
        if self.model.place(cell):
            self.render()

    def click_enemy(self, cell: Cell) -> None:
        if self.model.can_fire(cell) and self.conn is not None:
            self.model.my_turn = False  # wait for the server's answer
            self.conn.send({"type": "fire", "cell": list(cell)})
            self.render()

    def hover_on_mine(self, cell: Cell | None) -> None:
        self.hover_mine = cell
        self.render()

    def hover_on_enemy(self, cell: Cell | None) -> None:
        self.hover_enemy = cell
        self.render()

    def rotate(self) -> None:
        self.model.rotate()
        self.render()

    def reset(self) -> None:
        self.model.reset()
        self.render()

    def submit(self) -> None:
        if self.model.can_submit() and self.conn is not None:
            self.conn.send(self.model.fleet_message())
            self.model.submitted()
            self.render()

    def play_again(self) -> None:
        if self.conn is not None:
            self.conn.close()
        self.model = ClientModel()
        self.connect()
        self.render()

    # ---- drawing -------------------------------------------------------
    def render(self) -> None:
        m = self.model
        self.status.configure(
            text=m.status, fg=(COLORS["win"] if m.won else COLORS["lose"] if m.won is False else COLORS["text"])
        )
        self.notice.configure(text=m.notice)
        total = len(m.fleet)
        self.score.configure(
            text=f"You sank {m.you_sank}/{total}    They sank {m.they_sank}/{total}"
            if m.phase in ("playing", "over", "left")
            else ""
        )

        fills = {cell: COLORS["ship"] for cell in m.my_cells}
        if self.hover_mine is not None:
            cells, fits = m.preview(self.hover_mine)
            for cell in cells:
                fills[cell] = COLORS["fits"] if fits else COLORS["blocked"]
        for cell, mark in m.shots_taken.items():
            if mark == "hit":
                fills[cell] = COLORS["sunk"] if cell in m.sunk_cells_mine else COLORS["hit"]
        self.mine.paint(fills, m.shots_taken)

        enemy_fills = {
            cell: COLORS["sunk"] if cell in m.sunk_cells_enemy else COLORS["hit"]
            for cell, mark in m.shots_fired.items()
            if mark == "hit"
        }
        if self.hover_enemy is not None and m.can_fire(self.hover_enemy):
            enemy_fills[self.hover_enemy] = COLORS["aim"]
        self.enemy.paint(enemy_fills, m.shots_fired)
        self.enemy.configure(cursor="crosshair" if m.phase == "playing" and m.my_turn else "")
        self.mine.configure(cursor="hand2" if m.phase == "placing" else "")

        placing = m.phase == "placing"
        self._show(self.btn_ready, placing, enabled=m.can_submit())
        ready_bg = COLORS["accent"] if m.can_submit() else COLORS["line"]
        self.btn_ready.configure(bg=ready_bg, activebackground=ready_bg)
        self._show(self.btn_reset, placing, enabled=bool(m.placed))
        self._show(self.btn_rotate, placing)
        self._show(self.btn_again, m.phase in ("over", "left", "error"))

    @staticmethod
    def _show(button: tk.Button, visible: bool, enabled: bool = True) -> None:
        if visible:
            button.pack(side="right", padx=(8, 0))
            button.configure(state="normal" if enabled else "disabled")
        else:
            button.pack_forget()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Play Battleship.")
    parser.add_argument("host", nargs="?", default="127.0.0.1", help="server address (default 127.0.0.1)")
    parser.add_argument("port", nargs="?", type=int, default=5050, help="server port (default 5050)")
    args = parser.parse_args(argv)
    root = tk.Tk()
    App(root, args.host, args.port)
    root.mainloop()


if __name__ == "__main__":
    main()
