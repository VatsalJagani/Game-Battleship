from battleship.model import ClientModel, cell_name


def _placing():
    m = ClientModel()
    m.apply({"type": "start", "fleet": [["Destroyer", 4], ["Equalizer", 3], ["Tiger of the Ocean", 2]], "first": True})
    return m


def test_placing_flow_and_preview():
    m = _placing()
    assert m.status.startswith("Place your Destroyer")
    cells, fits = m.preview((0, 8))
    assert not fits and cells == [(0, 8), (0, 9)]  # runs off the board
    assert m.place((0, 0))
    cells, fits = m.preview((0, 2))
    assert not fits  # overlaps the Destroyer
    m.rotate()
    assert "down" in m.status
    assert m.place((1, 0))
    assert m.place((9, 0)) is False  # 2 down from row 9 is off the board
    m.rotate()
    assert m.place((9, 0))
    assert m.can_submit()
    assert m.fleet_message()["ships"][1] == [[1, 0], [2, 0], [3, 0]]
    m.reset()
    assert m.placed == [] and not m.can_submit()


def test_firing_and_results():
    m = _placing()
    m.apply({"type": "placed"})
    assert m.phase == "ready"
    m.apply({"type": "turn", "yours": True})
    assert m.can_fire((4, 4))
    m.apply({"type": "shot", "by": "you", "cell": [4, 4], "hit": True, "sunk": None, "you_sank": 0, "they_sank": 0})
    assert m.shots_fired[(4, 4)] == "hit" and not m.can_fire((4, 4))
    m.apply(
        {"type": "shot", "by": "opponent", "cell": [1, 1], "hit": False, "sunk": None, "you_sank": 0, "they_sank": 0}
    )
    assert m.shots_taken[(1, 1)] == "miss" and m.notice == "They missed."
    m.apply(
        {
            "type": "shot",
            "by": "you",
            "cell": [4, 5],
            "hit": True,
            "sunk": "Equalizer",
            "sunk_cells": [[4, 3], [4, 4], [4, 5]],
            "you_sank": 1,
            "they_sank": 0,
        }
    )
    assert m.sunk_cells_enemy == {(4, 3), (4, 4), (4, 5)} and not m.sunk_cells_mine
    assert m.notice == "You sank their Equalizer!" and m.you_sank == 1
    m.apply({"type": "turn", "yours": False})
    assert not m.can_fire((0, 0)) and m.status == "Enemy's turn..."
    m.apply({"type": "over", "won": False})
    assert m.phase == "over" and m.status.startswith("You lost")


def test_opponent_left_and_disconnect():
    m = _placing()
    m.apply({"type": "opponent_left"})
    assert m.phase == "left"
    m.disconnected()
    assert m.phase == "left"  # keeps the clearer message
    fresh = ClientModel()
    fresh.disconnected("Can't reach the server.")
    assert fresh.phase == "error" and fresh.status == "Can't reach the server."


def test_errors_show_as_notice():
    m = _placing()
    m.apply({"type": "error", "message": "It's not your turn."})
    assert m.notice == "It's not your turn."


def test_cell_name():
    assert cell_name((0, 0)) == "A1" and cell_name((9, 9)) == "J10"
