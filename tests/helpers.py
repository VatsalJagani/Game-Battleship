import socket
import threading

from battleship import protocol
from battleship.server import Server

# A valid fleet in FLEET order: 4 across, 3 down, 2 across.
FLEET_A = [[[0, 0], [0, 1], [0, 2], [0, 3]], [[2, 0], [3, 0], [4, 0]], [[9, 8], [9, 9]]]
FLEET_B = [[[5, 5], [5, 6], [5, 7], [5, 8]], [[0, 9], [1, 9], [2, 9]], [[7, 0], [7, 1]]]


def cells(fleet):
    return [cell for ship in fleet for cell in ship]


class Player:
    def __init__(self, address):
        self.sock = socket.create_connection(address, timeout=5)
        self.reader = protocol.Reader(self.sock)

    def send(self, message):
        protocol.send(self.sock, message)

    def recv(self):
        return self.reader.read()

    def expect(self, kind):
        message = self.recv()
        assert message is not None, f"connection closed while waiting for {kind}"
        assert message["type"] == kind, message
        return message

    def close(self):
        self.sock.close()


class RunningServer:
    def __enter__(self):
        self.server = Server("127.0.0.1", 0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        return self.server

    def __exit__(self, *exc):
        self.server.shutdown()
        self.thread.join(timeout=5)
