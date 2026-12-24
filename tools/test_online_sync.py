#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""端到端联机同步烟雾测试（两个 MainWindow，不点击界面）。

运行：python tools/test_online_sync.py
会用临时服务器和两个离屏窗口验证：
登录/好友/房间邀请、房主快照、客机补丁、10 倍速自动开局。
"""
from __future__ import annotations

import os
import pathlib
import socket
import subprocess
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.main_window import MainWindow  # noqa: E402


def wait_event(app, cond, timeout=8.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        app.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    app.processEvents()
    return bool(cond())


def main():
    with tempfile.TemporaryDirectory() as tmp:
        db = pathlib.Path(tmp) / "sync.db"
        port = 18775
        proc = subprocess.Popen(
            [sys.executable, str(ROOT / "server" / "ifday_server.py"),
             "--host", "127.0.0.1", "--port", str(port),
             "--discovery-port", "18776", "--db", str(db)],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )
        host_win = guest_win = None
        old_question = QMessageBox.question
        old_information = QMessageBox.information
        old_warning = QMessageBox.warning
        try:
            deadline = time.time() + 8
            while time.time() < deadline:
                try:
                    s = socket.create_connection(("127.0.0.1", port), timeout=0.5)
                    s.close()
                    break
                except OSError:
                    time.sleep(0.1)
            else:
                raise RuntimeError("server did not start")

            app = QApplication.instance() or QApplication([])
            QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
            QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
            QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)

            host_win = MainWindow()
            guest_win = MainWindow()
            for win in (host_win, guest_win):
                win._online_token = ""
                win._online_username = ""
            wait_event(app, lambda: True, 0.1)

            host_win._online_login("127.0.0.1", port, "host_p", "secret",
                                   register=True)
            guest_win._online_login("127.0.0.1", port, "guest_p", "secret",
                                    register=True)
            assert wait_event(app, lambda: host_win.online_user is not None
                              and guest_win.online_user is not None), "login"
            assert wait_event(app, lambda: host_win.online_client.is_connected
                              and guest_win.online_client.is_connected), "connect"

            host_win._online_add_friend("guest_p")
            assert wait_event(app, lambda: any(
                f.get("username") == "guest_p" for f in host_win.online_friends)), "friend"
            # 添加好友后双方关系都存在
            guest_win._online_fetch_friends()
            assert wait_event(app, lambda: any(
                f.get("username") == "host_p" for f in guest_win.online_friends)), "friend2"

            host_win._online_create_room()
            assert wait_event(app, lambda: host_win.online_room is not None), "room create"
            assert host_win.online_room["host"] == "host_p"
            host_win._online_invite_friend("guest_p")

            # 客机收到邀请 → 测试里自动接受 → 双方进入房间
            assert wait_event(app, lambda: guest_win._online_guest
                              and host_win._online_host, 10), "room start"
            assert wait_event(app, lambda: guest_win._online_baseline is not None, 10), "initial snapshot"
            assert host_win.running and abs(host_win.speed - 10.0) < 0.01
            assert guest_win.running and abs(guest_win.speed - 10.0) < 0.01
            assert host_win._online_side == "CN"
            assert guest_win._online_side == "US"

            # 控制权限：房主不能操作蓝方，客机不能操作红方
            guest_cn = next(u for u in guest_win.deployed_units
                            if u.get("nation") == "CN")
            guest_win.selected_unit = guest_cn
            before = bool(guest_cn.get("silent"))
            guest_win._order("静默")
            assert bool(guest_cn.get("silent")) == before, "guest controlled CN"
            host_us = next(u for u in host_win.deployed_units
                           if u.get("nation") == "US")
            host_win.selected_unit = host_us
            before = bool(host_us.get("silent"))
            host_win._order("静默")
            assert bool(host_us.get("silent")) == before, "host controlled US"

            # 房主侧 CN 状态经快照传到客机
            host_cn = next(u for u in host_win.deployed_units
                           if u.get("nation") == "CN")
            old_silent = bool(host_cn.get("silent"))
            host_cn["silent"] = not old_silent
            assert wait_event(app, lambda: next(
                (u for u in guest_win.deployed_units
                 if u.get("uid") == host_cn.get("uid")), {}).get("silent") == (not old_silent), 5), "host snapshot"
            host_cn["silent"] = old_silent

            # 客机侧 US 状态经补丁回到房主
            guest_us = next(u for u in guest_win.deployed_units
                            if u.get("nation") == "US")
            guest_us["silent"] = True
            assert wait_event(app, lambda: next(
                (u for u in host_win.deployed_units
                 if u.get("uid") == guest_us.get("uid")), {}).get("silent") is True, 5), "guest patch"

            # 客机的任务/参考点/接触标记也应进入房主状态
            guest_win.missions.append({
                "id": "mission_test", "name": "Guest Mission",
                "nation": "US", "type": "patrol", "units": [],
            })
            guest_win.ref_points.append({
                "name": "Guest RP", "lat": 20.0, "lon": 125.0,
            })
            guest_win.contact_marks["mark_test"] = "hostile"
            assert wait_event(app, lambda: any(
                m.get("id") == "mission_test" for m in host_win.missions), 5), "mission patch"
            assert wait_event(app, lambda: any(
                r.get("name") == "Guest RP" for r in host_win.ref_points), 5), "ref point patch"
            assert wait_event(app, lambda: host_win.contact_marks.get(
                "mark_test") == "hostile", 5), "contact mark patch"

            # 房主暂停应同步到客机
            host_win._toggle_run()
            assert wait_event(app, lambda: not guest_win.running, 5), "pause sync"
            host_win._toggle_run()
            assert wait_event(app, lambda: guest_win.running, 5), "resume sync"

            host_win._online_leave_room()
            assert wait_event(app, lambda: guest_win.online_room is None, 5), "leave"
            print("online sync smoke test: OK")
        finally:
            QMessageBox.question = old_question
            QMessageBox.information = old_information
            QMessageBox.warning = old_warning
            for win in (host_win, guest_win):
                if win is not None:
                    try:
                        win.timer.stop()
                        win._autosave_timer.stop()
                        win.close()
                    except Exception:
                        pass
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
            output = proc.stdout.read() if proc.stdout else ""
            if output:
                print(output)


if __name__ == "__main__":
    main()
