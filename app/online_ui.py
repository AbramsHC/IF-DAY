# -*- coding: utf-8 -*-
"""账号、好友与双人房间 UI / 房主权威同步。

服务端只负责账号、好友、房间和消息中继；游戏模拟由房主运行，
房主每 250ms 发送完整快照，客机只显示快照，并把己方操作以字段补丁发回房主。
"""
from __future__ import annotations

import base64
import copy
import json
import zlib

from PySide6.QtCore import Qt, QDateTime, QTimer
from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog, QFormLayout,
                               QGroupBox, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QMessageBox,
                               QPushButton, QSpinBox, QTabWidget, QVBoxLayout,
                               QWidget)

from app.online_client import (DEFAULT_PORT, discover_lan_servers,
                              online_config_path)
from app.runtime_paths import USER_ROOT


class OnlineUIMixin:
    ALLOWED_UNIT_FIELDS = frozenset({
        "script", "script_rules", "state", "standby", "silent", "emcon", "emcon_inherit",
        "wcs", "roe", "wra", "speed_mps", "heading_deg", "home_base", "mission",
    })
    ALLOWED_BASE_FIELDS = frozenset({"emcon", "wcs", "roe", "wra", "silent"})

    # ---------------- 初始化/配置 ----------------
    def _online_init(self):
        from app.online_client import OnlineClient

        self.online_client = OnlineClient(self)
        self.online_client.connected.connect(self._on_online_connected)
        self.online_client.disconnected.connect(self._on_online_disconnected)
        self.online_client.event_received.connect(self._on_online_event)
        self.online_user = None
        self._online_username = ""
        self._online_token = ""
        self._online_server_host = "127.0.0.1"
        self._online_server_port = DEFAULT_PORT
        self.online_friends = []
        self._online_search_results = []
        self.online_room = None
        self.online_role = None
        self.online_peer = None
        self._online_side = None
        self._online_host = False
        self._online_guest = False
        self._online_after_connect = None
        self._online_center = None
        self._online_guest_ack = 0
        self._online_snapshot_seq = 0
        self._online_guest_seq = 0
        self._online_pending_seq = 0
        self._online_baseline = None
        self._online_sent_local = None
        self._online_queued_snapshot = None
        self._online_load_config()
        if self._online_token and self._online_server_host:
            QTimer.singleShot(700, self._online_auto_connect)

    def _online_config_file(self):
        return online_config_path(USER_ROOT)

    def _online_load_config(self):
        path = self._online_config_file()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            data = {}
        if not isinstance(data, dict):
            data = {}
        self._online_server_host = str(data.get("host") or "127.0.0.1")
        try:
            self._online_server_port = int(data.get("port") or DEFAULT_PORT)
        except (TypeError, ValueError):
            self._online_server_port = DEFAULT_PORT
        self._online_username = str(data.get("username") or "")
        self._online_token = str(data.get("token") or "")

    def _online_save_config(self):
        try:
            path = self._online_config_file()
            path.parent.mkdir(parents=True, exist_ok=True)
            data = {
                "host": self._online_server_host,
                "port": int(self._online_server_port),
                "username": self._online_username,
                "token": self._online_token,
            }
            path.write_text(json.dumps(data, ensure_ascii=False, indent=1),
                            encoding="utf-8")
        except Exception:
            pass

    def _online_auto_connect(self):
        if not self._online_token or not self._online_server_host:
            return
        self._online_connect_then(self._online_auth_saved)

    def _online_connect_then(self, action):
        if self.online_client.is_connected:
            action()
            return
        self._online_after_connect = action
        self.online_client.connect_to(self._online_server_host,
                                      self._online_server_port)

    def _on_online_connected(self):
        action = self._online_after_connect
        self._online_after_connect = None
        if action is not None:
            action()
            return
        if self._online_token and self.online_user is None:
            self._online_auth_saved()
        self._online_refresh_center()

    def _on_online_disconnected(self, reason: str):
        self._online_after_connect = None
        if self.online_room is not None:
            self._online_clear_room("联机断开，已退出房间")
        if reason and not self.online_user:
            self._log("联机：" + reason)
        self._online_refresh_center()

    def _online_status_text(self) -> str:
        if not self.online_client.is_connected:
            if self._online_token and not self.online_user:
                return "未连接服务器"
            return "未连接"
        if self.online_user:
            return f"已连接 · 已登录：{self.online_user.get('username')}"
        return "已连接 · 未登录"

    # ---------------- 账号 ----------------
    def _online_auth_saved(self):
        if not self.online_client.is_connected or not self._online_token:
            return

        def done(msg):
            if msg.get("ok"):
                self.online_user = msg.get("user")
                self._online_token = msg.get("token") or self._online_token
                if self.online_user:
                    self._online_username = self.online_user.get("username", "")
                self._online_save_config()
                self.online_friends = []
                self._online_fetch_friends()
                self._log(
                    f"联机：已登录 {self._online_username}（{self._online_server_host}:"
                    f"{self._online_server_port}）")
            else:
                self._online_token = ""
                self._online_save_config()
                self._log("联机：保存的登录已失效，请重新登录")
            self._online_refresh_center()

        self.online_client.request("auth", callback=done,
                                   token=self._online_token)

    def _online_login(self, host, port, username, password, register=False,
                      callback=None):
        host = (host or "127.0.0.1").strip()
        try:
            port = int(port)
        except (TypeError, ValueError):
            port = DEFAULT_PORT
        username = (username or "").strip()
        if not username or not password:
            if callback:
                callback({"ok": False, "error": "请输入账号和密码"})
            return
        server_changed = (host != self._online_server_host
                          or port != self._online_server_port)
        if server_changed and self.online_client.is_connected:
            self.online_client.disconnect("切换服务器")
        self._online_server_host = host
        self._online_server_port = port
        self._online_save_config()

        def send_login():
            kind = "register" if register else "login"

            def done(msg):
                if msg.get("ok"):
                    self.online_user = msg.get("user")
                    self._online_token = msg.get("token", "")
                    if self.online_user:
                        self._online_username = self.online_user.get("username", "")
                    self._online_save_config()
                    action = "注册并登录" if register else "登录"
                    self._log(
                        f"联机：{action}成功 {self._online_username}（{host}:{port}）")
                    self._online_fetch_friends()
                if callback:
                    callback(msg)
                self._online_refresh_center()

            self.online_client.request(kind, callback=done,
                                       username=username, password=password)

        self._online_connect_then(send_login)

    def _online_logout(self, callback=None):
        if self.online_room is not None:
            self._online_leave_room()
        self._online_token = ""
        self._online_username = ""
        self.online_user = None
        self.online_friends = []
        self._online_save_config()
        if self.online_client.is_connected:
            self.online_client.request("logout", callback=lambda _msg: None)
            QTimer.singleShot(180, lambda: self.online_client.disconnect("已退出登录"))
        else:
            self.online_client.disconnect("已退出登录")
        self._log("联机：已退出登录")
        if callback:
            callback({"ok": True})
        self._online_refresh_center()

    def _online_fetch_friends(self, callback=None):
        if not self.online_client.is_connected or not self.online_user:
            return

        def done(msg):
            if msg.get("ok"):
                self.online_friends = list(msg.get("friends") or [])
                self._online_refresh_center()
            if callback:
                callback(msg)

        self.online_client.request("list_friends", callback=done)

    def _online_search(self, query, callback=None):
        if not self.online_client.is_connected or not self.online_user:
            if callback:
                callback({"ok": False, "error": "请先登录"})
            return

        def done(msg):
            if msg.get("ok"):
                self._online_search_results = list(msg.get("users") or [])
                self._online_refresh_center()
            if callback:
                callback(msg)

        self.online_client.request("search_users", callback=done,
                                   query=(query or "").strip())

    def _online_add_friend(self, username, callback=None):
        def done(msg):
            if msg.get("ok"):
                self._log(f"联机：已添加好友 {username}")
                self._online_fetch_friends()
            if callback:
                callback(msg)
            self._online_refresh_center()

        self.online_client.request("add_friend", callback=done,
                                   username=username)

    # ---------------- 房间 ----------------
    def _online_create_room(self, callback=None):
        def done(msg):
            if msg.get("ok"):
                self.online_room = msg.get("room")
                self.online_role = "host"
                self.online_peer = None
                self.running = False
                self.run_until = None
                self.btn_run.setText("▶")
                self.btn_run.setEnabled(False)
                self.speed_combo.setEnabled(False)
                for b in getattr(self, "run_buttons", []):
                    b.setEnabled(False)
                self._online_lock_side("CN")
                self._log(f"联机：已创建房间 "
                          f"{self.online_room.get('id') if self.online_room else ''}"
                          f"（你是红方，等待客机后 10× 开局）")
            if callback:
                callback(msg)
            self._online_refresh_center()

        self.online_client.request("create_room", callback=done)

    def _online_invite_friend(self, username, callback=None):
        if not self._online_username:
            if callback:
                callback({"ok": False, "error": "请先登录"})
            return
        if self.online_room is None:
            def after_create(msg):
                if not msg.get("ok"):
                    if callback:
                        callback(msg)
                    return
                self._online_invite_friend(username, callback)

            self._online_create_room(after_create)
            return
        if self.online_role != "host" or self.online_room.get("guest"):
            if callback:
                callback({"ok": False, "error": "当前房间不能邀请"})
            return

        def done(msg):
            if msg.get("ok"):
                self._log(f"联机：已邀请 {username} 加入房间")
            if callback:
                callback(msg)
            self._online_refresh_center()

        self.online_client.request(
            "invite_friend", callback=done,
            room_id=self.online_room.get("id"), username=username)

    def _online_leave_room(self, callback=None):
        if self.online_room is None:
            if callback:
                callback({"ok": True})
            return

        def done(msg):
            self._online_clear_room("已离开房间")
            if callback:
                callback(msg)

        self.online_client.request("leave_room", callback=done)

    def _online_clear_room(self, log_text=None):
        self.online_room = None
        self.online_role = None
        self.online_peer = None
        self._online_side = None
        self._online_host = False
        self._online_guest = False
        self._online_guest_ack = 0
        self._online_snapshot_seq = 0
        self._online_guest_seq = 0
        self._online_pending_seq = 0
        self._online_baseline = None
        self._online_sent_local = None
        self._online_queued_snapshot = None
        self.running = False
        self.run_until = None
        self.btn_run.setText("▶")
        self.btn_run.setEnabled(True)
        self.speed_combo.setEnabled(True)
        for b in getattr(self, "run_buttons", []):
            b.setEnabled(True)
        if getattr(self, "_player_side_action", None) is not None:
            self._player_side_action.setEnabled(True)
            self._player_side_action.setText(
                f"玩家阵营：{self.player_nation}（切换）")
        if log_text:
            self._log("联机：" + log_text)
        self._online_refresh_center()

    def _online_lock_side(self, side):
        self._online_side = side
        self._set_player_nation(side)
        if getattr(self, "_player_side_action", None) is not None:
            self._player_side_action.setEnabled(False)
            self._player_side_action.setText(f"玩家阵营：{side}（房间固定）")

    def _online_set_host_time(self):
        self.running = True
        self.run_until = None
        self.btn_run.setText("⏸")
        self.btn_run.setEnabled(True)
        self.speed_combo.setEnabled(True)
        for b in getattr(self, "run_buttons", []):
            b.setEnabled(True)
        self.speed = 10.0
        self.speed_combo.blockSignals(True)
        idx = self.speed_combo.findText("×10")
        if idx >= 0:
            self.speed_combo.setCurrentIndex(idx)
        self.speed_combo.blockSignals(False)

    def _online_handle_room_started(self, msg):
        room = msg.get("room") or {}
        you_host = bool(msg.get("you_are_host"))
        self.online_room = room
        self.online_role = "host" if you_host else "guest"
        self.online_peer = room.get("guest") if you_host else room.get("host")
        self._online_side = "CN" if you_host else "US"
        self._online_host = you_host
        self._online_guest = not you_host
        if you_host:
            self._online_guest_ack = 0
            self._online_snapshot_seq = 0
            self._online_lock_side("CN")
            self._online_set_host_time()
            self._log("联机：客机已加入房间，10 倍速自动开局；你是红方 CN")
            self._online_send_snapshot()
        else:
            self._online_pending_seq = 0
            self._online_guest_seq = 0
            self._online_baseline = None
            self._online_sent_local = None
            self._online_queued_snapshot = None
            self._online_lock_side("US")
            self.running = False
            self.btn_run.setText("▶")
            self.btn_run.setEnabled(False)
            self.speed_combo.setEnabled(False)
            for b in getattr(self, "run_buttons", []):
                b.setEnabled(False)
            self.speed = 10.0
            self.speed_combo.blockSignals(True)
            idx = self.speed_combo.findText("×10")
            if idx >= 0:
                self.speed_combo.setCurrentIndex(idx)
            self.speed_combo.blockSignals(False)
            self._log("联机：已加入房间；你是蓝方 US，等待房主同步")
        self._online_refresh_center()

    def _online_handle_room_update(self, msg):
        room = msg.get("room") or {}
        reason = msg.get("reason")
        if reason == "host_left":
            self._online_clear_room("房主已离开，房间关闭")
            QMessageBox.information(self, "房间关闭", "房主已离开，房间已关闭。")
            return
        if reason == "guest_left":
            self.online_room = room
            self.online_peer = None
            self.running = False
            self.btn_run.setText("▶")
            self.btn_run.setEnabled(False)
            self.speed_combo.setEnabled(False)
            for b in getattr(self, "run_buttons", []):
                b.setEnabled(False)
            self._log("联机：客机已离开，等待重新邀请")
            self._online_refresh_center()
            return
        if room:
            self.online_room = room
        self._online_refresh_center()

    def _online_handle_invite(self, msg):
        if self.online_room is not None:
            self.online_client.request("decline_invite",
                                       invite_id=msg.get("invite_id"))
            return
        if not self.online_user:
            return
        inviter = msg.get("from") or "?"
        room_id = msg.get("room_id") or "?"
        ans = QMessageBox.question(
            self, "房间邀请",
            f"{inviter} 邀请你加入房间 {room_id}。\n"
            "房主为红方 CN，你为蓝方 US；两人到齐后自动开局，时间开启、10 倍速。\n"
            "是否接受？",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
        if ans != QMessageBox.Yes:
            self.online_client.request("decline_invite",
                                       invite_id=msg.get("invite_id"))
            return

        def done(resp):
            if not resp.get("ok"):
                QMessageBox.warning(self, "加入失败", resp.get("error", "加入失败"))

        self.online_client.request("accept_invite", callback=done,
                                   invite_id=msg.get("invite_id"))

    def _online_handle_room_relay(self, msg):
        data = msg.get("data")
        if not isinstance(data, dict):
            return
        kind = str(data.get("kind") or "")
        if kind == "snapshot" and self._online_guest:
            self._online_handle_host_snapshot(data)
        elif kind == "patch" and self._online_host:
            self._online_handle_guest_patch(data)

    # ---------------- 联机事件 ----------------
    def _on_online_event(self, msg):
        kind = str(msg.get("type") or "")
        if kind == "invite":
            self._online_handle_invite(msg)
        elif kind == "room_started":
            self._online_handle_room_started(msg)
        elif kind == "room_update":
            self._online_handle_room_update(msg)
        elif kind == "room_relay":
            self._online_handle_room_relay(msg)
        elif kind == "friend_added":
            self._log(f"联机：{msg.get('username')} 添加你为好友")
            self._online_fetch_friends()
        elif kind == "friend_presence":
            username = msg.get("username")
            for row in self.online_friends:
                if row.get("username") == username:
                    row["online"] = bool(msg.get("online"))
            self._online_refresh_center()
        elif kind == "invite_declined":
            self._log(f"联机：{msg.get('username')} 拒绝了房间邀请")
            self._online_refresh_center()

    def _online_refresh_center(self):
        if self._online_center is not None:
            try:
                self._online_center.refresh()
            except Exception:
                pass

    def _online_open_center(self, tab=0):
        if self._online_center is None:
            self._online_center = OnlineCenterDialog(self, tab)
        else:
            self._online_center.tabs.setCurrentIndex(tab)
        self._online_center.show()
        self._online_center.raise_()
        self._online_center.activateWindow()
        self._online_center.refresh()

    # ---------------- 房主同步 ----------------
    def _online_host_tick(self):
        if not self._online_host or not self.online_room:
            return
        if not self.online_room.get("guest"):
            return
        self._online_send_snapshot()

    def _online_send_snapshot(self):
        if not self._online_host or not self.online_room:
            return
        try:
            state = self._snapshot_state()
            state["running"] = bool(self.running)
            raw = json.dumps(state, ensure_ascii=False,
                             separators=(",", ":")).encode("utf-8")
            blob = base64.b64encode(zlib.compress(raw, 1)).decode("ascii")
            self._online_snapshot_seq += 1
            self.online_client.send_event("room_relay", data={
                "kind": "snapshot",
                "seq": self._online_snapshot_seq,
                "ack": self._online_guest_ack,
                "blob": blob,
            })
        except Exception as exc:
            self._log(f"联机：发送快照失败 {exc}")

    def _online_handle_guest_patch(self, data):
        if not self._online_host:
            return
        try:
            seq = int(data.get("seq", 0) or 0)
            raw = zlib.decompress(base64.b64decode(str(data.get("blob") or "")))
            patch = json.loads(raw.decode("utf-8"))
        except Exception:
            return
        if not isinstance(patch, dict):
            return
        changed = self._online_apply_patch_to_state(patch, "US")
        self._online_guest_ack = max(self._online_guest_ack, seq)
        if changed:
            self._online_refresh_after_local_edit()
        self._online_send_snapshot()

    # ---------------- 客机同步 ----------------
    def _online_local_snapshot(self):
        return {
            "units": copy.deepcopy(self.deployed_units),
            "bases": copy.deepcopy(self.bases),
            "missions": copy.deepcopy(self.missions),
            "groups": copy.deepcopy(self.groups),
            "ref_points": copy.deepcopy(self.ref_points),
            "op_areas": copy.deepcopy(self.op_areas),
            "contact_marks": copy.deepcopy(self.contact_marks),
            "counters": {
                "mission": int(getattr(self, "_mission_counter", 0) or 0),
                "group": int(getattr(self, "_group_counter", 0) or 0),
                "op_area": int(getattr(self, "_op_area_counter", 0) or 0),
            },
        }

    def _online_guest_tick(self):
        if self._online_pending_seq or self._online_baseline is None:
            return
        current = self._online_local_snapshot()
        patch = self._online_diff_snapshot(self._online_baseline, current, "US")
        if patch:
            self._online_send_guest_patch(patch, current)
        else:
            self._online_baseline = current

    def _online_send_guest_patch(self, patch, current):
        self._online_guest_seq += 1
        seq = self._online_guest_seq
        try:
            raw = json.dumps(patch, ensure_ascii=False,
                             separators=(",", ":")).encode("utf-8")
            blob = base64.b64encode(zlib.compress(raw, 1)).decode("ascii")
            self.online_client.send_event("room_relay", data={
                "kind": "patch", "seq": seq, "blob": blob})
        except Exception:
            return
        self._online_pending_seq = seq
        self._online_sent_local = current
        self._online_baseline = current

    def _online_handle_host_snapshot(self, data):
        if not self._online_guest:
            return
        try:
            ack = int(data.get("ack", 0) or 0)
            raw = zlib.decompress(base64.b64decode(str(data.get("blob") or "")))
            state = json.loads(raw.decode("utf-8"))
        except Exception:
            return
        if not isinstance(state, dict):
            return
        if self._online_pending_seq and ack < self._online_pending_seq:
            self._online_queued_snapshot = state
            return

        if self._online_pending_seq:
            current = self._online_local_snapshot()
            newer = self._online_diff_snapshot(
                self._online_sent_local, current, "US")
            self._online_apply_host_snapshot(state)
            if newer:
                self._online_apply_patch_to_state(newer, "US")
            self._online_baseline = self._online_local_snapshot()
            self._online_pending_seq = 0
            self._online_sent_local = None
            self._online_queued_snapshot = None
            if newer:
                self._online_send_guest_patch(newer, self._online_baseline)
            self._online_refresh_after_local_edit()
            return

        # 还没发送的本地操作优先，不要被刚到的快照覆盖。
        current = self._online_local_snapshot()
        if self._online_baseline is None:
            self._online_apply_host_snapshot(state)
            self._online_baseline = self._online_local_snapshot()
            self._online_queued_snapshot = None
            return
        unsent = self._online_diff_snapshot(
            self._online_baseline, current, "US")
        if unsent:
            self._online_send_guest_patch(unsent, current)
            self._online_queued_snapshot = state
            return
        self._online_apply_host_snapshot(state)
        self._online_baseline = self._online_local_snapshot()
        self._online_queued_snapshot = None

    @staticmethod
    def _online_diff_entities(old_items, new_items):
        old = {item.get("id"): item for item in (old_items or [])
               if isinstance(item, dict) and item.get("id")}
        new = {item.get("id"): item for item in (new_items or [])
               if isinstance(item, dict) and item.get("id")}
        added = [copy.deepcopy(item) for iid, item in new.items() if iid not in old]
        changed = {}
        for iid, item in new.items():
            if iid not in old or old[iid] == item:
                continue
            fields = {}
            for key, value in item.items():
                if key == "id":
                    continue
                if old[iid].get(key) != value:
                    fields[key] = copy.deepcopy(value)
            if fields:
                changed[iid] = fields
        removed = [iid for iid in old if iid not in new]
        if not (added or changed or removed):
            return None
        return {"added": added, "changed": changed, "removed": removed}

    @staticmethod
    def _online_apply_entities(items, patch):
        if not patch:
            return False
        changed = False
        current = {item.get("id"): item for item in items
                   if isinstance(item, dict) and item.get("id")}
        for iid, fields in (patch.get("changed") or {}).items():
            item = current.get(iid)
            if item is None:
                continue
            for key, value in (fields or {}).items():
                if key == "id":
                    continue
                item[key] = copy.deepcopy(value)
                changed = True
        for iid in patch.get("removed") or []:
            if iid in current:
                items.remove(current[iid])
                changed = True
        for item in patch.get("added") or []:
            if not isinstance(item, dict):
                continue
            iid = item.get("id")
            if not iid or iid in current:
                continue
            items.append(copy.deepcopy(item))
            changed = True
        return changed

    def _online_diff_snapshot(self, base, current, side):
        patch = {"units": {}, "bases": {}}
        old_units = {u.get("uid"): u for u in (base.get("units") or [])
                     if u.get("uid")}
        for u in current.get("units") or []:
            uid = u.get("uid")
            if not uid or u.get("nation") != side:
                continue
            old = old_units.get(uid)
            if old is None:
                continue
            fields = {}
            for key in self.ALLOWED_UNIT_FIELDS:
                if u.get(key) != old.get(key):
                    fields[key] = copy.deepcopy(u.get(key))
            if fields:
                patch["units"][uid] = fields
        old_bases = {b.get("id"): b for b in (base.get("bases") or [])
                     if b.get("id")}
        for b in current.get("bases") or []:
            bid = b.get("id")
            if not bid or b.get("nation") != side:
                continue
            old = old_bases.get(bid)
            if old is None:
                continue
            fields = {}
            for key in self.ALLOWED_BASE_FIELDS:
                if b.get(key) != old.get(key):
                    fields[key] = copy.deepcopy(b.get(key))
            if fields:
                patch["bases"][bid] = fields
        for name in ("missions", "groups", "op_areas"):
            diff = self._online_diff_entities(
                base.get(name) or [], current.get(name) or [])
            if diff:
                patch[name] = diff
        if base.get("ref_points") != current.get("ref_points"):
            patch["ref_points"] = copy.deepcopy(current.get("ref_points") or [])
        if base.get("contact_marks") != current.get("contact_marks"):
            patch["contact_marks"] = copy.deepcopy(current.get("contact_marks") or {})
        old_counters = base.get("counters") or {}
        new_counters = current.get("counters") or {}
        counter_diff = {key: value for key, value in new_counters.items()
                        if old_counters.get(key) != value}
        if counter_diff:
            patch["counters"] = counter_diff
        if not (patch["units"] or patch["bases"]
                or any(k in patch for k in (
                    "missions", "groups", "op_areas", "ref_points",
                    "contact_marks", "counters"))):
            return {}
        return patch

    def _online_apply_patch_to_state(self, patch, side):
        changed = False
        units = {u.get("uid"): u for u in self.deployed_units}
        for uid, fields in (patch.get("units") or {}).items():
            u = units.get(uid)
            if u is None or u.get("nation") != side:
                continue
            for key, value in (fields or {}).items():
                if key not in self.ALLOWED_UNIT_FIELDS:
                    continue
                u[key] = copy.deepcopy(value)
                changed = True
        bases = {b.get("id"): b for b in self.bases}
        for bid, fields in (patch.get("bases") or {}).items():
            b = bases.get(bid)
            if b is None or b.get("nation") != side:
                continue
            for key, value in (fields or {}).items():
                if key not in self.ALLOWED_BASE_FIELDS:
                    continue
                b[key] = copy.deepcopy(value)
                changed = True
        for name in ("missions", "groups", "op_areas"):
            if name in patch:
                if self._online_apply_entities(getattr(self, name),
                                               patch.get(name)):
                    changed = True
        if "ref_points" in patch:
            self.ref_points[:] = copy.deepcopy(patch.get("ref_points") or [])
            changed = True
        if "contact_marks" in patch:
            self.contact_marks = copy.deepcopy(patch.get("contact_marks") or {})
            changed = True
        counters = patch.get("counters") or {}
        if "mission" in counters:
            self._mission_counter = max(
                int(getattr(self, "_mission_counter", 0) or 0),
                int(counters["mission"] or 0))
            changed = True
        if "group" in counters:
            self._group_counter = max(
                int(getattr(self, "_group_counter", 0) or 0),
                int(counters["group"] or 0))
            changed = True
        if "op_area" in counters:
            self._op_area_counter = max(
                int(getattr(self, "_op_area_counter", 0) or 0),
                int(counters["op_area"] or 0))
            changed = True
        return changed

    def _online_apply_host_snapshot(self, state):
        """客机应用房主快照；原地更新单位/基地，保留已选对象引用。"""
        self.scenario = copy.deepcopy(state.get("scenario") or self.scenario)
        bt = QDateTime.fromString(str(state.get("base_time", "")), Qt.ISODate)
        if bt.isValid():
            self.base_time = bt
        self.sim_seconds = float(state.get("sim_seconds", 0.0) or 0.0)
        self.speed = float(state.get("speed", 1.0) or 1.0)
        self.running = bool(state.get("running", False))
        feats = dict(self.DEFAULT_FEATURES)
        feats.update(state.get("features") or {})
        self.features = feats

        old_units = {u.get("uid"): u for u in self.deployed_units}
        new_ids = set()
        for su in state.get("units") or []:
            uid = su.get("uid")
            if uid:
                new_ids.add(uid)
            current = old_units.get(uid)
            if current is not None:
                current.clear()
                current.update(copy.deepcopy(su))
            else:
                self.deployed_units.append(copy.deepcopy(su))
        for uid, old in list(old_units.items()):
            if uid not in new_ids:
                try:
                    self.deployed_units.remove(old)
                except ValueError:
                    pass

        old_bases = {b.get("id"): b for b in self.bases}
        new_base_ids = set()
        for sb in state.get("bases") or []:
            bid = sb.get("id")
            if bid:
                new_base_ids.add(bid)
            current = old_bases.get(bid)
            if current is not None:
                current.clear()
                current.update(copy.deepcopy(sb))
            else:
                self.bases.append(copy.deepcopy(sb))
        for bid, old in list(old_bases.items()):
            if bid not in new_base_ids:
                try:
                    self.bases.remove(old)
                except ValueError:
                    pass

        self.missions[:] = copy.deepcopy(state.get("missions") or [])
        self.groups = copy.deepcopy(state.get("groups") or [])
        self.ref_points[:] = copy.deepcopy(state.get("ref_points") or [])
        self.op_areas[:] = copy.deepcopy(state.get("op_areas") or [])
        self._mission_counter = int(state.get("mission_counter", 0) or 0)
        self._op_area_counter = int(state.get("op_area_counter", 0) or 0)
        self._group_counter = int(state.get("group_counter", 0) or 0)
        stats = state.get("stats") or {}
        self.stats = {
            "shots": dict(stats.get("shots") or {}),
            "damage": dict(stats.get("damage") or {}),
            "misses": dict(stats.get("misses") or {}),
            "losses": list(stats.get("losses") or []),
            "intercepts": dict(stats.get("intercepts") or {
                "launched": 0, "success": 0, "failure": 0}),
        }
        self.contact_marks = dict(state.get("contact_marks") or {})
        cf = {"friendly": True, "hostile": True, "unknown": True}
        cf.update(state.get("contact_filter") or {})
        self.contact_filter = cf
        self.projectiles[:] = copy.deepcopy(state.get("projectiles") or [])
        self._projectile_counter = int(state.get("projectile_counter", 0) or 0)
        self.player_nation = "US"
        self._sync_player_side_ui()

        self.map_view.units = self.deployed_units
        self.map_view.bases = self.bases
        self.map_view.missions = self.missions
        self.map_view.ref_points = self.ref_points
        self.map_view.op_areas = self.op_areas
        self.map_view.projectiles = self.projectiles
        self.overview.units = self.deployed_units
        self.overview.bases = self.bases
        self.selected_unit = self._online_find_unit(
            (self.selected_unit or {}).get("uid"))
        self.selected_base = self._online_find_base(
            (self.selected_base or {}).get("id"))
        self._refresh_info()
        self._update_status_strip()
        self.map_view.update()
        self.overview.update()
        self.btn_run.setText("⏸" if self.running else "▶")
        self.speed_combo.blockSignals(True)
        txt = f"×{int(self.speed) if float(self.speed).is_integer() else self.speed}"
        idx = self.speed_combo.findText(txt)
        if idx >= 0:
            self.speed_combo.setCurrentIndex(idx)
        self.speed_combo.blockSignals(False)

    def _online_find_unit(self, uid):
        if not uid:
            return None
        return next((u for u in self.deployed_units if u.get("uid") == uid), None)

    def _online_find_base(self, bid):
        if not bid:
            return None
        return next((b for b in self.bases if b.get("id") == bid), None)

    def _online_refresh_after_local_edit(self):
        self._refresh_info()
        self._update_status_strip()
        if hasattr(self, "_refresh_ref_list"):
            self._refresh_ref_list()
        if hasattr(self, "_refresh_group_list"):
            self._refresh_group_list()
        self.map_view.update()
        self.overview.update()

    # ---------------- 控制权限 ----------------
    def _online_time_locked(self) -> bool:
        if getattr(self, "_online_guest", False):
            return True
        if getattr(self, "online_room", None) is not None:
            return not (getattr(self, "_online_host", False)
                        and self.online_room.get("guest"))
        return False

    def _online_can_control(self, obj) -> bool:
        if self.online_room is None or not self._online_side:
            return True
        if not isinstance(obj, dict):
            return True
        return obj.get("nation") == self._online_side


class OnlineCenterDialog(QDialog):
    """账号设置、好友与房间入口（非模态，可保持后台在线）。"""

    def __init__(self, win, initial_tab=0):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("IF DAY 联机中心")
        self.resize(740, 640)
        self.setModal(False)
        self.search_results = []
        self._build_ui()
        self.tabs.setCurrentIndex(max(0, min(2, int(initial_tab))))
        win.online_client.connected.connect(self._refresh_connected)
        win.online_client.disconnected.connect(self._refresh_connected)
        self.refresh()

    def _build_ui(self):
        root = QVBoxLayout(self)
        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet("color:#8fb3d9;padding:4px;")
        root.addWidget(self.status_label)
        self.tabs = QTabWidget()
        root.addWidget(self.tabs, 1)
        bottom = QHBoxLayout()
        bottom.addStretch(1)
        self.close_btn = QPushButton("关闭")
        self.close_btn.clicked.connect(self.close)
        bottom.addWidget(self.close_btn)
        root.addLayout(bottom)

        self.room_timer = QTimer(self)
        self.room_timer.timeout.connect(self._refresh_room_status)
        self.room_timer.start(500)

        # 账号
        account = QWidget()
        lay = QVBoxLayout(account)
        server = QGroupBox("服务器")
        sf = QFormLayout(server)
        row = QHBoxLayout()
        self.host_edit = QLineEdit(self.win._online_server_host)
        self.host_edit.setPlaceholderText("服务器 IP，例如 192.168.1.20")
        self.port_spin = QSpinBox()
        self.port_spin.setRange(1, 65535)
        self.port_spin.setValue(int(self.win._online_server_port))
        row.addWidget(self.host_edit, 3)
        row.addWidget(QLabel("端口"))
        row.addWidget(self.port_spin, 1)
        self.discover_btn = QPushButton("自动发现局域网服务器")
        self.discover_btn.clicked.connect(self._discover)
        row.addWidget(self.discover_btn)
        sf.addRow("地址", row)
        lay.addWidget(server)

        account_box = QGroupBox("账号设置")
        af = QFormLayout(account_box)
        self.username_edit = QLineEdit(self.win._online_username)
        self.username_edit.setPlaceholderText("账号名（2-16 个字符）")
        self.password_edit = QLineEdit()
        self.password_edit.setPlaceholderText("密码（注册时至少 4 位）")
        self.password_edit.setEchoMode(QLineEdit.Password)
        af.addRow("账号", self.username_edit)
        af.addRow("密码", self.password_edit)
        buttons = QHBoxLayout()
        self.login_btn = QPushButton("登录")
        self.register_btn = QPushButton("注册并登录")
        self.logout_btn = QPushButton("退出登录")
        self.login_btn.clicked.connect(lambda: self._login(False))
        self.register_btn.clicked.connect(lambda: self._login(True))
        self.logout_btn.clicked.connect(self._logout)
        buttons.addWidget(self.login_btn)
        buttons.addWidget(self.register_btn)
        buttons.addWidget(self.logout_btn)
        af.addRow(buttons)
        self.account_status = QLabel()
        self.account_status.setWordWrap(True)
        af.addRow("状态", self.account_status)
        lay.addWidget(account_box)
        note = QLabel(
            "局域网服务器：在电脑上运行 <code>server/ifday_server.py</code> 后，"
            "同一 Wi-Fi 的设备可填电脑 IP，或点“自动发现”。"
            "账号密码只用于本游戏服务器，请勿复用重要密码。")
        note.setWordWrap(True)
        note.setStyleSheet("color:#7d8894;")
        lay.addWidget(note)
        lay.addStretch(1)
        self.tabs.addTab(account, "账号")

        # 好友
        friends = QWidget()
        fl = QVBoxLayout(friends)
        search_box = QGroupBox("按账号名搜索")
        sl = QVBoxLayout(search_box)
        row = QHBoxLayout()
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("输入账号名")
        self.search_btn = QPushButton("搜索")
        self.add_btn = QPushButton("添加好友")
        self.search_btn.clicked.connect(self._search)
        self.add_btn.clicked.connect(self._add_friend)
        row.addWidget(self.search_edit, 2)
        row.addWidget(self.search_btn)
        row.addWidget(self.add_btn)
        sl.addLayout(row)
        self.search_list = QListWidget()
        self.search_list.setMaximumHeight(140)
        self.search_list.currentItemChanged.connect(
            lambda *_: self._update_selection_buttons())
        sl.addWidget(self.search_list)
        fl.addWidget(search_box)
        friend_box = QGroupBox("我的好友")
        fbl = QVBoxLayout(friend_box)
        self.friends_list = QListWidget()
        self.friends_list.currentItemChanged.connect(
            lambda *_: self._update_selection_buttons())
        fbl.addWidget(self.friends_list, 1)
        frow = QHBoxLayout()
        self.refresh_friends_btn = QPushButton("刷新好友")
        self.invite_btn = QPushButton("邀请加入房间")
        self.refresh_friends_btn.clicked.connect(self._refresh_friends_clicked)
        self.invite_btn.clicked.connect(self._invite_selected)
        frow.addWidget(self.refresh_friends_btn)
        frow.addWidget(self.invite_btn)
        fbl.addLayout(frow)
        fl.addWidget(friend_box, 1)
        self.tabs.addTab(friends, "好友")

        # 房间
        room = QWidget()
        rl = QVBoxLayout(room)
        room_box = QGroupBox("双人房间")
        rf = QVBoxLayout(room_box)
        self.room_label = QLabel()
        self.room_label.setWordWrap(True)
        self.room_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        rf.addWidget(self.room_label)
        rrow = QHBoxLayout()
        self.create_room_btn = QPushButton("创建房间")
        self.leave_room_btn = QPushButton("离开房间")
        self.goto_friends_btn = QPushButton("去好友列表邀请")
        self.create_room_btn.clicked.connect(self._create_room)
        self.leave_room_btn.clicked.connect(self._leave_room)
        self.goto_friends_btn.clicked.connect(lambda: self.tabs.setCurrentIndex(1))
        rrow.addWidget(self.create_room_btn)
        rrow.addWidget(self.leave_room_btn)
        rrow.addWidget(self.goto_friends_btn)
        rf.addLayout(rrow)
        rules = QLabel(
            "规则：房间最多 2 人；邀请方是房主、固定红方 CN；客机固定蓝方 US。"
            "两人到齐后自动开局，时间默认开启，倍速 10×。")
        rules.setWordWrap(True)
        rules.setStyleSheet("color:#7d8894;")
        rf.addWidget(rules)
        rl.addWidget(room_box)
        rl.addStretch(1)
        self.tabs.addTab(room, "房间")

    # ---------------- 状态刷新 ----------------
    def _refresh_connected(self, *_args):
        self.refresh()

    def refresh(self):
        win = self.win
        connected = win.online_client.is_connected
        logged = bool(win.online_user and win._online_token)
        self.status_label.setText(win._online_status_text())
        if logged:
            self.account_status.setText(
                f"已登录：{win.online_user.get('username')}　"
                f"服务器：{win._online_server_host}:{win._online_server_port}")
        elif connected:
            self.account_status.setText("已连接服务器，但尚未登录。")
        else:
            self.account_status.setText("未连接服务器。填写地址后登录/注册。")
        self.login_btn.setEnabled(not logged)
        self.register_btn.setEnabled(not logged)
        self.logout_btn.setEnabled(logged or connected)
        self.username_edit.setEnabled(not logged)
        self.password_edit.setEnabled(not logged)
        self.host_edit.setEnabled(not logged)
        self.port_spin.setEnabled(not logged)
        self.discover_btn.setEnabled(not logged)
        self.search_btn.setEnabled(logged and connected)
        self.search_edit.setEnabled(logged and connected)
        self.add_btn.setEnabled(logged and connected
                                and self.search_list.currentItem() is not None)
        self.refresh_friends_btn.setEnabled(logged and connected)
        self.friends_list.setEnabled(logged and connected)
        self.search_list.setEnabled(logged and connected)
        self.create_room_btn.setEnabled(logged and connected
                                         and win.online_room is None)
        self.leave_room_btn.setEnabled(logged and connected
                                        and win.online_room is not None)

        # 搜索结果
        selected = self._selected_username(self.search_list)
        self.search_list.clear()
        for row in win._online_search_results:
            name = row.get("username", "")
            suffix = "（已是好友）" if row.get("friend") else ""
            suffix += " · 在线" if row.get("online") else " · 离线"
            it = QListWidgetItem(name + suffix)
            it.setData(Qt.UserRole, name)
            self.search_list.addItem(it)
            if name == selected:
                self.search_list.setCurrentItem(it)

        # 好友列表
        selected = self._selected_username(self.friends_list)
        self.friends_list.clear()
        for row in win.online_friends:
            name = row.get("username", "")
            txt = name + ("　· 在线" if row.get("online") else "　· 离线")
            it = QListWidgetItem(txt)
            it.setData(Qt.UserRole, name)
            self.friends_list.addItem(it)
            if name == selected:
                self.friends_list.setCurrentItem(it)
        self._refresh_room_status()
        self._update_selection_buttons()

    def _refresh_room_status(self):
        win = self.win
        room = win.online_room
        if room:
            if win.online_role == "host":
                peer = room.get("guest")
                state = "对战中" if peer else "等待好友加入"
                role = "房主（红方 CN）"
                if peer:
                    time_text = "已开启，10×" if win.running else "已暂停（由房主控制）"
                else:
                    time_text = "等待客机加入"
            else:
                state = "对战中"
                role = "客机（蓝方 US）"
                time_text = "已开启，10×（由房主控制）" if win.running else "由房主控制"
            self.room_label.setText(
                f"房间号：{room.get('id')}\n"
                f"你的身份：{role}\n"
                f"房主：{room.get('host')}\n"
                f"客机：{room.get('guest') or '（等待加入）'}\n"
                f"状态：{state}\n"
                f"时间：{time_text}")
        else:
            self.room_label.setText(
                "尚未加入房间。\n房主可先创建房间，再到“好友”里邀请在线好友；"
                "客机会收到邀请弹窗。")

    def _update_selection_buttons(self):
        win = self.win
        connected = win.online_client.is_connected
        logged = bool(win.online_user and win._online_token)
        room = win.online_room
        self.add_btn.setEnabled(
            logged and connected and self.search_list.currentItem() is not None)
        can_invite = (
            logged and connected
            and self.friends_list.currentItem() is not None
            and (room is None or (win.online_role == "host"
                                  and not room.get("guest"))))
        self.invite_btn.setEnabled(bool(can_invite))

    @staticmethod
    def _selected_username(lst):
        it = lst.currentItem()
        return it.data(Qt.UserRole) if it is not None else None

    # ---------------- 操作 ----------------
    def _login(self, register):
        self.account_status.setText("正在连接/登录…")
        self.win._online_login(
            self.host_edit.text(), self.port_spin.value(),
            self.username_edit.text(), self.password_edit.text(),
            register=register, callback=self._login_result)

    def _login_result(self, msg):
        if msg.get("ok"):
            self.password_edit.clear()
            self.account_status.setText(
                f"登录成功：{self.win.online_user.get('username')}")
            self.win._online_fetch_friends()
        else:
            self.account_status.setText("失败：" + str(msg.get("error", "未知错误")))
        self.refresh()

    def _logout(self):
        self.win._online_logout()
        self.account_status.setText("已退出登录")
        self.refresh()

    def _discover(self):
        self.discover_btn.setEnabled(False)
        self.account_status.setText("正在局域网搜索服务器…")
        QApplication.processEvents()
        try:
            found = discover_lan_servers(timeout=1.5)
        finally:
            self.discover_btn.setEnabled(True)
        if found:
            first = found[0]
            self.host_edit.setText(str(first["host"]))
            self.port_spin.setValue(int(first["port"]))
            self.account_status.setText(
                f"发现：{first.get('name')} @ {first['host']}:{first['port']}")
        else:
            self.account_status.setText(
                "未发现局域网服务器。确认电脑已启动 server/ifday_server.py、"
                "设备与电脑在同一 Wi-Fi，或手动填写电脑 IP。")

    def _search(self):
        self._search_callback()

    def _search_callback(self):
        self.win._online_search(self.search_edit.text(), self._search_done)

    def _search_done(self, msg):
        if msg.get("ok"):
            self.search_results = list(msg.get("users") or [])
        self.refresh()

    def _add_friend(self):
        name = self._selected_username(self.search_list)
        if not name:
            return
        self.win._online_add_friend(name, self._friend_action_done)

    def _refresh_friends_clicked(self):
        self.win._online_fetch_friends(lambda _msg: self.refresh())

    def _invite_selected(self):
        name = self._selected_username(self.friends_list)
        if not name:
            return
        self.win._online_invite_friend(name, self._friend_action_done)

    def _friend_action_done(self, msg):
        if not msg.get("ok"):
            self.account_status.setText("失败：" + str(msg.get("error", "未知错误")))
        else:
            self.account_status.setText("操作成功")
        self.refresh()

    def _create_room(self):
        self.win._online_create_room(self._room_action_done)

    def _leave_room(self):
        self.win._online_leave_room(lambda _msg: self.refresh())

    def _room_action_done(self, msg):
        if not msg.get("ok"):
            self.account_status.setText("失败：" + str(msg.get("error", "未知错误")))
        self.refresh()
