"""Read the firmware's live log over WebSocket (/ws/logs).

Usage: python3 tools/wslog.py <board address> [seconds]
       python3 tools/wslog.py esp32-airplay.local 60

A minimal WebSocket client on a raw socket: the firmware splits text messages
every 1 KB without respecting UTF-8 boundaries, and the usual libraries close
the connection when they validate each frame.
"""
import base64
import os
import re
import socket
import struct
import sys
import time

ANSI = re.compile(rb"\x1b\[[0-9;]*m")


def recv_exact(sock, n):
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("connection closed")
        buf += chunk
    return buf


def main(ip, secs):
    sock = socket.create_connection((ip, 80), timeout=5)
    key = base64.b64encode(os.urandom(16)).decode()
    sock.sendall((
        f"GET /ws/logs HTTP/1.1\r\nHost: {ip}\r\nUpgrade: websocket\r\n"
        f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n"
        "Sec-WebSocket-Version: 13\r\n\r\n").encode())
    head = b""
    while b"\r\n\r\n" not in head:
        head += sock.recv(1)
    if b" 101 " not in head.split(b"\r\n", 1)[0]:
        sys.exit("The board did not accept the WebSocket: " + head.decode("latin1"))

    end = time.time() + secs
    out = sys.stdout.buffer
    while time.time() < end:
        sock.settimeout(max(0.1, end - time.time()))
        try:
            b0, b1 = recv_exact(sock, 2)
            n = b1 & 0x7F
            if n == 126:
                n = struct.unpack(">H", recv_exact(sock, 2))[0]
            elif n == 127:
                n = struct.unpack(">Q", recv_exact(sock, 8))[0]
            mask = recv_exact(sock, 4) if b1 & 0x80 else None
            payload = recv_exact(sock, n)
        except (socket.timeout, TimeoutError):
            break
        if mask:
            payload = bytes(c ^ mask[i % 4] for i, c in enumerate(payload))
        opcode = b0 & 0x0F
        if opcode == 8:  # close
            break
        if opcode == 9:  # ping -> pong (clients must mask)
            m = os.urandom(4)
            body = bytes(c ^ m[i % 4] for i, c in enumerate(payload))
            sock.sendall(bytes([0x8A, 0x80 | len(payload)]) + m + body)
            continue
        if opcode in (0, 1, 2):
            out.write(ANSI.sub(b"", payload))
            out.flush()
    sock.close()


if len(sys.argv) < 2:
    sys.exit(__doc__)
main(sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 5)
