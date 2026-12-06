"""Messages are JSON objects, one per line, over TCP.

TCP is a byte stream, so two messages sent back to back can arrive in one
recv() call. Reading whole lines keeps them apart.
"""

from __future__ import annotations

import json
import socket

MAX_LINE = 8192


class ProtocolError(Exception):
    pass


def encode(message: dict) -> bytes:
    return json.dumps(message, separators=(",", ":")).encode() + b"\n"


def send(sock: socket.socket, message: dict) -> None:
    sock.sendall(encode(message))


class Reader:
    """Reads one JSON object per line. Returns None when the peer closes."""

    def __init__(self, sock: socket.socket) -> None:
        self.sock = sock
        self.buffer = b""

    def read(self) -> dict | None:
        while b"\n" not in self.buffer:
            if len(self.buffer) > MAX_LINE:
                raise ProtocolError("Message too long.")
            chunk = self.sock.recv(4096)
            if not chunk:
                return None
            self.buffer += chunk
        line, self.buffer = self.buffer.split(b"\n", 1)
        if len(line) > MAX_LINE:
            raise ProtocolError("Message too long.")
        try:
            message = json.loads(line)
        except (ValueError, UnicodeDecodeError) as exc:
            raise ProtocolError("Message is not valid JSON.") from exc
        if not isinstance(message, dict) or not isinstance(message.get("type"), str):
            raise ProtocolError("Message needs a type.")
        return message
