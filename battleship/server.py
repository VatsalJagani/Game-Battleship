"""Battleship server: pairs players as they connect and runs each game.

    python -m battleship.server --port 5050

It listens on 127.0.0.1 by default. Use --host 0.0.0.0 to accept players
from other machines on your network.
"""

from __future__ import annotations

import argparse
import logging
import queue
import socket
import threading

from . import protocol
from .game import FLEET, GameError, Match

log = logging.getLogger("battleship.server")

IDLE_TIMEOUT = 15 * 60  # seconds a player may stay silent before being dropped


class Session(threading.Thread):
    """Runs one match. All game state changes happen on this thread."""

    def __init__(self, conns: list[socket.socket]) -> None:
        super().__init__(daemon=True)
        self.conns = conns
        self.match = Match()
        self.events: queue.Queue = queue.Queue()

    def _read_loop(self, player: int) -> None:
        reader = protocol.Reader(self.conns[player])
        while True:
            try:
                message = reader.read()
            except protocol.ProtocolError as exc:
                self._send(player, {"type": "error", "message": str(exc)})
                message = None
            except OSError:
                message = None
            self.events.put((player, message))
            if message is None:
                return

    def _send(self, player: int, message: dict) -> None:
        try:
            protocol.send(self.conns[player], message)
        except OSError:
            pass  # the read loop will notice the closed socket

    def _both(self, build) -> None:
        for player in (0, 1):
            self._send(player, build(player))

    def _close(self) -> None:
        for conn in self.conns:
            try:
                conn.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            conn.close()

    def run(self) -> None:
        for player in (0, 1):
            threading.Thread(target=self._read_loop, args=(player,), daemon=True).start()
        self._both(lambda p: {"type": "start", "fleet": [list(s) for s in FLEET], "first": p == 0})
        log.info("Game started")
        try:
            while not self.match.over:
                player, message = self.events.get()
                if message is None:
                    self._send(1 - player, {"type": "opponent_left"})
                    log.info("A player left; game ended")
                    return
                try:
                    self._on_message(player, message)
                except GameError as exc:
                    self._send(player, {"type": "error", "message": str(exc)})
            log.info("Game over")
        finally:
            self._close()

    def _on_message(self, player: int, message: dict) -> None:
        kind = message["type"]
        if kind == "place":
            self.match.place(player, message.get("ships"))
            self._send(player, {"type": "placed"})
            if self.match.started:
                self._both(lambda p: {"type": "turn", "yours": p == self.match.turn})
        elif kind == "fire":
            result = self.match.fire(player, message.get("cell"))
            self._both(
                lambda p: {
                    "type": "shot",
                    "by": "you" if p == player else "opponent",
                    "cell": list(result.cell),
                    "hit": result.hit,
                    "sunk": result.sunk,
                    "sunk_cells": [list(c) for c in result.sunk_cells],
                    "you_sank": self.match.sunk_by(p),
                    "they_sank": self.match.sunk_by(1 - p),
                }
            )
            if self.match.over:
                self._both(lambda p: {"type": "over", "won": p == self.match.winner})
            else:
                self._both(lambda p: {"type": "turn", "yours": p == self.match.turn})
        else:
            raise GameError(f"Unknown message type: {kind}")


class Server:
    def __init__(self, host: str = "127.0.0.1", port: int = 5050) -> None:
        self.sock = socket.create_server((host, port))
        self.sock.settimeout(0.5)  # wake up now and then to notice shutdown()
        self.address = self.sock.getsockname()[:2]
        self._stopped = threading.Event()

    def serve_forever(self) -> None:
        waiting: socket.socket | None = None
        log.info("Listening on %s:%s", *self.address)
        while not self._stopped.is_set():
            try:
                conn, addr = self.sock.accept()
            except TimeoutError:
                continue
            except OSError:
                break
            conn.settimeout(IDLE_TIMEOUT)
            log.info("Player connected from %s", addr[0])
            if waiting is not None and not _still_connected(waiting):
                waiting.close()
                waiting = None
            if waiting is None:
                waiting = conn
                try:
                    protocol.send(conn, {"type": "waiting"})
                except OSError:
                    conn.close()
                    waiting = None
            else:
                Session([waiting, conn]).start()
                waiting = None
        if waiting is not None:
            waiting.close()

    def shutdown(self) -> None:
        self._stopped.set()
        self.sock.close()


def _still_connected(conn: socket.socket) -> bool:
    """True if a waiting player hasn't hung up. Waiting players send nothing."""
    conn.setblocking(False)
    try:
        return conn.recv(1, socket.MSG_PEEK) != b""
    except BlockingIOError:
        return True
    except OSError:
        return False
    finally:
        conn.setblocking(True)
        conn.settimeout(IDLE_TIMEOUT)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Run a Battleship server.")
    parser.add_argument(
        "--host", default="127.0.0.1", help="address to listen on (default 127.0.0.1; use 0.0.0.0 for your network)"
    )
    parser.add_argument("--port", type=int, default=5050, help="port to listen on (default 5050)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    server = Server(args.host, args.port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()
        log.info("Server stopped")


if __name__ == "__main__":
    main()
