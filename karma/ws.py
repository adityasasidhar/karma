"""WebSockets, both ends, in as much of RFC 6455 as live mode needs. Standard library only."""

import base64
import hashlib
import os
import socket
import ssl
import struct
import threading
from urllib.parse import urlsplit

GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
TEXT, BINARY, CLOSE, PING, PONG = 1, 2, 8, 9, 10
MAX_MESSAGE = 4_000_000


class Closed(ConnectionError):
    """The other side is gone. The code and reason say why, when it told us."""

    def __init__(self, code=1006, reason=""):
        super().__init__(reason or f"closed ({code})")
        self.code, self.reason = code, reason


class Refused(ConnectionError):
    """The server answered the handshake with something other than a WebSocket."""

    def __init__(self, status):
        super().__init__(f"refused ({status})")
        self.status = status


def accept_key(key):
    return base64.b64encode(hashlib.sha1((key + GUID).encode()).digest()).decode()


def mask(data, key):
    """XOR with a repeating 4-byte key, done as one big number because a loop is far too slow for audio."""
    if not data:
        return b""
    long_key = (key * (len(data) // 4 + 1))[:len(data)]
    return (int.from_bytes(data, "big") ^ int.from_bytes(long_key, "big")).to_bytes(len(data), "big")


class Socket:
    """One open connection. One thread may read while any number send."""

    def __init__(self, sock, reader, client):
        self.sock, self.reader, self.client = sock, reader, client
        self.sending = threading.Lock()
        self.closed = False

    def _frame(self, kind, data):
        head, size, flag = bytes([0x80 | kind]), len(data), 0x80 if self.client else 0
        if size < 126:
            head += bytes([flag | size])
        elif size < 65536:
            head += bytes([flag | 126]) + struct.pack(">H", size)
        else:
            head += bytes([flag | 127]) + struct.pack(">Q", size)
        if self.client:
            key = os.urandom(4)
            return head + key + mask(data, key)
        return head + data

    def _send(self, kind, data):
        with self.sending:
            if self.closed:
                raise Closed()
            try:
                self.sock.sendall(self._frame(kind, data))
            except (OSError, ValueError) as error:
                self.closed = True
                raise Closed(reason=str(error)) from error

    def send(self, message):
        """Text for a str, binary for bytes."""
        if isinstance(message, str):
            self._send(TEXT, message.encode())
        else:
            self._send(BINARY, bytes(message))

    def _read(self, size):
        try:
            data = self.reader.read(size) if size else b""
        except (OSError, ValueError) as error:
            raise Closed(reason=str(error)) from error
        if len(data) < size:
            raise Closed()
        return data

    def receive(self):
        """The next message, as str or bytes. Raises Closed when there won't be another."""
        parts, kind, total = [], None, 0
        while True:
            first, second = self._read(2)
            op, size = first & 15, second & 127
            if size == 126:
                size = struct.unpack(">H", self._read(2))[0]
            elif size == 127:
                size = struct.unpack(">Q", self._read(8))[0]
            total += size
            if first & 0x70 or total > MAX_MESSAGE or bool(second & 0x80) == self.client:  # a client must mask, a server must not
                self.close(1002)
                raise Closed(1002, "That wasn't a valid message.")
            key = self._read(4) if second & 0x80 else b""
            data = self._read(size)
            if key:
                data = mask(data, key)
            if op == CLOSE:
                code = struct.unpack(">H", data[:2])[0] if len(data) >= 2 else 1005
                self.close(1000)
                raise Closed(code, data[2:].decode("utf-8", "replace"))
            if op == PING:
                self._send(PONG, data)
            if op in (PING, PONG):
                total -= size
                continue
            if op:
                parts, kind = [], op
            parts.append(data)
            if first & 0x80:
                whole = b"".join(parts)
                return whole.decode("utf-8", "replace") if kind == TEXT else whole

    def close(self, code=1000, reason=""):
        """Say goodbye and hang up. Safe to call twice, and from any thread: it also wakes a waiting receive."""
        try:
            self._send(CLOSE, struct.pack(">H", code) + reason.encode()[:120])
        except Closed:
            pass
        self.closed = True
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

    def abort(self):
        """Hang up without a word, for a connection that seems dead: saying goodbye could wait forever."""
        self.closed = True
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

    def drop(self):
        """Close, and let go of the socket too. Only for the thread that reads."""
        self.close()
        for thing in (self.reader, self.sock):
            try:
                thing.close()
            except OSError:
                pass


def connect(url, headers=None, timeout=8.0):
    """Open a ws:// or wss:// address."""
    parts = urlsplit(url)
    secure = parts.scheme == "wss"
    port = parts.port or (443 if secure else 80)
    sock = socket.create_connection((parts.hostname, port), timeout)
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        if secure:
            sock = ssl.create_default_context().wrap_socket(sock, server_hostname=parts.hostname)
        key = base64.b64encode(os.urandom(16)).decode()
        lines = [f"GET {parts.path or '/'}{'?' + parts.query if parts.query else ''} HTTP/1.1", f"Host: {parts.netloc}", "Upgrade: websocket",
                 "Connection: Upgrade", f"Sec-WebSocket-Key: {key}", "Sec-WebSocket-Version: 13", *(f"{k}: {v}" for k, v in (headers or {}).items())]
        sock.sendall(("\r\n".join(lines) + "\r\n\r\n").encode())
        reader = sock.makefile("rb")
        status = reader.readline(4096).split()
        found = {}
        while (line := reader.readline(8192)) not in (b"\r\n", b"\n", b""):
            name, _, value = line.decode("latin-1").partition(":")
            found[name.strip().lower()] = value.strip()
        if len(status) < 2 or status[1] != b"101" or found.get("sec-websocket-accept") != accept_key(key):
            raise Refused(int(status[1]) if len(status) > 1 and status[1].isdigit() else 0)
        sock.settimeout(None)
        return Socket(sock, reader, client=True)
    except BaseException:
        sock.close()
        raise


def accept(handler):
    """Turn a request that asked for a WebSocket into one. Returns None when it didn't ask properly."""
    key = handler.headers.get("Sec-WebSocket-Key", "")
    if handler.headers.get("Upgrade", "").lower() != "websocket" or handler.headers.get("Sec-WebSocket-Version") != "13" or not key:
        return None
    handler.close_connection = True
    handler.wfile.write((f"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: {accept_key(key)}\r\n\r\n").encode())
    handler.wfile.flush()
    handler.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    return Socket(handler.connection, handler.rfile, client=False)
