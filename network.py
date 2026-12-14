"""LAN discovery, authoritative TCP host server, non-blocking client, and host migration."""

from __future__ import annotations

import json
import queue
import random
import socket
import string
import threading
import time
import uuid

from game_core import PlayerState
from settings import (
    HOST_COLOR_NAME,
    JOIN_COLOR_NAMES,
    LobbySettings,
    validate_player_name,
)

DISCOVERY_PORT = 50505
DEFAULT_TCP_PORT = 50506


def generate_lobby_code() -> str:
    """Generate a 6-character uppercase alphanumeric lobby code."""
    chars = string.ascii_uppercase + string.digits
    return "".join(random.choice(chars) for _ in range(6))


def get_lan_ip() -> str:
    """Return this machine's LAN IPv4 address."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("8.8.8.8", 80))
            return sock.getsockname()[0]
    except OSError:
        try:
            return socket.gethostbyname(socket.gethostname())
        except OSError:
            return "127.0.0.1"


def discover_lobby(lobby_code: str, timeout: float = 1.5) -> tuple[str, int] | None:
    """Broadcast UDP discovery for a 6-char lobby code, or parse IP:CODE."""
    code = lobby_code.strip().upper()
    if "@" in code:
        # Optional direct format: CODE@IP
        parts = code.split("@", 1)
        code, direct_ip = parts[0].strip(), parts[1].strip()
        return (direct_ip, DEFAULT_TCP_PORT)

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    sock.settimeout(0.25)
    msg = f"FLAPPY_DISCOVER:{code}".encode("utf-8")
    deadline = time.perf_counter() + timeout

    try:
        while time.perf_counter() < deadline:
            for target in ("255.255.255.255", "127.0.0.1"):
                try:
                    sock.sendto(msg, (target, DISCOVERY_PORT))
                except OSError:
                    pass
            try:
                data, addr = sock.recvfrom(1024)
                text = data.decode("utf-8", errors="ignore")
                if text.startswith(f"FLAPPY_FOUND:{code}:"):
                    parts = text.split(":")
                    port = int(parts[3]) if len(parts) >= 4 else DEFAULT_TCP_PORT
                    ip = parts[2] if len(parts) >= 3 and parts[2] else addr[0]
                    return (ip, port)
            except socket.timeout:
                continue
            except OSError:
                break
    finally:
        sock.close()
    return None


class LanHostServer:
    """Authoritative LAN host server (TCP + UDP discovery)."""

    def __init__(self, lobby_code: str, settings: LobbySettings) -> None:
        self.lobby_code = lobby_code
        self.settings = settings
        self.host_ip = get_lan_ip()
        self.tcp_port = DEFAULT_TCP_PORT

        self._tcp_sock: socket.socket | None = None
        self._udp_sock: socket.socket | None = None
        self._running = False
        self._lock = threading.Lock()

        # Connected client sockets: player_id -> socket
        self._clients: dict[str, socket.socket] = {}
        # Pending connections awaiting color choice or private approval: conn_id -> dict
        self._pending_conns: dict[str, dict] = {}
        self.incoming_events: queue.Queue[dict] = queue.Queue()

    def start(self) -> None:
        self._running = True
        self._tcp_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._tcp_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        for port_try in range(DEFAULT_TCP_PORT, DEFAULT_TCP_PORT + 20):
            try:
                self._tcp_sock.bind(("0.0.0.0", port_try))
                self.tcp_port = port_try
                break
            except OSError:
                continue
        self._tcp_sock.listen(16)
        self._tcp_sock.settimeout(0.5)

        self._udp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._udp_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            self._udp_sock.bind(("0.0.0.0", DISCOVERY_PORT))
        except OSError:
            pass
        self._udp_sock.settimeout(0.5)

        threading.Thread(target=self._accept_loop, daemon=True).start()
        threading.Thread(target=self._discovery_loop, daemon=True).start()

    def stop(self) -> None:
        self._running = False
        with self._lock:
            for sock in list(self._clients.values()):
                try:
                    sock.close()
                except OSError:
                    pass
            self._clients.clear()
            for info in list(self._pending_conns.values()):
                try:
                    info["sock"].close()
                except OSError:
                    pass
            self._pending_conns.clear()
        for s in (self._tcp_sock, self._udp_sock):
            if s is not None:
                try:
                    s.close()
                except OSError:
                    pass

    def _discovery_loop(self) -> None:
        while self._running and self._udp_sock is not None:
            try:
                data, addr = self._udp_sock.recvfrom(1024)
                text = data.decode("utf-8", errors="ignore")
                if text == f"FLAPPY_DISCOVER:{self.lobby_code}":
                    reply = f"FLAPPY_FOUND:{self.lobby_code}:{self.host_ip}:{self.tcp_port}"
                    self._udp_sock.sendto(reply.encode("utf-8"), addr)
            except socket.timeout:
                continue
            except OSError:
                break

    def _accept_loop(self) -> None:
        while self._running and self._tcp_sock is not None:
            try:
                conn, addr = self._tcp_sock.accept()
                conn.settimeout(0.5)
                conn_id = str(uuid.uuid4())[:8]
                with self._lock:
                    self._pending_conns[conn_id] = {"sock": conn, "addr": addr, "player_id": None}
                threading.Thread(
                    target=self._client_reader, args=(conn_id, conn, addr), daemon=True
                ).start()
            except socket.timeout:
                continue
            except OSError:
                break

    def _client_reader(self, conn_id: str, conn: socket.socket, addr: tuple) -> None:
        buffer = ""
        try:
            while self._running:
                try:
                    chunk = conn.recv(4096)
                except socket.timeout:
                    continue
                if not chunk:
                    break
                buffer += chunk.decode("utf-8", errors="ignore")
                while "\n" in buffer:
                    line, buffer = buffer.split("\n", 1)
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        msg = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    msg["_conn_id"] = conn_id
                    msg["_addr"] = addr[0]
                    if msg.get("type") == "PING":
                        self._send_raw(conn, {"type": "PONG", "ts": msg.get("ts", 0)})
                    else:
                        self.incoming_events.put(msg)
        except OSError:
            pass
        finally:
            player_id = None
            with self._lock:
                info = self._pending_conns.pop(conn_id, None)
                if info:
                    player_id = info.get("player_id")
                if player_id and player_id in self._clients:
                    self._clients.pop(player_id, None)
            if player_id:
                self.incoming_events.put({"type": "DISCONNECTED", "player_id": player_id})
            try:
                conn.close()
            except OSError:
                pass

    def bind_player_to_conn(self, conn_id: str, player_id: str) -> None:
        with self._lock:
            info = self._pending_conns.get(conn_id)
            if info:
                info["player_id"] = player_id
                self._clients[player_id] = info["sock"]

    def send_to_conn(self, conn_id: str, payload: dict) -> None:
        with self._lock:
            info = self._pending_conns.get(conn_id)
            sock = info["sock"] if info else None
        if sock is not None:
            self._send_raw(sock, payload)

    def send_to_player(self, player_id: str, payload: dict) -> None:
        with self._lock:
            sock = self._clients.get(player_id)
        if sock is not None:
            self._send_raw(sock, payload)

    def broadcast(self, payload: dict) -> None:
        data = (json.dumps(payload) + "\n").encode("utf-8")
        with self._lock:
            socks = list(self._clients.values())
        for sock in socks:
            try:
                sock.sendall(data)
            except OSError:
                pass

    def kick_player(self, player_id: str, reason: str = "Kicked by host.") -> None:
        self.send_to_player(player_id, {"type": "KICKED", "reason": reason})
        with self._lock:
            sock = self._clients.pop(player_id, None)
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass

    @staticmethod
    def _send_raw(sock: socket.socket, payload: dict) -> None:
        try:
            sock.sendall((json.dumps(payload) + "\n").encode("utf-8"))
        except OSError:
            pass


class LanClient:
    """Non-blocking LAN TCP client with auto-reconnect support."""

    def __init__(self) -> None:
        self._sock: socket.socket | None = None
        self._running = False
        self.connected = False
        self.host_ip = ""
        self.tcp_port = DEFAULT_TCP_PORT
        self.lobby_code = ""
        self.player_name = ""
        self.player_id: str | None = None
        self.reconnect_token: str = str(uuid.uuid4())
        self.ping_ms: int = 0
        self.incoming_events: queue.Queue[dict] = queue.Queue()
        self._last_ping_sent = 0.0

    def connect(self, host_ip: str, tcp_port: int, lobby_code: str, player_name: str) -> tuple[bool, str]:
        self.host_ip = host_ip
        self.tcp_port = tcp_port
        self.lobby_code = lobby_code
        self.player_name = player_name
        return self._open_socket(is_reconnect=False)

    def attempt_reconnect(self) -> bool:
        if not self.host_ip or not self.lobby_code:
            return False
        ok, _ = self._open_socket(is_reconnect=True)
        return ok

    def _open_socket(self, is_reconnect: bool) -> tuple[bool, str]:
        self.close_socket_only()
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(3.0)
            sock.connect((self.host_ip, self.tcp_port))
            sock.settimeout(0.5)
            self._sock = sock
            self._running = True
            self.connected = True
            threading.Thread(target=self._reader_loop, args=(sock,), daemon=True).start()
            self.send(
                {
                    "type": "JOIN_REQUEST",
                    "code": self.lobby_code,
                    "name": self.player_name,
                    "reconnect_token": self.reconnect_token,
                    "is_reconnect": is_reconnect,
                }
            )
            return True, ""
        except OSError as exc:
            self.connected = False
            return False, f"Connection failed: {exc}"

    def _reader_loop(self, sock: socket.socket) -> None:
        buffer = ""
        try:
            while self._running:
                try:
                    chunk = sock.recv(4096)
                except socket.timeout:
                    continue
                if not chunk:
                    break
                buffer += chunk.decode("utf-8", errors="ignore")
                while "\n" in buffer:
                    line, buffer = buffer.split("\n", 1)
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        msg = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if msg.get("type") == "PONG":
                        ts = float(msg.get("ts", 0.0))
                        self.ping_ms = max(1, int((time.perf_counter() - ts) * 1000))
                    else:
                        self.incoming_events.put(msg)
        except OSError:
            pass
        finally:
            self.connected = False
            if self._running:
                self.incoming_events.put({"type": "CONNECTION_LOST"})

    def tick_ping(self) -> None:
        now = time.perf_counter()
        if self.connected and now - self._last_ping_sent >= 1.5:
            self._last_ping_sent = now
            self.send({"type": "PING", "ts": now})

    def send(self, payload: dict) -> None:
        if self._sock is None or not self.connected:
            return
        try:
            self._sock.sendall((json.dumps(payload) + "\n").encode("utf-8"))
        except OSError:
            self.connected = False

    def close_socket_only(self) -> None:
        self._running = False
        self.connected = False
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None

    def disconnect(self) -> None:
        if self.connected:
            self.send({"type": "LEAVE"})
        self.close_socket_only()


def pick_three_available_colors(used_colors: set[str]) -> list[str]:
    """Return up to 3 randomly selected colors, preferring unused ones."""
    available = [c for c in JOIN_COLOR_NAMES if c not in used_colors]
    if len(available) >= 3:
        return random.sample(available, 3)
    pool = list(available)
    fallback = [c for c in JOIN_COLOR_NAMES if c not in pool]
    random.shuffle(fallback)
    pool.extend(fallback[: max(0, 3 - len(pool))])
    return pool


def validate_join_request(
    msg: dict,
    expected_code: str,
    players: list[PlayerState],
    settings: LobbySettings,
    round_active: bool,
) -> tuple[bool, str, str]:
    """Validate incoming join request. Returns (ok, cleaned_name, error_msg)."""
    code = str(msg.get("code", "")).strip().upper()
    if code != expected_code:
        return False, "", "Invalid lobby code."

    ok, cleaned_name, err = validate_player_name(str(msg.get("name", "")))
    if not ok:
        return False, "", err

    for p in players:
        if p.name.lower() == cleaned_name.lower() and p.connected:
            return False, "", "A player with that name is already in the lobby."

    if len(players) >= settings.max_players:
        return False, "", "Lobby is full."

    if round_active and not settings.allow_joining_mid_game:
        return False, "", "Joining mid-game is disabled for this lobby."

    return True, cleaned_name, ""


def pick_new_host(players: list[PlayerState], trusted_id: str | None) -> PlayerState | None:
    """Select the next host: Trusted Player first, otherwise random connected human."""
    humans = [p for p in players if not p.is_bot and p.connected and not p.is_host]
    if not humans:
        return None
    if trusted_id:
        for h in humans:
            if h.player_id == trusted_id:
                return h
    return random.choice(humans)
