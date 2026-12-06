"""Drives the real Tk window. Skipped when Tk or a display is missing
(CI runs it under xvfb-run)."""

import gc
import os
import time

import pytest

tk = pytest.importorskip("tkinter")

from battleship.client import COLORS, App  # noqa: E402
from tests.helpers import FLEET_B, Player, RunningServer  # noqa: E402

FLEET = [["Destroyer", 4], ["Equalizer", 3], ["Tiger of the Ocean", 2]]


@pytest.fixture
def root():
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"no display: {exc}")
    yield root
    root.destroy()
    gc.collect()  # free Tk objects here, on the main thread


def fill(board, cell):
    return board.itemcget(board.cells[cell], "fill")


def pump(root, until=lambda: False, seconds=5.0):
    end = time.time() + seconds
    while time.time() < end:
        root.update()
        if until():
            return True
        time.sleep(0.02)
    return False


def place_fleet(app):
    app.click_mine((0, 0))  # Destroyer across A1-A4
    app.rotate()
    app.click_mine((2, 0))  # Equalizer down C1-E1
    app.rotate()
    app.click_mine((9, 8))  # Tiger across J9-J10


def test_placing_and_drawing_without_a_server(root):
    app = App(root, "127.0.0.1", 1, connect=False)
    app.handle({"type": "start", "fleet": FLEET, "first": True})
    assert app.status.cget("text").startswith("Place your Destroyer")
    app.hover_on_mine((0, 8))
    assert fill(app.mine, (0, 8)) == COLORS["blocked"]
    app.hover_on_mine((5, 5))
    assert fill(app.mine, (5, 5)) == COLORS["fits"]
    place_fleet(app)
    app.hover_on_mine(None)
    assert fill(app.mine, (0, 3)) == COLORS["ship"] and fill(app.mine, (4, 0)) == COLORS["ship"]
    assert app.btn_ready.winfo_ismapped() or app.btn_ready.winfo_manager() == "pack"
    assert str(app.btn_ready.cget("state")) == "normal"

    app.handle({"type": "placed"})
    app.handle({"type": "turn", "yours": True})
    app.handle({"type": "shot", "by": "you", "cell": [3, 3], "hit": True, "sunk": None, "you_sank": 0, "they_sank": 0})
    app.handle(
        {"type": "shot", "by": "opponent", "cell": [0, 1], "hit": True, "sunk": None, "you_sank": 0, "they_sank": 0}
    )
    assert fill(app.enemy, (3, 3)) == COLORS["hit"]
    assert fill(app.mine, (0, 1)) == COLORS["hit"]
    assert "You sank 0/3" in app.score.cget("text")
    app.handle({"type": "over", "won": True})
    assert app.status.cget("text") == "You won!"
    assert app.btn_again.winfo_manager() == "pack"
    shot_dir = os.environ.get("BATTLESHIP_SCREENSHOTS")
    if shot_dir:
        root.update()
        os.makedirs(shot_dir, exist_ok=True)
        os.system(f"import -window root {shot_dir}/client.png")


def test_full_game_against_a_scripted_opponent(root):
    with RunningServer() as server:
        app = App(root, *server.address)
        assert pump(root, lambda: app.model.phase == "waiting")
        bot = Player(server.address)
        bot.expect("start")
        assert pump(root, lambda: app.model.phase == "placing")

        place_fleet(app)
        app.submit()
        bot.send({"type": "place", "ships": FLEET_B})
        bot.expect("placed")
        bot.expect("turn")
        assert pump(root, lambda: app.model.phase == "playing" and app.model.my_turn)

        targets = [cell for ship in FLEET_B for cell in ship]
        for cell in targets:
            assert pump(root, lambda: app.model.my_turn or app.model.phase == "over")
            app.click_enemy(tuple(cell))
            bot.expect("shot")
            bot.recv()  # turn or over
        assert pump(root, lambda: app.model.phase == "over")
        assert app.model.won is True and app.model.you_sank == 3
        assert app.status.cget("text") == "You won!"
