#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""IF DAY 局域网联机服务器。

只依赖 Python 标准库。功能：
- 账号注册/登录（SQLite，PBKDF2 密码哈希）
- 按账号名搜索、直接添加好友、好友在线状态
- 双人房间、邀请好友、房主红方/客机蓝方由客户端保证
- 房间内游戏消息中继（房主权威快照/客机操作补丁）
- 局域网 UDP 发现

启动：
    python server/ifday_server.py --host 0.0.0.0 --port 8765

注意：这是局域网服务端，明文 TCP 不加密；不要把密码复用到其他服务。
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import pathlib
import secrets
import socket
import socketserver
import sqlite3
import threading
import time
from datetime import datetime, timezone
from typing import Any

SERVICE_NAME = "ifday-multiplayer"
PROTOCOL_VERSION = 1
DEFAULT_TCP_PORT = 8765
DEFAULT_DISCOVERY_PORT = 8766
MAX_LINE = 4 * 1024 * 1024
MAX_GAME_LINE = 4 * 1024 * 1024


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120_000)
    return f"{salt.hex()}${digest.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        salt_hex, digest_hex = encoded.split("$", 1)
    except ValueError:
        return False
    salt = bytes.fromhex(salt_hex)
    expected = bytes.fromhex(digest_hex)
    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120_000)
    return hmac.compare_digest(actual, expected)


