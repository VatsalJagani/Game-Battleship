import pytest

from battleship.game import FLEET, Board, GameError, Match, parse_cell, ship_cells, validate_fleet
from tests.helpers import FLEET_A, FLEET_B, cells


def test_valid_fleet_is_accepted():
    fleet = validate_fleet(FLEET_A)
    assert [len(s) for s in fleet] == [length for _, length in FLEET]
    assert fleet[0][0] == (0, 0)


@pytest.mark.parametrize(
    "ships, message",
    [
        ("nope", "exactly 3"),
        (FLEET_A[:2], "exactly 3"),
        ([FLEET_A[0][:3], FLEET_A[1], FLEET_A[2]], "4 cells"),
        ([[[0, 0], [0, 1], [0, 3], [0, 4]], FLEET_A[1], FLEET_A[2]], "straight"),  # gap
        ([[[0, 0], [1, 1], [2, 2], [3, 3]], FLEET_A[1], FLEET_A[2]], "straight"),  # diagonal
        ([[[0, 0], [0, 0], [0, 1], [0, 2]], FLEET_A[1], FLEET_A[2]], "straight"),  # repeated cell
        ([FLEET_A[0], [[0, 1], [1, 1], [2, 1]], FLEET_A[2]], "overlap"),
        ([FLEET_A[0], FLEET_A[1], [[9, 9], [9, 10]]], "off the board"),
        ([FLEET_A[0], FLEET_A[1], [[9, 8], [-1, 8]]], "off the board"),
        ([FLEET_A[0], FLEET_A[1], [[9, "8"], [9, 9]]], "row, column"),
        ([FLEET_A[0], FLEET_A[1], [[9, True], [9, 9]]], "row, column"),
    ],
)
def test_bad_fleets_are_rejected(ships, message):
    with pytest.raises(GameError, match=message):
        validate_fleet(ships)


def test_parse_cell():
    assert parse_cell([3, 4]) == (3, 4)
    for bad in (None, [1], [1, 2, 3], ["a", 1], [10, 0], [0, -1]):
        with pytest.raises(GameError):
            parse_cell(bad)


def test_ship_cells():
    assert ship_cells((1, 1), 3, True) == [(1, 1), (1, 2), (1, 3)]
    assert ship_cells((1, 1), 3, False) == [(1, 1), (2, 1), (3, 1)]


def test_board_hits_sinks_and_repeats():
    board = Board.from_fleet(validate_fleet(FLEET_A))
    assert board.receive_shot((5, 5)).hit is False
    first = board.receive_shot((9, 8))
    assert first.hit and first.sunk is None
    second = board.receive_shot((9, 9))
    assert second.sunk == "Tiger of the Ocean" and board.sunk_count() == 1
    assert second.sunk_cells == [(9, 8), (9, 9)]
    with pytest.raises(GameError, match="already"):
        board.receive_shot((9, 9))


def _started_match():
    match = Match()
    match.place(0, FLEET_A)
    match.place(1, FLEET_B)
    return match


def test_turns_hit_keeps_turn_miss_passes():
    match = _started_match()
    with pytest.raises(GameError, match="not your turn"):
        match.fire(1, [0, 0])
    assert match.fire(0, [5, 5]).hit  # player 0 hits player 1's ship
    assert match.turn == 0
    assert not match.fire(0, [0, 0]).hit  # miss passes the turn
    assert match.turn == 1


def test_cannot_fire_before_both_placed_or_place_twice():
    match = Match()
    match.place(0, FLEET_A)
    with pytest.raises(GameError, match="Wait"):
        match.fire(0, [0, 0])
    with pytest.raises(GameError, match="already placed"):
        match.place(0, FLEET_A)


def test_full_game_ends_with_winner():
    match = _started_match()
    for cell in cells(FLEET_B):
        result = match.fire(0, cell)
    assert result.fleet_destroyed
    assert match.over and match.winner == 0
    assert match.sunk_by(0) == 3 and match.sunk_by(1) == 0
    with pytest.raises(GameError, match="over"):
        match.fire(1, [0, 0])


def test_placing_does_not_wipe_the_other_players_ships():
    # The old server cleared both players' ship lists at the start of each
    # player's thread, so a thread that started late could erase ships.
    match = Match()
    match.place(1, FLEET_B)
    match.place(0, FLEET_A)
    assert match.boards[1].ships and match.boards[0].ships
    assert match.boards[1].sunk_count() == 0
