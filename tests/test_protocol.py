import socket
import threading

import pytest

from battleship import protocol


def _pair():
    return socket.socketpair()


def test_two_messages_in_one_packet_are_read_separately():
    a, b = _pair()
    a.sendall(protocol.encode({"type": "shot"}) + protocol.encode({"type": "turn"}))
    reader = protocol.Reader(b)
    assert reader.read() == {"type": "shot"}
    assert reader.read() == {"type": "turn"}


def test_message_split_across_packets():
    a, b = _pair()
    data = protocol.encode({"type": "fire", "cell": [1, 2]})
    a.sendall(data[:5])
    reader = protocol.Reader(b)
    a.sendall(data[5:])
    assert reader.read() == {"type": "fire", "cell": [1, 2]}


def test_closed_connection_returns_none():
    a, b = _pair()
    a.close()
    assert protocol.Reader(b).read() is None


@pytest.mark.parametrize("payload", [b"not json\n", b"[1,2]\n", b'{"no":"type"}\n', b"\xff\xfe\n"])
def test_bad_messages_raise(payload):
    a, b = _pair()
    a.sendall(payload)
    with pytest.raises(protocol.ProtocolError):
        protocol.Reader(b).read()


def test_oversized_message_raises():
    a, b = _pair()

    # A socket pair's buffer can be smaller than MAX_LINE (8 KB on macOS), so
    # write from a thread: a blocking sendall here would wait for a reader
    # that only starts after it returns.
    def send():
        try:
            a.sendall(b"x" * (protocol.MAX_LINE + 10))
        except OSError:
            pass  # the reader closed its end once the line was too long

    writer = threading.Thread(target=send, daemon=True)
    writer.start()
    b.settimeout(10)
    with pytest.raises(protocol.ProtocolError, match="too long"):
        protocol.Reader(b).read()
    b.close()
    writer.join(timeout=10)
    a.close()