class Store:
    """SQLite 持久化：账号、会话令牌、好友关系。"""

    def __init__(self, path: pathlib.Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        with self.lock:
            self._db.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    password_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS sessions (
                    token TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(user_id) REFERENCES users(id)
                );
                CREATE TABLE IF NOT EXISTS friends (
                    user_id INTEGER NOT NULL,
                    friend_id INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY(user_id, friend_id)
                );
                """
            )
            self._db.commit()

    # ---------------- 账号 ----------------
    def register(self, username: str, password: str) -> dict:
        with self.lock:
            try:
                cur = self._db.execute(
                    "INSERT INTO users(username, password_hash, created_at) VALUES (?,?,?)",
                    (username, hash_password(password), utc_now()),
                )
                self._db.commit()
            except sqlite3.IntegrityError:
                raise ValueError("账号已存在")
            uid = int(cur.lastrowid)
            return {"id": uid, "username": username}

    def login(self, username: str, password: str) -> dict | None:
        with self.lock:
            row = self._db.execute(
                "SELECT id, username, password_hash FROM users WHERE username = ? COLLATE NOCASE",
                (username,),
            ).fetchone()
        if row is None or not verify_password(password, row["password_hash"]):
            return None
        return {"id": int(row["id"]), "username": row["username"]}

    def create_token(self, user_id: int) -> str:
        token = secrets.token_urlsafe(32)
        with self.lock:
            self._db.execute(
                "INSERT INTO sessions(token, user_id, created_at) VALUES (?,?,?)",
                (token, user_id, utc_now()),
            )
            self._db.commit()
        return token

    def user_by_token(self, token: str) -> dict | None:
        if not token:
            return None
        with self.lock:
            row = self._db.execute(
                "SELECT u.id, u.username FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token=?",
                (token,),
            ).fetchone()
        if row is None:
            return None
        return {"id": int(row["id"]), "username": row["username"]}

    def delete_token(self, token: str) -> None:
        with self.lock:
            self._db.execute("DELETE FROM sessions WHERE token=?", (token,))
            self._db.commit()

    def user_id(self, username: str) -> int | None:
        with self.lock:
            row = self._db.execute(
                "SELECT id FROM users WHERE username = ? COLLATE NOCASE", (username,)
            ).fetchone()
        return int(row["id"]) if row else None

    def search(self, query: str, limit: int = 20) -> list[dict]:
        q = f"%{query}%"
        with self.lock:
            rows = self._db.execute(
                "SELECT id, username FROM users WHERE username LIKE ? COLLATE NOCASE "
                "ORDER BY username COLLATE NOCASE LIMIT ?",
                (q, limit),
            ).fetchall()
        return [{"id": int(r["id"]), "username": r["username"]} for r in rows]

    # ---------------- 好友 ----------------
    def add_friend(self, user_id: int, friend_id: int) -> None:
        if user_id == friend_id:
            raise ValueError("不能添加自己")
        with self.lock:
            now = utc_now()
            self._db.execute(
                "INSERT OR IGNORE INTO friends(user_id, friend_id, created_at) VALUES (?,?,?)",
                (user_id, friend_id, now),
            )
            self._db.execute(
                "INSERT OR IGNORE INTO friends(user_id, friend_id, created_at) VALUES (?,?,?)",
                (friend_id, user_id, now),
            )
            self._db.commit()

    def are_friends(self, user_id: int, friend_id: int) -> bool:
        with self.lock:
            row = self._db.execute(
                "SELECT 1 FROM friends WHERE user_id=? AND friend_id=?",
                (user_id, friend_id),
            ).fetchone()
        return row is not None

    def friend_ids(self, user_id: int) -> list[int]:
        with self.lock:
            rows = self._db.execute(
                "SELECT friend_id FROM friends WHERE user_id=?", (user_id,)
            ).fetchall()
        return [int(r["friend_id"]) for r in rows]

    def user_info(self, user_id: int) -> dict | None:
        with self.lock:
            row = self._db.execute(
                "SELECT id, username FROM users WHERE id=?", (user_id,)
            ).fetchone()
        return {"id": int(row["id"]), "username": row["username"]} if row else None


class Room:
    def __init__(self, room_id: str, host: str):
        self.id = room_id
        self.host = host
        self.guest: str | None = None
        self.status = "waiting"
        self.created_at = utc_now()

    def info(self) -> dict:
        return {
            "id": self.id,
            "host": self.host,
            "guest": self.guest,
            "status": self.status,
            "max_players": 2,
            "host_side": "CN",
            "guest_side": "US",
        }


class ServerState:
    def __init__(self, db_path: pathlib.Path, host: str = "0.0.0.0",
                 tcp_port: int = DEFAULT_TCP_PORT,
                 discovery_port: int = DEFAULT_DISCOVERY_PORT,
                 server_name: str = "IF DAY LAN"):
        self.store = Store(db_path)
        self.host = host
        self.tcp_port = tcp_port
        self.discovery_port = discovery_port
        self.server_name = server_name
        self.lock = threading.RLock()
        self.conns: dict[int, set[ClientSession]] = {}
        self.rooms: dict[str, Room] = {}
        self.user_rooms: dict[str, str] = {}
        self.invites: dict[str, dict] = {}

    # ---------------- 连接/在线状态 ----------------
    def attach(self, session: "ClientSession", user: dict) -> None:
        with self.lock:
            self.conns.setdefault(user["id"], set()).add(session)
        self.notify_friends_presence(user["id"], True)

    def detach(self, session: "ClientSession") -> None:
        user = session.user
        if not user:
            return
        became_offline = False
        with self.lock:
            conns = self.conns.get(user["id"])
            if conns:
                conns.discard(session)
                if not conns:
                    self.conns.pop(user["id"], None)
                    became_offline = True
        if became_offline:
            # 最后一个连接断开时才视为离线并离开房间。
            self.leave_room_for_user(user["username"], notify=True)
            self.notify_friends_presence(user["id"], False)

    def is_online(self, username: str) -> bool:
        uid = self.store.user_id(username)
        if uid is None:
            return False
        with self.lock:
            return bool(self.conns.get(uid))

    def send_to_user(self, username: str, message: dict) -> int:
        uid = self.store.user_id(username)
        if uid is None:
            return 0
        with self.lock:
            sessions = list(self.conns.get(uid, set()))
        sent = 0
        for s in sessions:
            if s.send(message):
                sent += 1
        return sent

    def send_to_user_id(self, user_id: int, message: dict) -> int:
        with self.lock:
            sessions = list(self.conns.get(user_id, set()))
        sent = 0
        for s in sessions:
            if s.send(message):
                sent += 1
        return sent

    def notify_friends_presence(self, user_id: int, online: bool) -> None:
        user = self.store.user_info(user_id)
        if not user:
            return
        for fid in self.store.friend_ids(user_id):
            self.send_to_user_id(fid, {
                "type": "friend_presence",
                "username": user["username"],
                "online": online,
            })

    # ---------------- 邀请/房间 ----------------
    def room_for_user(self, username: str) -> Room | None:
        rid = self.user_rooms.get(username)
        return self.rooms.get(rid) if rid else None

    def create_room(self, username: str) -> Room:
        with self.lock:
            old = self.room_for_user(username)
            if old is not None:
                raise ValueError("已经在房间中")
            rid = secrets.token_hex(3).upper()
            while rid in self.rooms:
                rid = secrets.token_hex(3).upper()
            room = Room(rid, username)
            self.rooms[rid] = room
            self.user_rooms[username] = rid
            return room

    def add_invite(self, room: Room, from_username: str, target_username: str) -> dict:
        if room.guest:
            raise ValueError("房间已满")
        if target_username == room.host:
            raise ValueError("不能邀请自己")
        if not self.store.are_friends(self.store.user_id(from_username),
                                      self.store.user_id(target_username)):
            raise ValueError("只能邀请好友")
        if self.store.user_id(target_username) is None:
            raise ValueError("账号不存在")
        with self.lock:
            # 同一房间对同一人只保留一个待处理邀请
            for inv in self.invites.values():
                if inv["room_id"] == room.id and inv["to"] == target_username and inv["status"] == "pending":
                    raise ValueError("已经邀请过该好友")
            invite = {
                "id": secrets.token_hex(4),
                "room_id": room.id,
                "from": from_username,
                "to": target_username,
                "status": "pending",
                "created_at": utc_now(),
            }
            self.invites[invite["id"]] = invite
        self.send_to_user(target_username, {
            "type": "invite",
            "invite_id": invite["id"],
            "room_id": room.id,
            "room": room.info(),
            "from": from_username,
        })
        return invite

    def _pending_invites_for(self, username: str) -> list[dict]:
        with self.lock:
            out = []
            for inv in self.invites.values():
                if inv["to"] == username and inv["status"] == "pending":
                    room = self.rooms.get(inv["room_id"])
                    if room is not None and room.guest is None:
                        out.append(inv)
            return out

    def deliver_pending_invites(self, username: str) -> None:
        for inv in self._pending_invites_for(username):
            room = self.rooms.get(inv["room_id"])
            if room is None:
                continue
            self.send_to_user(username, {
                "type": "invite",
                "invite_id": inv["id"],
                "room_id": inv["room_id"],
                "room": room.info(),
                "from": inv["from"],
            })

    def accept_invite(self, username: str, invite_id: str) -> Room:
        with self.lock:
            inv = self.invites.get(invite_id)
            if inv is None or inv["status"] != "pending":
                raise ValueError("邀请已失效")
            if inv["to"] != username:
                raise ValueError("邀请不是发给你的")
            room = self.rooms.get(inv["room_id"])
            if room is None:
                raise ValueError("房间已关闭")
            if room.guest:
                raise ValueError("房间已满")
            if username == room.host:
                raise ValueError("不能接受自己的邀请")
            if self.room_for_user(username) is not None:
                raise ValueError("你已经在其他房间中")
            room.guest = username
            room.status = "playing"
            self.user_rooms[username] = room.id
            inv["status"] = "accepted"
            for other in self.invites.values():
                if other["room_id"] == room.id and other["status"] == "pending":
                    other["status"] = "canceled"
            info = room.info()
        # 通知双方
        for name in (room.host, username):
            self.send_to_user(name, {
                "type": "room_started",
                "room": info,
                "you_are_host": name == room.host,
            })
        return room

    def decline_invite(self, username: str, invite_id: str) -> None:
        with self.lock:
            inv = self.invites.get(invite_id)
            if inv is None or inv["to"] != username or inv["status"] != "pending":
                return
            inv["status"] = "declined"
        self.send_to_user(inv["from"], {
            "type": "invite_declined",
            "invite_id": invite_id,
            "room_id": inv["room_id"],
            "username": username,
        })

    def leave_room(self, username: str) -> None:
        self.leave_room_for_user(username, notify=True)

    def leave_room_for_user(self, username: str, notify: bool) -> None:
        with self.lock:
            rid = self.user_rooms.pop(username, None)
            room = self.rooms.get(rid) if rid else None
            if room is None:
                return
            if room.host == username:
                # 房主离开：房间关闭
                self.rooms.pop(room.id, None)
                if room.guest:
                    self.user_rooms.pop(room.guest, None)
                for inv in self.invites.values():
                    if inv["room_id"] == room.id and inv["status"] == "pending":
                        inv["status"] = "canceled"
                others = [room.guest] if room.guest else []
            else:
                room.guest = None
                room.status = "waiting"
                others = [room.host]
            room_info = room.info()
        if notify:
            for name in others:
                self.send_to_user(name, {
                    "type": "room_update",
                    "room": room_info,
                    "reason": "host_left" if room.host == username else "guest_left",
                })

    def relay(self, username: str, data: Any) -> bool:
        with self.lock:
            room = self.room_for_user(username)
            if room is None:
                return False
            if username == room.host:
                target = room.guest
            elif username == room.guest:
                target = room.host
            else:
                return False
        if not target:
            return False
        self.send_to_user(target, {
            "type": "room_relay",
            "from": username,
            "data": data,
        })
        return True


class ClientSession:
    def __init__(self, handler: "Handler", state: ServerState):
        self.handler = handler
        self.state = state
        self.user: dict | None = None
        self.token: str | None = None
        self.send_lock = threading.Lock()
        self.closed = False

    def send(self, message: dict) -> bool:
        if self.closed:
            return False
        try:
            payload = (json.dumps(message, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
        except Exception:
            return False
        with self.send_lock:
            try:
                self.handler.request.sendall(payload)
                return True
            except OSError:
                self.closed = True
                return False

    def reply(self, rid: Any, ok: bool = True, **payload) -> None:
        msg = {"type": "response", "rid": rid, "ok": ok}
        msg.update(payload)
        self.send(msg)

    def error(self, rid: Any, text: str) -> None:
        self.reply(rid, False, error=text)


class Handler(socketserver.StreamRequestHandler):
    def handle(self) -> None:
        state: ServerState = self.server.state  # type: ignore[attr-defined]
        session = ClientSession(self, state)
        try:
            while True:
                raw = self.rfile.readline(MAX_GAME_LINE + 1)
                if not raw:
                    break
                if len(raw) > MAX_GAME_LINE or not raw.endswith(b"\n"):
                    session.error(None, "消息过长")
                    break
                try:
                    msg = json.loads(raw.decode("utf-8"))
                except Exception:
                    session.error(None, "消息格式错误")
                    continue
                if not isinstance(msg, dict):
                    session.error(None, "消息格式错误")
                    continue
                self.dispatch(session, msg)
        except (ConnectionResetError, BrokenPipeError, OSError):
            pass
        finally:
            session.closed = True
            state.detach(session)

    def dispatch(self, session: ClientSession, msg: dict) -> None:
        state: ServerState = self.server.state  # type: ignore[attr-defined]
        kind = str(msg.get("type") or "")
        rid = msg.get("rid")
        try:
            if kind == "ping":
                session.send({"type": "pong", "rid": rid, "time": time.time()})
                return

            if kind == "register":
                username = str(msg.get("username") or "").strip()
                password = str(msg.get("password") or "")
                if not (2 <= len(username) <= 16):
                    raise ValueError("账号名需要 2-16 个字符")
                if not all(ch.isalnum() or ch in "_-" or "\u4e00" <= ch <= "\u9fff" for ch in username):
                    raise ValueError("账号名只能包含中文、字母、数字、下划线或短横线")
                if len(password) < 4:
                    raise ValueError("密码至少 4 位")
                user = state.store.register(username, password)
                token = state.store.create_token(user["id"])
                self._login_session(session, user, token)
                session.reply(rid, user=user, token=token)
                state.deliver_pending_invites(user["username"])
                return

            if kind == "login":
                username = str(msg.get("username") or "").strip()
                password = str(msg.get("password") or "")
                user = state.store.login(username, password)
                if user is None:
                    raise ValueError("账号或密码错误")
                token = state.store.create_token(user["id"])
                self._login_session(session, user, token)
                session.reply(rid, user=user, token=token)
                state.deliver_pending_invites(user["username"])
                return

            if kind == "auth":
                token = str(msg.get("token") or "")
                user = state.store.user_by_token(token)
                if user is None:
                    raise ValueError("登录已失效")
                self._login_session(session, user, token)
                session.reply(rid, user=user, token=token)
                state.deliver_pending_invites(user["username"])
                return

            if kind == "logout":
                token = session.token
                if token:
                    state.store.delete_token(token)
                if session.user:
                    state.detach(session)
                session.user = None
                session.token = None
                session.reply(rid, ok=True)
                return

            if session.user is None:
                raise ValueError("请先登录")

            if kind == "search_users":
                query = str(msg.get("query") or "").strip()
                if not query:
                    session.reply(rid, users=[])
                    return
                users = state.store.search(query)
                me = session.user["id"]
                friends = set(state.store.friend_ids(me))
                rows = []
                for u in users:
                    if u["id"] == me:
                        continue
                    rows.append({
                        "username": u["username"],
                        "friend": u["id"] in friends,
                        "online": state.is_online(u["username"]),
                    })
                session.reply(rid, users=rows)
                return

            if kind == "add_friend":
                username = str(msg.get("username") or "").strip()
                target_id = state.store.user_id(username)
                if target_id is None:
                    raise ValueError("账号不存在")
                state.store.add_friend(session.user["id"], target_id)
                me = session.user["username"]
                state.send_to_user(username, {
                    "type": "friend_added",
                    "username": me,
                    "online": True,
                })
                target_info = state.store.user_info(target_id)
                session.reply(rid, friend={
                    "username": target_info["username"],
                    "online": state.is_online(target_info["username"]),
                })
                return

            if kind == "list_friends":
                rows = []
                for fid in state.store.friend_ids(session.user["id"]):
                    info = state.store.user_info(fid)
                    if info:
                        rows.append({
                            "username": info["username"],
                            "online": state.is_online(info["username"]),
                        })
                rows.sort(key=lambda r: r["username"].lower())
                session.reply(rid, friends=rows)
                return

            if kind == "create_room":
                room = state.create_room(session.user["username"])
                session.reply(rid, room=room.info())
                return

            if kind == "invite_friend":
                room_id = str(msg.get("room_id") or "")
                username = str(msg.get("username") or "").strip()
                with state.lock:
                    room = state.rooms.get(room_id)
                if room is None:
                    raise ValueError("房间不存在")
                if room.host != session.user["username"]:
                    raise ValueError("只有房主可以邀请")
                invite = state.add_invite(room, room.host, username)
                session.reply(rid, invite_id=invite["id"], username=username)
                return

            if kind == "accept_invite":
                room = state.accept_invite(session.user["username"], str(msg.get("invite_id") or ""))
                session.reply(rid, room=room.info())
                return

            if kind == "decline_invite":
                state.decline_invite(session.user["username"], str(msg.get("invite_id") or ""))
                session.reply(rid, ok=True)
                return

            if kind == "leave_room":
                state.leave_room(session.user["username"])
                session.reply(rid, ok=True)
                return

            if kind == "room_relay":
                ok = state.relay(session.user["username"], msg.get("data"))
                session.reply(rid, ok=ok)
                return

            if kind == "room_info":
                room = state.room_for_user(session.user["username"])
                session.reply(rid, room=room.info() if room else None)
                return

            raise ValueError("未知请求")

        except ValueError as exc:
            session.error(rid, str(exc))
        except Exception as exc:
            session.error(rid, f"服务器错误：{exc}")

    def _login_session(self, session: ClientSession, user: dict, token: str) -> None:
        if session.user and session.user["id"] != user["id"]:
            self.server.state.detach(session)  # type: ignore[attr-defined]
        session.user = user
        session.token = token
        self.server.state.attach(session, user)  # type: ignore[attr-defined]


class ThreadingTCPServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, server_address, handler_class, state: ServerState):
        self.state = state
        super().__init__(server_address, handler_class)


class DiscoveryThread(threading.Thread):
    def __init__(self, state: ServerState):
        super().__init__(daemon=True, name="ifday-discovery")
        self.state = state
        self.stop_event = threading.Event()

    def run(self) -> None:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(("", self.state.discovery_port))
            sock.settimeout(1.0)
        except OSError:
            sock.close()
            return
        info = {
            "service": SERVICE_NAME,
            "protocol": PROTOCOL_VERSION,
            "name": self.state.server_name,
            "tcp_port": self.state.tcp_port,
            "discovery_port": self.state.discovery_port,
            "address": getattr(self.state, "advertised_host", ""),
        }
        last_announce = 0.0
        while not self.stop_event.is_set():
            now = time.time()
            if now - last_announce >= 2.0:
                last_announce = now
                self._announce(sock, info)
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
            if msg.get("service") == SERVICE_NAME and msg.get("query"):
                try:
                    sock.sendto(json.dumps(info, separators=(",", ":")).encode("utf-8"), addr)
                except OSError:
                    pass
        sock.close()

    @staticmethod
    def _announce(sock: socket.socket, info: dict) -> None:
        payload = json.dumps(info, separators=(",", ":")).encode("utf-8")
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        except OSError:
            pass
        port = int(info.get("discovery_port", 8766))
        for target in ("255.255.255.255", "127.0.0.1"):
            try:
                sock.sendto(payload, (target, port))
            except OSError:
                pass

    def stop(self) -> None:
        self.stop_event.set()


def main() -> None:
    parser = argparse.ArgumentParser(description="IF DAY LAN multiplayer server")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=DEFAULT_TCP_PORT)
    parser.add_argument("--discovery-port", type=int, default=DEFAULT_DISCOVERY_PORT)
    parser.add_argument("--db", default=str(pathlib.Path(__file__).with_name("ifday_server.db")))
    parser.add_argument("--name", default="IF DAY LAN")
    parser.add_argument("--advertised-host", default="")
    args = parser.parse_args()
    state = ServerState(pathlib.Path(args.db), args.host, args.port,
                        args.discovery_port, args.name)
    state.advertised_host = args.advertised_host
    server = ThreadingTCPServer((args.host, args.port), Handler, state)
    discovery = DiscoveryThread(state)
    discovery.start()
    print(f"[IFDAY] server listening on {args.host}:{args.port}, UDP discovery {args.discovery_port}")
    print(f"[IFDAY] database: {pathlib.Path(args.db).resolve()}")
    print("[IFDAY] Ctrl+C to stop")
    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        print("\n[IFDAY] stopping")
    finally:
        discovery.stop()
        server.server_close()


if __name__ == "__main__":
    main()
