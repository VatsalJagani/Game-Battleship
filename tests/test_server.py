import time

from tests.helpers import FLEET_A, FLEET_B, Player, RunningServer, cells


def _start_game(server):
    one = Player(server.address)
    one.expect("waiting")
    two = Player(server.address)
    start_one, start_two = one.expect("start"), two.expect("start")
    assert start_one["first"] is True and start_two["first"] is False
    assert [s[1] for s in start_one["fleet"]] == [4, 3, 2]
    return one, two


def _place_both(one, two):
    one.send({"type": "place", "ships": FLEET_A})
    one.expect("placed")
    two.send({"type": "place", "ships": FLEET_B})
    two.expect("placed")
    assert one.expect("turn")["yours"] is True
    assert two.expect("turn")["yours"] is False


def test_full_game_over_the_network():
    with RunningServer() as server:
        one, two = _start_game(server)
        _place_both(one, two)
        # Player one sinks everything; every hit keeps the turn.
        for cell in cells(FLEET_B):
            one.send({"type": "fire", "cell": cell})
            mine, theirs = one.expect("shot"), two.expect("shot")
            assert mine["by"] == "you" and theirs["by"] == "opponent"
            assert mine["hit"] and theirs["cell"] == cell
            nxt = one.recv()
            two.recv()
            if nxt["type"] == "over":
                break
            assert nxt == {"type": "turn", "yours": True}
        assert nxt == {"type": "over", "won": True}
        assert mine["you_sank"] == 3 and theirs["they_sank"] == 3
        assert sorted(mine["sunk_cells"]) == sorted(FLEET_B[-1])
        assert one.recv() is None and two.recv() is None  # server closes the game


def test_miss_passes_turn_and_out_of_turn_is_refused():
    with RunningServer() as server:
        one, two = _start_game(server)
        _place_both(one, two)
        two.send({"type": "fire", "cell": [0, 0]})
        assert "not your turn" in two.expect("error")["message"]
        one.send({"type": "fire", "cell": [9, 0]})  # water
        assert one.expect("shot")["hit"] is False
        two.expect("shot")
        assert one.expect("turn")["yours"] is False
        assert two.expect("turn")["yours"] is True
        two.send({"type": "fire", "cell": [9, 0]})
        two.expect("shot")
        one.expect("shot")
        one.expect("turn")
        two.expect("turn")
        one.send({"type": "fire", "cell": [9, 0]})
        assert "already" in one.expect("error")["message"]


def test_invalid_fleet_and_unknown_messages_get_errors():
    with RunningServer() as server:
        one, two = _start_game(server)
        one.send({"type": "place", "ships": [[[0, 0]]]})
        assert "exactly 3" in one.expect("error")["message"]
        one.send({"type": "hack"})
        assert "Unknown" in one.expect("error")["message"]
        one.send({"type": "fire", "cell": [0, 0]})
        assert "Wait" in one.expect("error")["message"]
        one.send({"type": "place", "ships": FLEET_A})
        one.expect("placed")


def test_opponent_leaving_is_reported():
    with RunningServer() as server:
        one, two = _start_game(server)
        two.close()
        assert one.expect("opponent_left")
        assert one.recv() is None


def test_garbage_input_ends_that_game_cleanly():
    with RunningServer() as server:
        one, two = _start_game(server)
        one.sock.sendall(b"this is not json\n")
        assert "JSON" in one.expect("error")["message"]
        assert two.expect("opponent_left")


def test_waiting_player_who_left_is_not_paired():
    with RunningServer() as server:
        ghost = Player(server.address)
        ghost.expect("waiting")
        ghost.close()
        time.sleep(0.2)
        one = Player(server.address)
        one.expect("waiting")
        two = Player(server.address)
        assert one.expect("start") and two.expect("start")


def test_two_games_run_at_once():
    with RunningServer() as server:
        a1, a2 = _start_game(server)
        b1, b2 = _start_game(server)
        _place_both(b1, b2)
        _place_both(a1, a2)
