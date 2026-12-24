#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""IF DAY 联机服务器协议烟雾测试。

运行：python tools/test_multiplayer_server.py
测试会启动临时服务器（端口 18765），不会访问外网。
"""
from __future__ import annotations

import json
import pathlib
import socket
import subprocess
import sys
import tempfile
import time


class Client:
    def __init__(self, host: str, port: int):
        self.sock = socket.create_connection((host, port), timeout=5)
        self.sock.settimeout(5)
        self.file = self.sock.makefile("rwb", buffering=0)
        self.next_rid = 1
        self.queue = []

    def send(self, kind: str, **payload):
        rid = self.next_rid
        self.next_rid += 1
        msg = {"type": kind, "rid": rid}
        msg.update(payload)
        self.file.write((json.dumps(msg, ensure_ascii=False) + "\n").encode("utf-8"))
        return rid

    def read(self):
        line = self.file.readline()
        if not line:
            raise EOFError
        return json.loads(line.decode("utf-8"))

    def request(self, kind: str, **payload):
        rid = self.send(kind, **payload)
        while True:
            msg = self.read()
            if msg.get("rid") == rid:
                if not msg.get("ok"):
                    raise RuntimeError(msg.get("error", "request failed"))
                return msg
            self.queue.append(msg)

    def wait_for(self, kind: str, **filters):
        deadline = time.time() + 5
        while True:
            for i, msg in enumerate(self.queue):
                if msg.get("type") == kind and all(
                        msg.get(k) == v for k, v in filters.items()):
                    return self.queue.pop(i)
            if time.time() > deadline:
                raise RuntimeError(f"timeout waiting for {kind} {filters}")
            msg = self.read()
            if msg.get("type") == kind and all(
                    msg.get(k) == v for k, v in filters.items()):
                return msg
            self.queue.append(msg)

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


def main():
    root = pathlib.Path(__file__).resolve().parent.parent
    with tempfile.TemporaryDirectory() as tmp:
        db = pathlib.Path(tmp) / "test.db"
        port = 18765
        proc = subprocess.Popen(
            [sys.executable, str(root / "server" / "ifday_server.py"),
             "--host", "127.0.0.1", "--port", str(port),
             "--discovery-port", "18766", "--db", str(db)],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )
        try:
            deadline = time.time() + 8
            while time.time() < deadline:
                try:
                    probe = socket.create_connection(("127.0.0.1", port), timeout=0.5)
                    probe.close()
                    break
                except OSError:
                    time.sleep(0.1)
            else:
                raise RuntimeError("server did not start")

            alice = Client("127.0.0.1", port)
            bob = Client("127.0.0.1", port)
            a = alice.request("register", username="alice", password="secret")["user"]
            b = bob.request("register", username="bob", password="secret")["user"]
            assert a["username"] == "alice" and b["username"] == "bob"

            # 重复账号/错误密码
            bad = Client("127.0.0.1", port)
            bad.send("register", username="alice", password="secret")
            assert not bad.read()["ok"]
            bad.send("login", username="alice", password="wrong")
            assert not bad.read()["ok"]
            bad.close()

            # 搜索 + 添加好友
            found = alice.request("search_users", query="bo")["users"]
            assert any(u["username"] == "bob" for u in found), found
            alice.request("add_friend", username="bob")
            alice.request("list_friends")
            # 上面的 request 会吞掉 push；这里读取 bob 的 friend_added 后继续
            bob.wait_for("friend_added")
            friends = bob.request("list_friends")["friends"]
            assert any(u["username"] == "alice" for u in friends), friends

            # 创建房间、邀请、接受
            room = alice.request("create_room")["room"]
            assert room["host"] == "alice" and room["guest"] is None
            alice.request("invite_friend", room_id=room["id"], username="bob")
            inv = bob.wait_for("invite")
            assert inv["from"] == "alice" and inv["room_id"] == room["id"]
            bob.request("accept_invite", invite_id=inv["invite_id"])
            started_a = alice.wait_for("room_started")
            started_b = bob.wait_for("room_started")
            assert started_a["you_are_host"] is True
            assert started_b["you_are_host"] is False

            # 房间消息中继（只转发给另一个人）
            alice.send("room_relay", data={"kind": "snapshot", "seq": 1})
            got = bob.wait_for("room_relay")
            assert got["data"] == {"kind": "snapshot", "seq": 1}, got
            bob.send("room_relay", data={"kind": "patch", "seq": 1})
            got = alice.wait_for("room_relay")
            assert got["data"] == {"kind": "patch", "seq": 1}, got

            # 第三个人无法进入已满房间
            charlie = Client("127.0.0.1", port)
            charlie.request("register", username="charlie", password="secret")
            # 非好友不能邀请
            err = alice.send("invite_friend", room_id=room["id"], username="charlie")
            resp = alice.read()
            assert resp["rid"] == err and not resp["ok"]
            charlie.close()

            # 离开房间
            bob.request("leave_room")
            update = alice.wait_for("room_update")
            assert update["room"]["guest"] is None

            alice.close()
            bob.close()
            print("multiplayer server smoke test: OK")
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
            if proc.stdout:
                output = proc.stdout.read()
                if output:
                    print(output)


if __name__ == "__main__":
    main()
