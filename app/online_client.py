# -*- coding: utf-8 -*-
"""IF DAY 联机客户端：标准库 TCP/JSON-lines + 局域网 UDP 发现。

网络线程只负责 socket 读写；所有 UI 回调通过 Qt 信号回到主线程。
"""
from __future__ import annotations

import json
import pathlib
import queue
import socket
import threading
import time
from typing import Callable

from PySide6.QtCore import QObject, Signal

SERVICE_NAME = "ifday-multiplayer"
DEFAULT_PORT = 8765
DEFAULT_DISCOVERY_PORT = 8766


class OnlineClient(QObject):
    connected = Signal()
    disconnected = Signal(str)
    event_received = Signal(dict)
    _raw_message = Signal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._sock: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._writer: threading.Thread | None = None
        self._send_q: queue.Queue[bytes | None] = queue.Queue()
        self._stop = threading.Event()
        self._lock = threading.RLock()
        self._callbacks: dict[int, Callable[[dict], None]] = {}
        self._rid = 1
        self._connected = False
        self._raw_message.connect(self._dispatch)
        self._what: str = ""

    # ---------------- 连接 ----------------
    @property
    def is_connected(self) -> bool:
        with self._lock:
            return self._connected

    def connect_to(self, host: str, port: int = DEFAULT_PORT) -> None:
        self.disconnect()
        self._what = f"{host}:{port}"
        self._stop.clear()
        self._send_q = queue.Queue()
        self._thread = threading.Thread(target=self._run, args=(host, int(port)),
                                        daemon=True, name="ifday-online-reader")
        self._thread.start()

    def disconnect(self, reason: str = "") -> None:
        self._stop.set()
        sock = self._sock
        self._sock = None
        with self._lock:
            self._connected = False
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                sock.close()
            except OSError:
                pass
        try:
            self._send_q.put_nowait(None)
        except Exception:
            pass
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=0.6)
        writer = self._writer
        self._writer = None
        if writer is not None and writer.is_alive():
            writer.join(timeout=0.6)
        with self._lock:
            self._callbacks.clear()

    def _run(self, host: str, port: int) -> None:
        try:
            sock = socket.create_connection((host, port), timeout=6.0)
        except Exception as exc:
            self.disconnected.emit(f"连接失败：{exc}")
            return
        sock.settimeout(0.5)
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        except OSError:
            pass
        self._sock = sock
        with self._lock:
            self._connected = True
        self.connected.emit()
        self._writer = threading.Thread(target=self._write_loop, daemon=True,
                                        name="ifday-online-writer")
        self._writer.start()
        buf = b""
        reason = "连接已断开"
        try:
            while not self._stop.is_set():
                try:
                    chunk = sock.recv(65536)
                except socket.timeout:
                    continue
                except OSError:
                    break
                if not chunk:
                    break
                buf += chunk
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    if not line:
                        continue
                    try:
                        msg = json.loads(line.decode("utf-8"))
                    except Exception:
                        continue
                    if isinstance(msg, dict):
                        self._raw_message.emit(msg)
                if len(buf) > 8 * 1024 * 1024:
                    reason = "服务器消息过长"
                    break
        finally:
            with self._lock:
                self._connected = False
            self._stop.set()
            try:
                sock.close()
            except OSError:
                pass
            self.disconnected.emit(reason)

    def _write_loop(self) -> None:
        while not self._stop.is_set():
            try:
                payload = self._send_q.get(timeout=0.5)
            except queue.Empty:
                continue
            if payload is None:
                break
            sock = self._sock
            if sock is None:
                break
            try:
                sock.sendall(payload)
            except OSError:
                break

    # ---------------- 请求/响应 ----------------
    def request(self, kind: str, callback: Callable[[dict], None] | None = None,
                **payload) -> int | None:
        with self._lock:
            if not self._connected:
                return None
            rid = self._rid
            self._rid += 1
            if callback is not None:
                self._callbacks[rid] = callback
        msg = {"type": kind, "rid": rid}
        msg.update(payload)
        try:
            self._send_q.put_nowait(
                (json.dumps(msg, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8"))
        except Exception:
            with self._lock:
                self._callbacks.pop(rid, None)
            return None
        return rid

    def send_event(self, kind: str, **payload) -> bool:
        with self._lock:
            if not self._connected:
                return False
        msg = {"type": kind}
        msg.update(payload)
        try:
            self._send_q.put_nowait(
                (json.dumps(msg, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8"))
            return True
        except Exception:
            return False

    def _dispatch(self, msg: dict) -> None:
        rid = msg.get("rid")
        if rid is not None:
            with self._lock:
                callback = self._callbacks.pop(rid, None)
            if callback is not None:
                try:
                    callback(msg)
                except Exception:
                    pass
                return
        self.event_received.emit(msg)


def discover_lan_servers(timeout: float = 2.0,
                         discovery_port: int = DEFAULT_DISCOVERY_PORT) -> list[dict]:
    """广播 UDP 查询，返回发现的服务器；不能发现跨网/VPN 的主机。"""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    found: dict[str, dict] = {}
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.settimeout(0.25)
        query = json.dumps({"service": SERVICE_NAME, "query": True}).encode("utf-8")
        for target in ("255.255.255.255", "127.0.0.1"):
            try:
                sock.sendto(query, (target, discovery_port))
            except OSError:
                pass
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                data, addr = sock.recvfrom(4096)
            except socket.timeout:
                continue
            except OSError:
                break
            try:
                msg = json.loads(data.decode("utf-8"))
            except Exception:
                continue
            if msg.get("service") != SERVICE_NAME:
                continue
            host = addr[0]
            port = int(msg.get("tcp_port", DEFAULT_PORT))
            key = f"{host}:{port}"
            found[key] = {
                "host": host,
                "port": port,
                "name": msg.get("name", "IF DAY LAN"),
                "address": msg.get("address", ""),
            }
    finally:
        sock.close()
    return sorted(found.values(), key=lambda x: (x["host"], x["port"]))


def default_server_address() -> str:
    return "127.0.0.1"


def online_config_path(user_root: pathlib.Path) -> pathlib.Path:
    return pathlib.Path(user_root) / "online.json"
