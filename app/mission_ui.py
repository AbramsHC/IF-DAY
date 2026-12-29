#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""任务/调度模块（Mission 2.0）。

任务类型：巡逻 / 打击 / 压制防空 / 护航 / 侦察 / 反潜 / 运输。
区域：圆形（地图选点 + 半径）或参考点多边形（勾选 2+ 参考点）。
支持延迟出动、任务 ROE/WCS、从单位菜单指派/取消任务。
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem,
                               QComboBox, QSpinBox, QPushButton, QVBoxLayout,
                               QHBoxLayout, QMessageBox)

from sim import geo, infra


class MissionUIMixin:
    MISSION_TYPES = [
        ("patrol", "巡逻"),
        ("strike", "打击"),
        ("sead", "压制防空"),
        ("escort", "护航"),
        ("recon", "侦察"),
        ("asw", "反潜"),
        ("transport", "运输"),
    ]
    MISSION_STATES = {"pending": "等待", "active": "执行中",
                      "done": "完成", "cancelled": "取消"}

    @staticmethod
    def _mission_type_label(t):
        return dict(MissionUIMixin.MISSION_TYPES).get(t, t)

    def _mission_state_label(self, t):
        return self.MISSION_STATES.get(t, t)

    def _mission_extra_text(self, m):
        typ = m.get("type")
        if typ in ("strike", "sead"):
            return f"目标 {m.get('target_name') or '?'}"
        if typ == "escort":
            return f"护航 {m.get('leader_name') or '?'}"
        if m.get("area"):
            return f"区域 {len(m.get('area') or [])} 点"
        c = m.get("center")
        if not c:
            return ""
        if typ == "transport":
            return f"目的地 {float(c[0]):.2f}N {float(c[1]):.2f}E"
        return f"中心 {float(c[0]):.2f}N {float(c[1]):.2f}E"

    def _mission_weapon_range(self, u):
        r = float(u.get("_weapon_range_m", 0.0) or 0.0)
        if r <= 0.0:
            for w in u.get("weapons", []):
                wd = self.weapons_by_id.get(w.get("weapon"))
                if wd:
                    r = max(r, float(wd.get("range_max_m", 0.0)))
        return r

    def _mission_center_xy(self, mission):
        c = mission.get("center")
        if not c:
            return None
        return geo.to_xy(float(c[0]), float(c[1]), self.ref_lat, self.ref_lon)

    def _mission_area_xy(self, mission):
        area = mission.get("area")
        if not area:
            return None
        return [list(geo.to_xy(float(p[0]), float(p[1]),
                               self.ref_lat, self.ref_lon)) for p in area]

    # ---------------- 任务窗口 ----------------
    def _open_mission_window(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("任务调度 · Mission Editor")
        dlg.resize(800, 600)
        lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel("当前任务（选中可查看执行单位）"))
        lst = QListWidget()
        lst.setFont(QFont("Microsoft YaHei UI", 9))
        detail = QLabel("—")
        detail.setWordWrap(True)
        detail.setTextFormat(Qt.RichText)
        detail.setStyleSheet("color:#c7d0da;")
        lay.addWidget(lst, 1)
        lay.addWidget(detail)

        def refresh():
            lst.clear()
            for m in self.missions:
                units = [u for u in self.deployed_units
                         if u.get("uid") in set(m.get("units", []))]
                text = (f"{m.get('name')}  ·  "
                        f"{self._mission_type_label(m.get('type'))}  ·  "
                        f"{self._mission_state_label(m.get('state'))}  ·  "
                        f"{len(units)} 个单位")
                extra = self._mission_extra_text(m)
                if extra:
                    text += f"  ·  {extra}"
                it = QListWidgetItem(text)
                it.setData(Qt.UserRole, m)
                lst.addItem(it)
            if not self.missions:
                lst.addItem("（无任务）")
            detail.setText("—")

        def on_sel():
            it = lst.currentItem()
            m = it.data(Qt.UserRole) if it is not None else None
            if not isinstance(m, dict):
                detail.setText("—")
                return
            units = [u for u in self.deployed_units
                     if u.get("uid") in set(m.get("units", []))]
            detail.setText(
                f"<b>{m.get('name')}</b>　"
                f"{self._mission_type_label(m.get('type'))}　"
                f"{self._mission_state_label(m.get('state'))}　"
                f"ROE {m.get('roe') or '继承'}　WCS {m.get('wcs') or '继承'}<br>"
                + "、".join(u.get("name", "?") for u in units))

        lst.currentItemChanged.connect(lambda *_: on_sel())
        refresh()
        if self.missions:
            lst.setCurrentRow(0)

        row = QHBoxLayout()
        b_new = QPushButton("新建任务...")
        b_cancel = QPushButton("取消任务")
        b_close = QPushButton("关闭")

        def do_new():
            dlg.accept()
            self._open_new_mission_dialog()

        def do_cancel():
            it = lst.currentItem()
            m = it.data(Qt.UserRole) if it is not None else None
            if isinstance(m, dict):
                self._cancel_mission(m)
                refresh()

        b_new.clicked.connect(do_new)
        b_cancel.clicked.connect(do_cancel)
        b_close.clicked.connect(dlg.reject)
        row.addWidget(b_new)
        row.addWidget(b_cancel)
        row.addStretch(1)
        row.addWidget(b_close)
        lay.addLayout(row)
        dlg.exec()

    # ---------------- 新建任务 ----------------
    def _open_new_mission_dialog(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("新建任务 · New Mission")
        dlg.resize(700, 760)
        form = QFormLayout(dlg)
        name_edit = QLineEdit()
        name_edit.setPlaceholderText("任务名称（留空自动命名）")
        form.addRow("任务名称", name_edit)
        type_combo = QComboBox()
        for val, text in self.MISSION_TYPES:
            type_combo.addItem(text, val)
        form.addRow("任务类型", type_combo)
        nation_combo = QComboBox()
        nation_combo.addItem("CN", "CN")
        nation_combo.addItem("US", "US")
        nation_combo.addItem("RU", "RU")
        form.addRow("阵营", nation_combo)
        sel = self.selected_unit
        if isinstance(sel, dict) and sel.get("nation") in ("CN", "US", "RU"):
            idx = nation_combo.findData(sel.get("nation"))
            if idx >= 0:
                nation_combo.setCurrentIndex(idx)
        base_combo = QComboBox()
        form.addRow("基地筛选", base_combo)
        search = QLineEdit()
        search.setPlaceholderText("搜索单位...")
        form.addRow("搜索", search)
        lst = QListWidget()
        lst.setFont(QFont("Microsoft YaHei UI", 9))
        lst.setMinimumHeight(160)
        form.addRow("可用单位（勾选）", lst)
        target_combo = QComboBox()
        form.addRow("打击目标", target_combo)
        leader_combo = QComboBox()
        form.addRow("被护航单位", leader_combo)
        radius_spin = QSpinBox()
        radius_spin.setRange(5, 500)
        radius_spin.setValue(80)
        radius_spin.setSuffix(" km")
        form.addRow("巡逻/侦察/反潜半径", radius_spin)
        ref_list = QListWidget()
        ref_list.setFont(QFont("Microsoft YaHei UI", 8))
        ref_list.setMaximumHeight(110)
        form.addRow("参考点区域（勾选2+）", ref_list)
        for rp in getattr(self, "ref_points", []):
            it = QListWidgetItem(f"{rp.get('name', '')}  @ "
                                 f"{float(rp.get('lat', 0)):.2f}N "
                                 f"{float(rp.get('lon', 0)):.2f}E")
            it.setData(Qt.UserRole, (float(rp.get("lat", 0)),
                                     float(rp.get("lon", 0))))
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Unchecked)
            ref_list.addItem(it)
        if ref_list.count() == 0:
            ref_list.addItem("（尚无参考点；可先用 参考点 → 添加参考点...）")
        roe_combo = QComboBox()
        for text, val in (("继承", None), ("自由", "free"), ("严格", "tight"),
                          ("禁止", "hold")):
            roe_combo.addItem(text, val)
        form.addRow("任务 ROE", roe_combo)
        wcs_combo = QComboBox()
        for text, val in (("继承", None), ("自由", "free"), ("严格", "tight"),
                          ("禁止", "hold")):
            wcs_combo.addItem(text, val)
        form.addRow("任务 WCS（全领域）", wcs_combo)
        delay_spin = QSpinBox()
        delay_spin.setRange(0, 240)
        delay_spin.setValue(0)
        delay_spin.setSuffix(" 分钟")
        form.addRow("延迟出动", delay_spin)
        note = QLabel("")
        note.setWordWrap(True)
        form.addRow(note)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        form.addRow(buttons)

        chosen = set()
        if isinstance(sel, dict) and sel.get("uid"):
            chosen.add(sel.get("uid"))

        def on_item_changed(item):
            uid = item.data(Qt.UserRole)
            if uid is None:
                return
            if item.checkState() == Qt.Checked:
                chosen.add(uid)
            else:
                chosen.discard(uid)

        lst.itemChanged.connect(on_item_changed)

        def refresh_bases():
            cur = base_combo.currentData()
            base_combo.blockSignals(True)
            base_combo.clear()
            base_combo.addItem("全部基地", None)
            nat = nation_combo.currentData()
            for b in sorted(self.bases,
                            key=lambda x: (x.get("nation", ""), x.get("name", ""))):
                n = sum(1 for u in self.deployed_units
                        if u.get("home_base") == b.get("id")
                        and u.get("nation") == nat)
                if n:
                    base_combo.addItem(f"{b.get('name')}（{n}）", b.get("id"))
            idx = base_combo.findData(cur)
            if idx >= 0:
                base_combo.setCurrentIndex(idx)
            base_combo.blockSignals(False)

        def refresh_targets():
            cur = target_combo.currentData()
            target_combo.clear()
            nat = nation_combo.currentData()
            typ = type_combo.currentData()
            for u in self.deployed_units:
                if u.get("nation") == nat:
                    continue
                if u.get("state") in ("dead", "disabled") or u.get("standby"):
                    continue
                if typ == "sead" and u.get("category") != "sam":
                    continue
                target_combo.addItem(
                    f"{u.get('name')}  ·  {u.get('category')}", u.get("uid"))
            for b in self.bases:
                if b.get("nation") == nat:
                    continue
                if b.get("state") in ("dead", "disabled"):
                    continue
                if typ == "sead" and b.get("category") != "sam_site":
                    continue
                target_combo.addItem(
                    f"[基地] {b.get('name')}  ·  {b.get('category')}",
                    b.get("id"))
                for st in b.get("subtargets") or []:
                    if st.get("state") in ("dead", "disabled"):
                        continue
                    if typ == "sead" and b.get("category") != "sam_site":
                        continue
                    target_combo.addItem(
                        f"[基地设施] {st.get('name')}  ·  "
                        f"{st.get('kind')}  ·  {infra.target_status_text(st)}",
                        st.get("id"))
            idx = target_combo.findData(cur)
            if idx >= 0:
                target_combo.setCurrentIndex(idx)

        def refresh_leaders():
            cur = leader_combo.currentData()
            leader_combo.clear()
            nat = nation_combo.currentData()
            for u in self.deployed_units:
                if u.get("nation") != nat:
                    continue
                if u.get("state") in ("dead", "disabled") or u.get("standby"):
                    continue
                leader_combo.addItem(
                    f"{u.get('name')}  ·  {u.get('category')}", u.get("uid"))
            idx = leader_combo.findData(cur)
            if idx >= 0:
                leader_combo.setCurrentIndex(idx)

        def refresh_units():
            term = search.text().strip().lower()
            nat = nation_combo.currentData()
            bid = base_combo.currentData()
            lst.blockSignals(True)
            lst.clear()
            for u in self.deployed_units:
                if u.get("nation") != nat:
                    continue
                if bid and u.get("home_base") != bid:
                    continue
                hay = f"{u.get('name')} {u.get('category')} {u.get('id')}"
                if term and term not in hay.lower():
                    continue
                it = QListWidgetItem(
                    f"{u.get('name')}  ·  {u.get('category')}  ·  "
                    f"{u.get('home_base') or '—'}")
                it.setData(Qt.UserRole, u.get("uid"))
                it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
                it.setCheckState(Qt.Checked if u.get("uid") in chosen
                                 else Qt.Unchecked)
                lst.addItem(it)
            lst.blockSignals(False)

        def refresh_type():
            t = type_combo.currentData()
            target_combo.setEnabled(t in ("strike", "sead"))
            if t not in ("strike", "sead"):
                target_combo.setCurrentIndex(-1)
            leader_combo.setEnabled(t == "escort")
            radius_spin.setEnabled(t in ("patrol", "recon", "asw"))
            ref_list.setEnabled(t in ("patrol", "recon", "asw"))
            if t in ("patrol", "recon", "asw"):
                note.setText(
                    "巡逻/侦察/反潜：勾选 2 个以上参考点 = 用参考点定义区域"
                    "（按勾选顺序连成巡逻环线），不勾则确定后点击地图选圆形中心"
                    "（Esc 取消）。")
            elif t in ("strike", "sead"):
                note.setText("打击/压制防空：确定后立即执行，打击所选目标。")
            elif t == "escort":
                note.setText("护航：确定后立即执行，护航单位跟随被护航单位并自动交战。")
            elif t == "transport":
                note.setText("运输：确定后点击地图选择目的地；到达后原地待命"
                             "（当前没有货物系统，按转场处理）。")
            refresh_targets()

        def on_nation():
            refresh_bases()
            refresh_targets()
            refresh_leaders()
            refresh_units()

        type_combo.currentIndexChanged.connect(refresh_type)
        nation_combo.currentIndexChanged.connect(on_nation)
        base_combo.currentIndexChanged.connect(refresh_units)
        search.textChanged.connect(refresh_units)
        refresh_bases()
        refresh_targets()
        refresh_leaders()
        refresh_units()
        refresh_type()

        def checked_unit_uids():
            nat = nation_combo.currentData()
            return {u.get("uid") for u in self.deployed_units
                    if u.get("uid") in chosen and u.get("nation") == nat
                    and u.get("state") not in ("dead", "disabled")}

        def checked_area():
            pts = []
            for i in range(ref_list.count()):
                it = ref_list.item(i)
                if it.data(Qt.UserRole) is None:
                    continue
                if it.checkState() == Qt.Checked:
                    pts.append(list(it.data(Qt.UserRole)))
            return pts

        def on_ok():
            if not checked_unit_uids():
                QMessageBox.warning(dlg, "新建任务", "请至少勾选一个单位。")
                return
            typ = type_combo.currentData()
            if typ in ("strike", "sead") and target_combo.currentData() is None:
                QMessageBox.warning(dlg, "新建任务", "请选择打击目标。")
                return
            if typ == "escort":
                if leader_combo.currentData() is None:
                    QMessageBox.warning(dlg, "新建任务", "请选择被护航单位。")
                    return
                if leader_combo.currentData() in checked_unit_uids():
                    QMessageBox.warning(dlg, "新建任务",
                                        "被护航单位不能同时作为护航单位。")
                    return
            if typ in ("patrol", "recon", "asw"):
                n_area = len(checked_area())
                if n_area == 1:
                    QMessageBox.warning(dlg, "新建任务",
                                        "参考点区域至少需要 2 个点；不勾选则用圆形区域。")
                    return
            dlg.accept()

        buttons.accepted.connect(on_ok)
        buttons.rejected.connect(dlg.reject)
        if dlg.exec() != QDialog.Accepted:
            return
        typ = type_combo.currentData()
        nat = nation_combo.currentData()
        name = name_edit.text().strip() or (
            f"{self._mission_type_label(typ)}任务 {len(self.missions) + 1}")
        uids = checked_unit_uids()
        units = [u for u in self.deployed_units if u.get("uid") in uids]
        area = checked_area() if typ in ("patrol", "recon", "asw") else []
        spec = {
            "name": name, "type": typ, "nation": nat,
            "units": [u.get("uid") for u in units],
            "radius_km": float(radius_spin.value()),
            "target": (target_combo.currentData()
                       if typ in ("strike", "sead") else None),
            "leader": (leader_combo.currentData() if typ == "escort" else None),
            "area": area if len(area) >= 2 else None,
            "roe": roe_combo.currentData(),
            "wcs": wcs_combo.currentData(),
            "delay_min": int(delay_spin.value()),
        }
        need_map = (typ in ("patrol", "recon", "asw") and not spec["area"]) \
            or typ == "transport"
        if need_map:
            self._mission_draft = spec
            self._op_area_draft = None
            self.placing_base_spec = None
            self.placing_unit_type = None
            self.placing_nation = None
            self.map_view.waypoint_mode = False
            self.map_view.waypoints = []
            self._wp_unit = None
            label = "目的地" if typ == "transport" else "中心点"
            self._log(f"任务 {name}：左键点击地图选择{label}，Esc 取消")
            self.statusBar().showMessage(f"任务选点：左键点击地图选择{label}")
        else:
            self._create_mission(spec)

    def _finish_mission_draft(self, lat, lon):
        spec = self._mission_draft
        if spec is None:
            return
        self._mission_draft = None
        self.statusBar().showMessage("")
        self._create_mission(spec, center=(lat, lon))

    # ---------------- 内部：创建 / 派发 ----------------
    def _mission_orders(self, u, mission):
        typ = mission.get("type")
        speed = self._default_speed(u)
        wrange = self._mission_weapon_range(u)
        area_xy = self._mission_area_xy(mission)
        center_xy = self._mission_center_xy(mission)
        if typ in ("patrol", "asw"):
            target_cats = ["submarine"] if typ == "asw" else None
            if area_xy:
                return [{"mode": "cruise", "waypoints": area_xy, "loop": True,
                         "speed_mps": speed, "auto_engage": True,
                         "max_range_m": wrange, "cooldown_s": 5.0,
                         "target_categories": target_cats}]
            return [{"mode": "patrol", "center": list(center_xy),
                     "radius_m": mission["radius_m"], "direction": 1,
                     "speed_mps": speed, "max_range_m": wrange,
                     "cooldown_s": 5.0, "target_categories": target_cats}]
        if typ == "recon":
            if area_xy:
                return [{"mode": "cruise", "waypoints": area_xy, "loop": True,
                         "speed_mps": speed}]
            return [{"mode": "orbit", "center": list(center_xy),
                     "radius_m": mission["radius_m"], "direction": 1,
                     "speed_mps": speed}]
        if typ == "escort":
            return [{"mode": "follow", "leader": mission.get("leader"),
                     "standoff_m": 3000.0, "speed_mps": speed,
                     "max_range_m": wrange, "cooldown_s": 5.0}]
        if typ == "transport":
            return [{"mode": "cruise", "waypoints": [list(center_xy)],
                     "loop": False, "speed_mps": speed},
                    {"mode": "hold"}]
        if typ in ("strike", "sead"):
            wbest = None
            for w in u.get("weapons", []):
                wd = self.weapons_by_id.get(w.get("weapon"))
                if wd is None or int(w.get("count", 0)) <= 0:
                    continue
                if (wbest is None
                        or float(wd.get("range_max_m", 0.0))
                        > float(wbest[1].get("range_max_m", 0.0))):
                    wbest = (w, wd)
            if wbest is None:
                return None
            w, wd = wbest
            n = max(1, min(int(w.get("count", 1)), 4))
            return [{"mode": "attack", "target": mission.get("target"),
                     "weapon": w.get("weapon"), "count": n,
                     "speed_mps": speed, "cooldown_s": 5.0}]
        return None

    def _mission_apply_doctrine(self, u, mission):
        if mission.get("roe"):
            u["roe"] = mission.get("roe")
        wcs = mission.get("wcs")
        if wcs:
            u["wcs"] = {k: wcs for k in ("air", "surface", "sub", "land")}

    def _dispatch_mission(self, mission):
        started = 0
        skipped = []
        for uid in mission.get("units", []):
            u = next((x for x in self.deployed_units
                      if x.get("uid") == uid), None)
            if u is None or u.get("state") in ("dead", "disabled"):
                continue
            orders = self._mission_orders(u, mission)
            if not orders:
                skipped.append(u.get("name"))
                continue
            self._mission_apply_doctrine(u, mission)
            self._set_unit_script(u, orders, mission_id=mission.get("id"))
            started += 1
        type_txt = self._mission_type_label(mission.get("type"))
        self._log(f"任务「{mission.get('name')}」（{type_txt}）："
                  f"{started} 个单位开始执行"
                  + (f"；{len(skipped)} 个无法执行" if skipped else ""),
                  units=[u for u in self.deployed_units
                         if u.get("uid") in set(mission.get("units", []))])

    def _create_mission(self, spec, center=None):
        defs = set(spec.get("units", []))
        units = [u for u in self.deployed_units
                 if u.get("uid") in defs
                 and u.get("state") not in ("dead", "disabled")]
        if not units:
            self._log("任务：没有可用单位")
            return None
        typ = spec.get("type", "patrol")
        area = spec.get("area") or None
        target = None
        leader = None
        if typ in ("strike", "sead"):
            target = self._find_target(spec.get("target"))
            if target is None or target.get("state") in ("dead", "disabled"):
                self._log("任务：打击目标不存在或已毁")
                return None
        if typ == "escort":
            leader = next((u for u in self.deployed_units
                           if u.get("uid") == spec.get("leader")), None)
            if leader is None or leader.get("state") in ("dead", "disabled"):
                self._log("任务：被护航单位不存在或已毁")
                return None
            if leader.get("uid") in {u.get("uid") for u in units}:
                self._log("任务：被护航单位不能同时作为护航单位")
                return None
        if typ in ("patrol", "recon", "asw") and not area and not center:
            self._log("任务：缺少任务区域")
            return None
        if typ == "transport" and not center:
            self._log("任务：缺少目的地")
            return None

        new_uids = {u.get("uid") for u in units}
        for old in list(self.missions):
            if old.get("units"):
                old["units"] = [uid for uid in old["units"]
                                if uid not in new_uids]
                if not old["units"]:
                    self.missions.remove(old)
        self._mission_counter = getattr(self, "_mission_counter", 0) + 1
        delay = int(spec.get("delay_min", 0) or 0)
        mission = {
            "id": f"mission_{self._mission_counter}",
            "name": spec.get("name", "未命名任务"),
            "type": typ,
            "nation": spec.get("nation", ""),
            "units": [u.get("uid") for u in units],
            "center": ([float(center[0]), float(center[1])]
                       if center else None),
            "area": area,
            "radius_m": float(spec.get("radius_km", 80.0)) * 1000.0,
            "target": (target.get("uid") or target.get("id")) if target else None,
            "target_name": target.get("name") if target else "",
            "leader": leader.get("uid") if leader else None,
            "leader_name": leader.get("name") if leader else "",
            "roe": spec.get("roe"),
            "wcs": spec.get("wcs"),
            "delay_min": delay,
            "start_at": float(self.sim_seconds) + delay * 60.0,
            "state": "active",
        }
        self.missions.append(mission)
        if delay > 0:
            mission["state"] = "pending"
            for u in units:
                u["script"] = None
                u["state"] = "standby" if u.get("standby") else "idle"
                u["mission"] = mission["id"]
            self._log(f"任务「{mission['name']}」已排定："
                      f"{self._sim_elapsed_text(delay * 60.0)} 后开始")
        else:
            self._dispatch_mission(mission)
        return mission

    def _sim_elapsed_text(self, seconds):
        try:
            secs = int(seconds)
            h, rem = divmod(secs, 3600)
            m, s = divmod(rem, 60)
            if h:
                return f"{h} 小时 {m} 分"
            if m:
                return f"{m} 分 {s} 秒"
            return f"{s} 秒"
        except (TypeError, ValueError):
            return "—"

    def _advance_missions(self):
        missions = getattr(self, "missions", None)
        if not missions:
            return
        for m in list(missions):
            if (m.get("state") == "pending"
                    and float(self.sim_seconds) >= float(m.get("start_at", 0.0))):
                m["state"] = "active"
                self._dispatch_mission(m)
                self._log(f"任务「{m.get('name')}」开始执行",
                          units=[u for u in self.deployed_units
                                 if u.get("uid") in set(m.get("units", []))])

    def _detach_unit_from_missions(self, u):
        uid = u.get("uid")
        if not uid:
            return
        for m in list(getattr(self, "missions", [])):
            if uid in m.get("units", []):
                m["units"] = [x for x in m["units"] if x != uid]
                if not m["units"]:
                    if m in self.missions:
                        self.missions.remove(m)

    def _cancel_mission(self, mission):
        if not isinstance(mission, dict):
            return
        for uid in mission.get("units", []):
            u = next((x for x in self.deployed_units
                      if x.get("uid") == uid), None)
            if u is None:
                continue
            if u.get("mission") != mission.get("id"):
                continue
            u["script"] = None
            u["state"] = "standby" if u.get("standby") else "idle"
            u["mission"] = None
        if mission in self.missions:
            self.missions.remove(mission)
        self._log(f"任务「{mission.get('name')}」已取消",
                  units=[u for u in self.deployed_units
                         if u.get("uid") in set(mission.get("units", []))])
        self.map_view.update()
        self._refresh_info()

    # ---------------- 指派 / 取消单位任务 ----------------
    def _assign_unit_to_mission(self, mission, unit):
        if mission is None or unit is None:
            return False
        if unit.get("nation") != mission.get("nation"):
            self._log("指派任务：单位与任务阵营不同")
            return False
        if unit.get("state") in ("dead", "disabled"):
            self._log("指派任务：单位已失效")
            return False
        orders = self._mission_orders(unit, mission) if mission.get("state") == "active" else []
        if mission.get("state") == "active" and not orders:
            self._log(f"{unit.get('name')} 没有可用武器，无法执行"
                      f"{self._mission_type_label(mission.get('type'))}任务")
            return False
        uid = unit.get("uid")
        for old in list(self.missions):
            if old is mission:
                continue
            if uid in old.get("units", []):
                old["units"] = [x for x in old["units"] if x != uid]
                if not old["units"]:
                    self.missions.remove(old)
        if uid not in mission.get("units", []):
            mission.setdefault("units", []).append(uid)
        if mission.get("state") == "active":
            self._mission_apply_doctrine(unit, mission)
            self._set_unit_script(unit, orders, mission_id=mission.get("id"))
        else:
            unit["script"] = None
            unit["state"] = "standby" if unit.get("standby") else "idle"
            unit["mission"] = mission.get("id")
        self._log(f"{unit.get('name')} 指派到任务「{mission.get('name')}」",
                  units=[unit])
        self.map_view.update()
        self._refresh_info()
        return True

    def _open_assign_mission_dialog(self):
        u = self.selected_unit
        if u is None:
            self._log("指派任务：请先选中一个单位")
            return
        missions = [m for m in self.missions
                    if m.get("nation") == u.get("nation")]
        if not missions:
            self._log("指派任务：当前没有可用的同阵营任务")
            return
        dlg = QDialog(self)
        dlg.setWindowTitle(f"指派任务 — {u.get('name', '')}")
        dlg.resize(620, 480)
        lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel(
            f"单位：{u.get('name')}（{u.get('category')}）　"
            f"当前任务：{self._mission_name_of(u.get('mission'))}"))
        lst = QListWidget()
        lst.setFont(QFont("Microsoft YaHei UI", 9))
        for m in missions:
            units = [x for x in self.deployed_units
                     if x.get("uid") in set(m.get("units", []))]
            extra = self._mission_extra_text(m)
            it = QListWidgetItem(
                f"{m.get('name')}  ·  {self._mission_type_label(m.get('type'))}"
                f"  ·  {self._mission_state_label(m.get('state'))}"
                f"  ·  {len(units)} 个单位"
                + (f"  ·  {extra}" if extra else ""))
            it.setData(Qt.UserRole, m)
            lst.addItem(it)
        lay.addWidget(lst, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        lay.addWidget(buttons)
        if dlg.exec() != QDialog.Accepted:
            return
        it = lst.currentItem()
        if it is None:
            return
        self._assign_unit_to_mission(it.data(Qt.UserRole), u)

    def _mission_name_of(self, mission_id):
        if not mission_id:
            return "未指派"
        m = next((x for x in self.missions
                  if x.get("id") == mission_id), None)
        return m.get("name") if m else "（任务不存在）"

    def _unassign_unit_mission(self):
        u = self.selected_unit
        if u is None:
            self._log("取消任务：请先选中一个单位")
            return
        mission_id = u.get("mission")
        mission = next((m for m in self.missions
                        if m.get("id") == mission_id), None)
        if mission is None:
            mission = next((m for m in self.missions
                            if u.get("uid") in m.get("units", [])), None)
        if mission is None:
            self._log("取消任务：该单位没有任务")
            return
        mission["units"] = [x for x in mission.get("units", [])
                            if x != u.get("uid")]
        if not mission["units"]:
            if mission in self.missions:
                self.missions.remove(mission)
        u["script"] = None
        u["state"] = "standby" if u.get("standby") else "idle"
        u["mission"] = None
        self._log(f"{u.get('name')} 取消任务「{mission.get('name')}」",
                  units=[u])
        self.map_view.update()
        self._refresh_info()
