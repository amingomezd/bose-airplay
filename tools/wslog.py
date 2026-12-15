"""Read the firmware's live log over WebSocket (/ws/logs).

Usage: python3 tools/wslog.py <board address> [seconds]
       python3 tools/wslog.py esp32-airplay.local 60

With HTTPS firmware it logs in first. The password comes from the
BOARD_PASSWORD environment variable, then from BOARD_PASSWORD in the repo's
.env (copy .env.example), or is asked for. The board's certificate
is self-signed, so its SHA-256 fingerprint is remembered the first time
(trust on first use, in ~/.config/bose-airplay/known_certs) and any later
change stops the script. Compare that first fingerprint with the one the
board prints in its log ("web_tls: Certificate for ...").
Firmware without HTTPS is read over plain ws:// on port 80.

A minimal WebSocket client on a raw socket: the firmware splits text messages
every 1 KB without respecting UTF-8 boundaries, and the usual libraries close
the connection when they validate each frame.
"""
import base64
import getpass
import hashlib
import http.client
import json
import os
import re
import socket
import ssl
import struct
import sys
import time
from pathlib import Path

ANSI = re.compile(rb"\x1b\[[0-9;]*m")
KNOWN = Path.home() / ".config" / "bose-airplay" / "known_certs"
DOTENV = Path(__file__).resolve().parent.parent / ".env"


def recv_exact(sock, n):
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("connection closed")
        buf += chunk
    return buf


def tls_context():
    # The certificate is checked by its pinned fingerprint, not by a CA.
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def check_pin(host, sock):
    fp = hashlib.sha256(sock.getpeercert(binary_form=True)).hexdigest().upper()
    known = {}
    if KNOWN.exists():
        for line in KNOWN.read_text().splitlines():
            parts = line.split()
            if len(parts) == 2:
                known[parts[0]] = parts[1]
    if host not in known:
        print(f"First connection to {host}. Certificate SHA-256:\n  {fp}\n"
              "Remembered; compare it with the one in the board's log.",
              file=sys.stderr)
        KNOWN.parent.mkdir(parents=True, exist_ok=True)
        with KNOWN.open("a") as f:
            f.write(f"{host} {fp}\n")
    elif known[host] != fp:
        sys.exit(f"The certificate of {host} has changed:\n  was {known[host]}\n"
                 f"  now {fp}\nIf the board was reset or renamed, remove its "
                 f"line from {KNOWN} and try again.")


def https_available(host):
    try:
        socket.create_connection((host, 443), timeout=3).close()
        return True
    except OSError:
        return False


def dotenv_password():
    if DOTENV.exists():
        for line in DOTENV.read_text().splitlines():
            key, sep, value = line.partition("=")
            if sep and key.strip() == "BOARD_PASSWORD":
                return value.strip().strip('"').strip("'") or None
    return None


def login(host):
    conn = http.client.HTTPSConnection(host, 443, timeout=20,
                                       context=tls_context())
    conn.connect()
    check_pin(host, conn.sock)
    password = (os.environ.get("BOARD_PASSWORD") or dotenv_password()
                or getpass.getpass(f"Password for {host}: "))
    conn.request("POST", "/api/auth/login",
                 body=json.dumps({"password": password}),
                 headers={"Content-Type": "application/json"})
    resp = conn.getresponse()
    body = resp.read().decode("utf-8", "replace")
    if resp.status != 200:
        try:
            body = json.loads(body).get("error", body)
        except ValueError:
            pass
        sys.exit(f"Login failed ({resp.status}): {body}")
    for name, value in resp.getheaders():
        if name.lower() == "set-cookie" and value.startswith("sid="):
            return value.split(";", 1)[0]
    sys.exit("Login answered without a session cookie.")


def logout(host, cookie):
    try:
        conn = http.client.HTTPSConnection(host, 443, timeout=5,
                                           context=tls_context())
        conn.request("POST", "/api/auth/logout", headers={"Cookie": cookie})
        conn.getresponse().read()
    except OSError:
        pass


def main(host, secs):
    cookie = None
    if https_available(host):
        cookie = login(host)
        raw = socket.create_connection((host, 443), timeout=5)
        sock = tls_context().wrap_socket(raw)
        check_pin(host, sock)
    else:
        sock = socket.create_connection((host, 80), timeout=5)
    key = base64.b64encode(os.urandom(16)).decode()
    extra = f"Cookie: {cookie}\r\n" if cookie else ""
    sock.sendall((
        f"GET /ws/logs HTTP/1.1\r\nHost: {host}\r\nUpgrade: websocket\r\n"
        f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n{extra}"
        "Sec-WebSocket-Version: 13\r\n\r\n").encode())
    head = b""
    while b"\r\n\r\n" not in head:
        b = sock.recv(1)
        if not b:
            break
        head += b
    if b" 101 " not in head.split(b"\r\n", 1)[0]:
        sys.exit("The board did not accept the WebSocket: " + head.decode("latin1"))

    end = time.time() + secs
    out = sys.stdout.buffer
    try:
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
    finally:
        sock.close()
        if cookie:
            logout(host, cookie)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 5)
