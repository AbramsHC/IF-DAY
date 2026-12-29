#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""基地模块的 UI 混入：基地窗口、驻扎调整、增派单位。

依赖 MainWindow 提供的属性：bases / deployed_units / units / selected_base /
selected_unit / unit_list / base_list / map_view / ref_lat / ref_lon。
"""
from __future__ import annotations

from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import (QFont, QIcon, QPixmap, QPainter, QPen, QColor,
                           QPainterPath)
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QLabel, QListWidget,
                               QListWidgetItem, QPushButton, QVBoxLayout,
                               QHBoxLayout, QLineEdit, QSpinBox, QComboBox,
                               QFormLayout, QTextEdit, QMessageBox, QScrollArea,
                               QFrame, QTreeWidget, QTreeWidgetItem,
                               QAbstractItemView, QWidget)

from sim import base as basemod
from sim import geo
from sim import coastline, infra
from app.version import APP_NAME, VERSION

CAT_LABEL = {
    "airbase": "机场", "naval_base": "海军基地", "radar_site": "雷达站",
    "sam_site": "防空阵地", "command_post": "指挥所",
    "missile_site": "导弹阵地", "depot": "仓库",
    "ground_base": "地面部队基地",
}

_INFRA_ICON_CACHE = {}


def _infra_icon(kind):
    icon = _INFRA_ICON_CACHE.get(kind)
    if icon is not None:
        return icon
    pm = QPixmap(16, 16)
    pm.fill(Qt.transparent)
    qp = QPainter(pm)
    qp.setRenderHint(QPainter.Antialiasing, True)
    qp.setPen(QPen(QColor("#9cc3e8"), 1.4))
    qp.setBrush(Qt.NoBrush)
    if kind == "runway":
        qp.drawLine(QPointF(2.5, 12.0), QPointF(13.5, 4.0))
        qp.drawLine(QPointF(4.5, 13.5), QPointF(14.5, 6.5))
    elif kind == "port":
        qp.drawEllipse(QPointF(8.0, 3.2), 1.3, 1.3)
        qp.drawLine(QPointF(8.0, 4.5), QPointF(8.0, 13.0))
        qp.drawLine(QPointF(4.3, 7.0), QPointF(11.7, 7.0))
        path = QPainterPath()
        path.moveTo(3.3, 9.2)
        path.quadTo(3.3, 13.3, 8.0, 13.3)
        path.quadTo(12.7, 13.3, 12.7, 9.2)
        qp.drawPath(path)
    else:
        qp.drawLine(QPointF(3.0, 7.0), QPointF(8.0, 3.0))
        qp.drawLine(QPointF(8.0, 3.0), QPointF(13.0, 7.0))
        qp.drawRect(QRectF(4.0, 7.0, 8.0, 6.0))
    qp.end()
    icon = QIcon(pm)
    _INFRA_ICON_CACHE[kind] = icon
    return icon


UNIT_CAT_LABEL = {
    "carrier": "航母", "cruiser": "巡洋舰", "destroyer": "驱逐舰",
    "frigate": "护卫舰", "corvette": "轻型护卫舰", "missile_boat": "导弹艇",
    "amphibious": "两栖舰", "submarine": "潜艇",
    "auxiliary_supply": "综合补给舰", "hospital": "医院船", "salvage": "救捞船",
    "submarine_support": "潜艇支援舰", "minesweeper": "扫雷舰",
    "training": "训练舰", "fighter": "战斗机", "bomber": "轰炸机",
    "aew": "预警/巡逻机", "ew": "电子战机", "transport": "运输机",
    "tanker": "加油机", "trainer": "教练机", "uav": "无人机",
    "helicopter": "直升机", "ground_vehicle": "地面装备", "sam": "防空导弹",
    "coastal_battery": "岸防导弹",
}


class BaseUIMixin:
    # ---------------- 编制表 / 完整编制 ----------------
    @staticmethod
    def _orbat_service_order():
        return ["PLA Navy", "PLA Air Force", "PLA Army", "PLA Rocket Force",
                "USN", "USAF", "USMC", "USA", "USSF",
                "Russian Navy", "Russian Aerospace Forces", "Russian Ground Forces",
                "Strategic Rocket Forces", "Russian Airborne Forces",
                "Joint", "Joint Command"]

    def _orbat_base_summary(self):
        base_by_id = {b.get("id"): b for b in self.bases}
        grouped = {}
        for rec in getattr(self, "stationing", []) or []:
            svc = rec.get("service", "?")
            grouped.setdefault(svc, {}).setdefault(rec.get("base"), []).append(rec)
        order = self._orbat_service_order()
        out = []
        for svc in order + sorted(set(grouped) - set(order)):
            if svc not in grouped:
                continue
            bases = []
            for bid in sorted(grouped[svc],
                              key=lambda x: base_by_id.get(x, {}).get("name", x)):
                bases.append((base_by_id.get(bid), grouped[svc][bid]))
            out.append((svc, bases))
        return out

    def _open_orbat_window(self):
        records = getattr(self, "stationing", []) or []
        if not records:
            self._log("编制表：没有编制数据")
            return
        unit_by_id = {u.get("id"): u for u in self.units}
        base_ids = {r.get("base") for r in records}
        parts = ["<h3 style='color:#e8eef5'>全球 · 正式编制表</h3>",
                 f"<p style='color:#9aa7b4'>{len(records)} 个单位，"
                 f"{len(base_ids)} 个基地；数量取自大纲条目"
                 f"（— 表示大纲未给数量）。</p>"]
        for svc, bases in self._orbat_base_summary():
            n = sum(len(recs) for _, recs in bases)
            parts.append(f"<h3 style='color:#c7d0da'>{svc}（{n}）</h3>")
            for b, recs in bases:
                bname = b.get("name") if b else "?"
                bcat = b.get("category") if b else ""
                parts.append(
                    f"<h4 style='color:#8fc76b;margin-bottom:2px'>{bname}"
                    f" <span style='color:#7d8894;font-weight:normal'>"
                    f"({bcat})</span></h4>")
                parts.append(
                    "<table cellspacing='0' cellpadding='2' width='100%'>"
                    "<tr><th align='left'>单位</th><th align='left'>类别</th>"
                    "<th align='right'>数量</th></tr>")
                for rec in recs:
                    u = unit_by_id.get(rec.get("unit"))
                    if u is None:
                        continue
                    cat = UNIT_CAT_LABEL.get(u.get("category"),
                                             u.get("category"))
                    cnt = rec.get("count")
                    cnt_txt = "—" if cnt is None else str(cnt)
                    parts.append(
                        f"<tr><td>{u.get('name')}</td><td>{cat}</td>"
                        f"<td align='right'>{cnt_txt}</td></tr>")
                parts.append("</table>")
        dlg = QDialog(self)
        dlg.setWindowTitle("编制表 · Order of Battle")
        dlg.resize(780, 660)
        lay = QVBoxLayout(dlg)
        edit = QTextEdit()
        edit.setReadOnly(True)
        edit.setHtml("".join(parts))
        lay.addWidget(edit, 1)
        row = QHBoxLayout()
        b_load = QPushButton("载入完整编制")
        b_close = QPushButton("关闭")
        b_load.clicked.connect(
            lambda: (dlg.accept(), self._open_load_orbat_dialog()))
        b_close.clicked.connect(dlg.reject)
        row.addWidget(b_load)
        row.addStretch(1)
        row.addWidget(b_close)
        lay.addLayout(row)
        dlg.exec()

    def _open_load_orbat_dialog(self):
        records = getattr(self, "stationing", []) or []
        if not records:
            self._log("完整编制：没有编制数据")
            return
        ans = QMessageBox.question(
            self, "载入完整编制",
            f"将清空当前部署，按编制表载入 {len(records)} 个单位到各自的基地。\n继续？",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if ans != QMessageBox.Yes:
            return
        self._load_orbat()

    def _load_orbat(self):
        records = getattr(self, "stationing", []) or []
        if not records:
            return
        self._clear_transients()
        self.unit_logs = {}
        self.stats = {"shots": {}, "damage": {}, "misses": {}, "losses": [],
                      "intercepts": {"launched": 0, "success": 0, "failure": 0}}
        self.contact_marks = {}
        self.contact_filter = {"friendly": True, "hostile": True, "unknown": True}
        unit_by_id = {u.get("id"): u for u in self.units}
        base_by_id = {b.get("id"): b for b in self.bases}
        self.deployed_units.clear()
        if hasattr(self, "projectiles"):
            self.projectiles.clear()
            if hasattr(self, "_projectile_counter"):
                self._projectile_counter = 0
        self.groups = []
        self.selected_unit = None
        self.selected_base = None
        self._attack_attacker = None
        self._attack_target = None
        self._wp_unit = None
        self.save_path = None
        self.map_view.waypoints = []
        self.unit_list.clear()
        if hasattr(self, "missions"):
            self.missions.clear()
        if hasattr(self, "_mission_draft"):
            self._mission_draft = None
        if hasattr(self, "group_list"):
            self.group_list.clear()
        created = 0
        missing = 0
        used_bases = set()
        for rec in records:
            tpl = unit_by_id.get(rec.get("unit"))
            base = base_by_id.get(rec.get("base"))
            if tpl is None or base is None:
                missing += 1
                continue
            inst = self._make_unit_instance(
                tpl, base.get("nation"), float(base["lat"]), float(base["lon"]),
                home_base=base.get("id"))
            inst["oob_count"] = rec.get("count")
            if (inst.get("category") in basemod.AIR_CATS
                    or inst.get("category") in basemod.SHIP_CATS):
                inst["standby"] = True
                inst["state"] = "standby"
            self.deployed_units.append(inst)
            used_bases.add(base.get("id"))
            created += 1
        if hasattr(self, "_apply_oob_base_firepower"):
            self._apply_oob_base_firepower()
        for base in self.bases:
            st = basemod.stationed_units(self.deployed_units, base.get("id"))
            for i, u in enumerate(st):
                lat, lon = basemod.place_around(base, i, len(st))
                u["lat"] = lat
                u["lon"] = lon
                u["pos"] = list(geo.to_xy(lat, lon, self.ref_lat, self.ref_lon))
        if hasattr(self, "_rebuild_unit_tree"):
            self._rebuild_unit_tree()
        if hasattr(self, "left_tabs"):
            self.left_tabs.setTabText(0, f"单位 {self._visible_unit_count()}")
        if hasattr(self, "group_list") and hasattr(self, "_refresh_group_list"):
            self._refresh_group_list()
        self._refresh_base_list()
        self.map_view.update()
        self._refresh_info()
        if hasattr(self, "_update_status_strip"):
            self._update_status_strip()
        if hasattr(self, "scenario"):
            self.scenario["name"] = "全球 · 完整编制"
        self.setWindowTitle(f"{APP_NAME} v{VERSION} · {self.scenario.get('name', '')}")
        self._log(f"载入完整编制：{created} 个单位，{len(used_bases)} 个基地"
                  + (f"，{missing} 条缺失" if missing else ""))

    # ---------------- 新建基地（自定义） ----------------
    BASE_CATEGORY_CHOICES = [
        ("airbase", "机场"), ("naval_base", "海军基地"),
        ("ground_base", "地面部队基地"), ("radar_site", "雷达站"),
        ("sam_site", "防空阵地"), ("command_post", "指挥所"),
        ("missile_site", "导弹阵地"), ("depot", "仓库"),
    ]

    @staticmethod
    def _base_capacity_form(cat):
        return {
            "airbase": ("停车位", 48, 1, 200),
            "naval_base": ("泊位", 8, 1, 50),
            "ground_base": ("编制人数", 5000, 100, 20000),
            "radar_site": ("天线高度 (m)", 25, 5, 200),
            "sam_site": ("发射架", 8, 1, 24),
            "command_post": ("人员", 200, 10, 1000),
            "missile_site": ("发射架", 6, 1, 24),
            "depot": ("储备 (千吨)", 500, 10, 5000),
        }.get(cat, ("容量", 36, 1, 200))

    @staticmethod
    def _base_capacity_for(cat, value):
        if cat == "airbase":
            return {"parking": int(value),
                    "runways": [{"length_m": 2800.0, "heading_deg": 0.0}],
                    "repair_level": 2, "fuel_kg": 2000000.0,
                    "ammo_kg": 800000.0}
        if cat == "naval_base":
            return {"berths": int(value), "drydocks": 1, "repair_level": 2,
                    "fuel_kg": 1500000.0, "ammo_kg": 500000.0}
        if cat == "ground_base":
            return {"garrison": int(value), "repair_level": 2,
                    "fuel_kg": 1500000.0, "ammo_kg": 400000.0}
        if cat == "radar_site":
            return {"height_m": float(value), "mobility": "fixed"}
        if cat == "sam_site":
            return {"launchers": int(value), "reload_s": 300.0}
        if cat == "command_post":
            return {"staff": int(value)}
        if cat == "missile_site":
            return {"launchers": int(value), "reload_s": 600.0,
                    "fuel_kg": 800000.0, "ammo_kg": 300000.0}
        if cat == "depot":
            t = float(value) * 1000.0
            return {"fuel_kg": t, "ammo_kg": t * 0.5, "repair_level": 1}
        return {"parking": int(value)}

    @staticmethod
    def _default_service(cat, nation):
        if nation == "CN":
            return {"airbase": "PLA Air Force", "naval_base": "PLA Navy",
                    "ground_base": "PLA Army", "missile_site": "PLA Rocket Force",
                    "radar_site": "PLA Air Force", "sam_site": "PLA Air Force",
                    "command_post": "联合作战", "depot": "联合作战"}.get(cat, "PLA")
        if nation == "RU":
            return {"airbase": "Russian Aerospace Forces",
                    "naval_base": "Russian Navy",
                    "ground_base": "Russian Ground Forces",
                    "missile_site": "Strategic Rocket Forces",
                    "radar_site": "Russian Aerospace Forces",
                    "sam_site": "Russian Aerospace Forces",
                    "command_post": "Joint Command",
                    "depot": "Russian Ground Forces"}.get(cat, "Russian Ground Forces")
        return {"airbase": "USAF", "naval_base": "USN", "ground_base": "USA",
                "command_post": "USA", "missile_site": "USA"}.get(cat, "USA")

    def _open_new_base_dialog(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("新建基地 · New Base")
        dlg.resize(460, 360)
        form = QFormLayout(dlg)
        name_edit = QLineEdit()
        name_edit.setPlaceholderText("基地名称")
        form.addRow("名称", name_edit)
        cat_combo = QComboBox()
        for val, text in self.BASE_CATEGORY_CHOICES:
            cat_combo.addItem(text, val)
        form.addRow("类别", cat_combo)
        nation_combo = QComboBox()
        nation_combo.addItem("CN", "CN")
        nation_combo.addItem("US", "US")
        nation_combo.addItem("RU", "RU")
        form.addRow("国家", nation_combo)
        service_combo = QComboBox()
        service_combo.setEditable(True)
        service_combo.addItems(["PLA Army", "PLA Navy", "PLA Air Force",
                                "PLA Rocket Force", "联合作战", "USA", "USAF",
                                "USN", "USMC", "Russian Navy",
                                "Russian Aerospace Forces", "Russian Ground Forces",
                                "Strategic Rocket Forces", "Russian Airborne Forces",
                                "Joint Command"])
        form.addRow("军种/使用方", service_combo)
        value_label = QLabel("容量")
        value_spin = QSpinBox()
        form.addRow(value_label, value_spin)
        note = QLabel("左键点击地图放置；容量按类别默认值，主字段可调。")
        note.setWordWrap(True)
        form.addRow(note)

        def on_category():
            text, default, lo, hi = self._base_capacity_form(cat_combo.currentData())
            value_label.setText(text)
            value_spin.setRange(lo, hi)
            value_spin.setValue(default)

        def on_nation():
            service_combo.setCurrentText(
                self._default_service(cat_combo.currentData(),
                                      nation_combo.currentData()))

        cat_combo.currentIndexChanged.connect(on_category)
        nation_combo.currentIndexChanged.connect(on_nation)
        on_category()
        on_nation()
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        form.addRow(buttons)
        if dlg.exec() != QDialog.Accepted:
            return
        name = name_edit.text().strip()
        if not name:
            n = sum(1 for b in self.bases
                    if str(b.get("id", "")).startswith("base_custom_")) + 1
            name = f"自定义基地 {n}"
        cat = cat_combo.currentData()
        nation = nation_combo.currentData()
        service = service_combo.currentText().strip() or self._default_service(
            cat, nation)
        self.placing_base_spec = {
            "name": name, "category": cat, "nation": nation,
            "service": service,
            "capacity": self._base_capacity_for(cat, value_spin.value()),
        }
        self.placing_unit_type = None
        self.placing_nation = None
        self.map_view.waypoint_mode = False
        self.map_view.waypoints = []
        self._wp_unit = None
        self._log(f"新建基地：{name}（{nation} / {service}）"
                  f" — 左键点击地图放置，Esc 取消")
        self.statusBar().showMessage("新建基地：左键点击地图放置，Esc 取消")

    def _place_base(self, lat, lon):
        spec = self.placing_base_spec
        if spec is None:
            return
        self.placing_base_spec = None
        used = {b.get("id") for b in self.bases}
        n = 1
        while f"base_custom_{n}" in used:
            n += 1
        base = {
            "id": f"base_custom_{n}",
            "name": spec["name"], "category": spec["category"],
            "nation": spec["nation"], "service": spec.get("service", ""),
            "lat": round(lat, 4), "lon": round(lon, 4),
            "state": "idle", "silent": False,
            "datalink": ("cn_ground_dl" if spec["nation"] == "CN"
                         else "ru_ground_dl" if spec["nation"] == "RU"
                         else "us_link16"),
            "sensors": [], "weapons": [],
            "capacity": spec["capacity"],
            "confidence": "placeholder", "source": "用户自定义（运行时）",
            "notes": "自定义基地",
        }
        if hasattr(self, "_ensure_base_targets"):
            self._ensure_base_targets(base)
        self.bases.append(base)
        self.map_view.update()
        self._refresh_base_list()
        self._on_base_selected(base)
        self.left_tabs.setCurrentIndex(1)
        self._log(f"新建基地 {base['name']}（{base['nation']}）"
                  f"@ {lat:.2f}N {lon:.2f}E", units=[base])
        self.statusBar().showMessage(f"已创建基地 {base['name']}")

    # ---------------- 驻扎关系 ----------------
    def _base_by_id(self, base_id):
        if not base_id:
            return None
        return next((b for b in self.bases if b.get("id") == base_id), None)

    def _stationed(self, base):
        return basemod.stationed_units(self.deployed_units, base.get("id"))

    def _refresh_base_list(self):
        if not hasattr(self, "base_list"):
            return
        self.base_list.clear()
        for b in sorted(self.bases,
                        key=lambda x: (x.get("nation", ""), x.get("name", ""))):
            n = len(basemod.stationed_units(self.deployed_units, b.get("id")))
            text = (f"{b.get('name')}  ·  "
                    f"{CAT_LABEL.get(b.get('category'), b.get('category'))}")
            if n:
                text += f"  ·  驻 {n}"
            item = QListWidgetItem(text)
            item.setData(Qt.UserRole, b)
            self.base_list.addItem(item)
        if hasattr(self, "left_tabs"):
            self.left_tabs.setTabText(0, f"单位 {self._visible_unit_count()}")
            self.left_tabs.setTabText(1, f"基地 {len(self.bases)}")
        if hasattr(self, "count_label"):
            self.count_label.setText(
                f" 单位 {len(self.units)} · 基地 {len(self.bases)}")

    def _relayout_base(self, base, only_standby=False):
        if base is None:
            return
        st = self._stationed(base)
        if only_standby:
            st = [u for u in st if u.get("standby")]
        for i, u in enumerate(st):
            lat, lon = basemod.place_around(base, i, len(st))
            u["lat"] = lat
            u["lon"] = lon
            u["pos"] = list(geo.to_xy(lat, lon, self.ref_lat, self.ref_lon))
        self.map_view.update()
        self._refresh_base_list()
        self._refresh_info()

    def _assign_unit_to_base(self, unit, base):
        if unit is None or base is None:
            return
        old_id = unit.get("home_base")
        if old_id == base.get("id"):
            return
        unit["home_base"] = base.get("id")
        if (unit.get("category") in basemod.AIR_CATS
                or unit.get("category") in basemod.SHIP_CATS):
            unit["standby"] = True
            unit["script"] = None
            unit["state"] = "standby"
            unit["mission"] = None
            if hasattr(self, "_detach_unit_from_missions"):
                self._detach_unit_from_missions(unit)
            if hasattr(self, "_refresh_unit_list_marker"):
                self._refresh_unit_list_marker(unit)
        old_base = self._base_by_id(old_id)
        self._relayout_base(base)
        if old_base is not None and old_base is not base:
            self._relayout_base(old_base)
        self._log(f"{unit.get('name')} 驻扎到 {base.get('name')}"
                  f"（{base.get('id')}）", units=[unit])
        self._refresh_info()

    # ---------------- 驻扎基地对话框（单位菜单） ----------------
    def _open_station_dialog(self):
        u = self.selected_unit
        if u is None:
            self._log("驻扎基地：请先选中一个单位")
            return
        bases = [b for b in self.bases
                 if b.get("nation") == u.get("nation")
                 and basemod.compatible_unit(u, b)]
        if not bases:
            self._log("驻扎基地：没有可用的兼容基地")
            return
        dlg = QDialog(self)
        dlg.setWindowTitle(f"驻扎基地 — {u.get('name', '')}")
        dlg.resize(560, 460)
        lay = QVBoxLayout(dlg)
        cur = self._base_by_id(u.get("home_base"))
        lay.addWidget(QLabel(
            f"单位：{u.get('name')}（{u.get('category')}）　"
            f"当前：{cur.get('name') if cur else '未驻扎'}"))
        lst = QListWidget()
        lst.setFont(QFont("Microsoft YaHei UI", 9))
        for b in bases:
            n = len(basemod.stationed_units(self.deployed_units, b.get("id")))
            it = QListWidgetItem(
                f"{b.get('name')}  ·  "
                f"{CAT_LABEL.get(b.get('category'), b.get('category'))}  ·  驻 {n}")
            it.setData(Qt.UserRole, b)
            lst.addItem(it)
            if b.get("id") == u.get("home_base"):
                lst.setCurrentItem(it)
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
        base = it.data(Qt.UserRole)
        self._assign_unit_to_base(u, base)
        problems = basemod.capacity_problems(base, self.deployed_units)
        if problems:
            self._log(f"{base.get('name')} 超容：" + "、".join(problems))

    # ---------------- 基地窗口 ----------------
    def _open_base_window(self):
        base = self.selected_base
        if base is None and self.selected_unit is not None:
            base = self._base_by_id(self.selected_unit.get("home_base"))
        if base is None:
            self._log("基地窗口：请先选中一个基地")
            return
        self._show_base_window(base)

    def _base_coast_info(self, base):
        """缓存并返回基地海岸线判定（基于 1:110m 地图底图）。"""
        cache = getattr(self, "_base_coast_cache", None)
        if cache is None:
            cache = {}
            self._base_coast_cache = cache
        key = (base.get("id"), base.get("lat"), base.get("lon"),
               base.get("category"))
        if key not in cache:
            land = (getattr(self, "map_data", {}) or {}).get("land", [])
            cache[key] = coastline.base_coast_info(base, land)
        return cache[key]

    def _show_base_window(self, base):
        dlg = QDialog(self)
        dlg.setWindowTitle(f"基地 · Base — {base.get('name', '')}")
        dlg.resize(680, 800)
        outer = QVBoxLayout(dlg)
        outer.setContentsMargins(6, 6, 6, 6)
        scroll = QScrollArea(dlg)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        content = QWidget()
        lay = QVBoxLayout(content)
        lay.setContentsMargins(0, 0, 0, 0)
        scroll.setWidget(content)
        outer.addWidget(scroll, 1)
        cap = base.get("capacity", {}) or {}
        usage = basemod.capacity_usage(base, self.deployed_units)
        coast = self._base_coast_info(base)
        lines = [
            f"<b>{base.get('name')}</b>　"
            f"{CAT_LABEL.get(base.get('category'), base.get('category'))}"
            f" · {base.get('nation')}",
            f"<span style='color:#7d8894'>军种</span>　{base.get('service') or '—'}　"
            f"<span style='color:#7d8894'>位置</span>　{base.get('lat')}N "
            f"{base.get('lon')}E　"
            f"<span style='color:#7d8894'>状态</span>　{base.get('state')}",
            f"<span style='color:#7d8894'>海岸线</span>　"
            f"{coastline.coast_text(coast)}",
        ]
        weapons = base.get("weapons") or []
        wtext = "、".join(
            f"{self.weapons_by_id.get(w.get('weapon'), {}).get('name', w.get('weapon'))}"
            f"×{w.get('count', 1)}" for w in weapons) or "无"
        lines.append(f"<span style='color:#7d8894'>武器</span>　{wtext}")
        if float(base.get("damage", 0.0) or 0.0) > 0.0:
            lines.append(f"<span style='color:#7d8894'>损伤</span>　"
                         f"{float(base.get('damage', 0.0)) * 100:.1f}%")
        lab = QLabel("<div style='line-height:170%'>" + "<br>".join(lines) + "</div>")
        lab.setTextFormat(Qt.RichText)
        lab.setWordWrap(True)
        lay.addWidget(lab)

        unit_by_id = {u.get("id"): u for u in self.units}
        fire_units = basemod.base_firepower_units(
            base.get("id"), getattr(self, "stationing", []), unit_by_id)
        if fire_units:
            lay.addWidget(QLabel(
                f"下属火力（按编制：{len(fire_units)} 个地面/岸防/防空单位）"))
            fp_tree = QTreeWidget()
            fp_tree.setHeaderLabels(["火力单位", "武器"])
            fp_tree.setFont(QFont("Microsoft YaHei UI", 9))
            fp_tree.setRootIsDecorated(False)
            fp_tree.setColumnWidth(0, 240)
            fp_tree.header().setStretchLastSection(True)
            fp_tree.setUniformRowHeights(True)
            for row in fire_units:
                wtext = "、".join(
                    f"{self.weapons_by_id.get(w.get('weapon'), {}).get('name', w.get('weapon'))}"
                    f"×{w.get('count', 1)}" for w in row.get("weapons", [])) or "—"
                fp_tree.addTopLevelItem(
                    QTreeWidgetItem([row.get("name", "—"), wtext]))
            fp_tree.setFixedHeight(
                min(150, 34 + 24 * len(fire_units)))
            lay.addWidget(fp_tree)

        lay.addWidget(QLabel("基础设施（跑道 / 配套设施 / 港口）"))
        infra_tree = QTreeWidget()
        infra_tree.setHeaderLabels(["设施", "状态"])
        infra_tree.setFont(QFont("Microsoft YaHei UI", 9))
        infra_tree.setRootIsDecorated(True)
        infra_tree.setIndentation(14)
        infra_tree.setColumnWidth(0, 240)
        infra_tree.header().setStretchLastSection(True)
        infra_tree.setUniformRowHeights(True)

        def add_group(title, rows, icon_kind=None):
            if not rows:
                return
            g = QTreeWidgetItem([title, ""])
            g.setFirstColumnSpanned(True)
            if icon_kind:
                g.setIcon(0, _infra_icon(icon_kind))
            for row in rows:
                child = QTreeWidgetItem([row.get("name", ""), row.get("value", "")])
                if icon_kind:
                    child.setIcon(0, _infra_icon(icon_kind))
                g.addChild(child)
            infra_tree.addTopLevelItem(g)

        def _sub_status(kind, index=None, key=None):
            for t in base.get("subtargets") or []:
                if t.get("kind") != kind:
                    continue
                if index is not None and int(t.get("index", 0) or 0) != index:
                    continue
                if key is not None and t.get("facility_key") != key:
                    continue
                return infra.target_status_text(t)
            return ""

        runways = infra.runway_rows(base)
        for r in runways:
            st_txt = _sub_status("runway", index=int(r.get("index", 0) or 0))
            if st_txt:
                r["value"] = f"{r.get('value', '')} · {st_txt}"
        add_group(f"跑道（{len(runways)}）", runways, "runway")
        facilities = infra.facility_rows(base, usage)
        for r in facilities:
            st_txt = _sub_status("facility", key=r.get("key"))
            if st_txt:
                r["value"] = f"{r.get('value', '')} · {st_txt}"
        add_group(f"配套设施（{len(facilities)}）", facilities, "facility")
        radar_targets = [t for t in (base.get("subtargets") or [])
                         if t.get("kind") == "radar"]
        if radar_targets:
            radar_rows = []
            for t in radar_targets:
                radar_rows.append({
                    "name": t.get("short_name", "雷达"),
                    "value": (f"{t.get('value', '')} · "
                              f"{infra.target_status_text(t)}"),
                })
            add_group(f"雷达（{len(radar_targets)}）", radar_rows, "facility")
        ports = infra.port_rows(base, usage, bool(coast.get("coastal")))
        if ports:
            port_rows = []
            for i, p in enumerate(ports):
                val = (f"泊位 {p['used_berths']}/{p['berths']} · "
                       f"干船坞 {p['drydocks']}")
                st_txt = _sub_status("port", index=i)
                if st_txt:
                    val += f" · {st_txt}"
                port_rows.append({"name": p["name"], "value": val})
            add_group(f"港口（{len(ports)}）", port_rows, "port")
        elif coast.get("coastal") and base.get("category") in (
                "airbase", "naval_base", "ground_base", "depot"):
            add_group("港口", [{"name": "（未设泊位/港口）", "value": ""}], "port")
        if infra_tree.topLevelItemCount() == 0:
            lay.addWidget(QLabel("（无跑道 / 配套设施 / 港口数据）"))
        else:
            infra_tree.expandAll()
            nrows = sum(1 + infra_tree.topLevelItem(i).childCount()
                        for i in range(infra_tree.topLevelItemCount()))
            infra_tree.setFixedHeight(min(330, 44 + 26 * nrows))
            lay.addWidget(infra_tree)

        st = basemod.stationed_units(self.deployed_units, base.get("id"))
        lay.addWidget(QLabel(f"驻扎单位（{len(st)}）"))
        unit_lst = QListWidget()
        unit_lst.setFont(QFont("Microsoft YaHei UI", 9))
        unit_lst.setSelectionMode(QAbstractItemView.ExtendedSelection)
        for u in st:
            state_txt = basemod.standby_label(u) or u.get('state')
            it = QListWidgetItem(f"{u.get('name')}  ·  {u.get('category')}  ·  "
                                 f"{state_txt}")
            it.setData(Qt.UserRole, u.get("uid"))
            unit_lst.addItem(it)
        if not st:
            unit_lst.addItem("（暂无驻扎单位）")
        lay.addWidget(unit_lst, 1)

        def pick_unit(item):
            uid = item.data(Qt.UserRole)
            u = next((x for x in self.deployed_units
                      if x.get("uid") == uid), None)
            if u is not None:
                dlg.accept()
                self._on_unit_selected(u)

        unit_lst.itemDoubleClicked.connect(pick_unit)

        row = QHBoxLayout()
        b_strike = None
        if weapons:
            b_strike = QPushButton("火力打击...")

            def do_strike():
                dlg.accept()
                self.selected_unit = None
                self._on_base_selected(base)
                self._open_weapon_allocation_dialog()

            b_strike.clicked.connect(do_strike)
        b_assign = QPushButton("分配单位...")
        b_add = QPushButton("增派单位...")
        b_launch = QPushButton("起飞/出港单位")
        b_launch.setToolTip(
            "打开单位勾选列表，支持多选；驻扎列表中已选中的单位会自动预选。"
            "飞机起飞后自动巡逻，舰艇出港到最近海域。")
        b_close = QPushButton("关闭")

        def do_launch_units():
            preselected = set()
            for item in unit_lst.selectedItems():
                uid = item.data(Qt.UserRole)
                if uid:
                    preselected.add(uid)
            launched = self._open_launch_dialog(
                "both", base.get("id"), preselected=preselected, parent=dlg)
            if launched:
                dlg.accept()

        def do_assign():
            dlg.accept()
            self._open_assign_units_dialog(base)
            self._show_base_window(base)

        def do_add():
            dlg.accept()
            self._open_add_units_dialog(base)
            self._show_base_window(base)

        b_assign.clicked.connect(do_assign)
        b_add.clicked.connect(do_add)
        b_launch.clicked.connect(do_launch_units)
        b_close.clicked.connect(dlg.reject)
        if b_strike is not None:
            row.addWidget(b_strike)
        row.addWidget(b_launch)
        row.addWidget(b_assign)
        row.addWidget(b_add)
        row.addStretch(1)
        row.addWidget(b_close)
        outer.addLayout(row)
        dlg.exec()

    # ---------------- 分配驻扎单位 ----------------
    def _open_assign_units_dialog(self, base):
        dlg = QDialog(self)
        dlg.setWindowTitle(f"分配驻扎单位 — {base.get('name', '')}")
        dlg.resize(560, 540)
        lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel(
            f"勾选要驻扎到 {base.get('name')} 的单位（仅显示同国别单位）"))
        lst = QListWidget()
        lst.setFont(QFont("Microsoft YaHei UI", 9))
        cands = [u for u in self.deployed_units
                 if u.get("nation") == base.get("nation")
                 and basemod.compatible_unit(u, base)]
        for u in cands:
            hb = self._base_by_id(u.get("home_base"))
            it = QListWidgetItem(
                f"{u.get('name')}  ·  {u.get('category')}  ·  "
                f"现驻 {hb.get('name') if hb else '—'}")
            it.setData(Qt.UserRole, u.get("uid"))
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if u.get("home_base") == base.get("id")
                             else Qt.Unchecked)
            lst.addItem(it)
        if not cands:
            lst.addItem("（该国别无已部署单位）")
        lay.addWidget(lst, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        lay.addWidget(buttons)
        if dlg.exec() != QDialog.Accepted:
            return
        checked = set()
        for i in range(lst.count()):
            it = lst.item(i)
            if it.data(Qt.UserRole) is not None and it.checkState() == Qt.Checked:
                checked.add(it.data(Qt.UserRole))
        affected = {base.get("id")}
        moved = []
        for u in cands:
            uid = u.get("uid")
            old = u.get("home_base")
            if uid in checked:
                if old != base.get("id"):
                    if old:
                        affected.add(old)
                    u["home_base"] = base.get("id")
                    moved.append(u)
            elif old == base.get("id"):
                u["home_base"] = None
        for bid in affected:
            b = self._base_by_id(bid)
            if b is not None:
                self._relayout_base(b)
        if moved:
            self._log("驻扎调整：" + "、".join(
                f"{u.get('name')} → {base.get('name')}" for u in moved),
                units=moved)
        problems = basemod.capacity_problems(base, self.deployed_units)
        if problems:
            self._log(f"{base.get('name')} 超容：" + "、".join(problems))

    # ---------------- 增派单位 ----------------
    def _open_add_units_dialog(self, base):
        dlg = QDialog(self)
        dlg.setWindowTitle(f"增派单位 — {base.get('name', '')}")
        dlg.resize(600, 540)
        lay = QVBoxLayout(dlg)
        row = QHBoxLayout()
        row.addWidget(QLabel("搜索"))
        search = QLineEdit()
        search.setPlaceholderText("单位名 / 类别 / id")
        row.addWidget(search, 1)
        row.addWidget(QLabel("数量"))
        count_spin = QSpinBox()
        count_spin.setRange(1, 20)
        count_spin.setValue(1)
        row.addWidget(count_spin)
        lay.addLayout(row)
        tree = QTreeWidget()
        tree.setFont(QFont("Microsoft YaHei UI", 9))
        tree.setHeaderHidden(True)
        tree.setRootIsDecorated(True)
        tree.setUniformRowHeights(True)
        tree.setIndentation(16)

        def fill(term=""):
            tree.clear()
            groups = {}
            for tpl in self.units:
                if tpl.get("nation") != base.get("nation"):
                    continue
                cat = tpl.get("category") or "unknown"
                cat_label = UNIT_CAT_LABEL.get(cat, cat)
                hay = f"{tpl.get('id')} {tpl.get('name')} {cat} {cat_label}"
                if term and term.lower() not in hay.lower():
                    continue
                groups.setdefault(cat, []).append(tpl)
            order = list(UNIT_CAT_LABEL.keys())
            cats = [c for c in order if c in groups]
            cats += sorted(c for c in groups if c not in order)
            for cat in cats:
                tpls = sorted(groups[cat], key=lambda x: (
                    str(x.get("name") or ""), str(x.get("id") or "")))
                cat_label = UNIT_CAT_LABEL.get(cat, cat)
                parent = QTreeWidgetItem(
                    [f"{cat_label}（{len(tpls)}）"])
                parent.setFlags(Qt.ItemIsEnabled)
                for tpl in tpls:
                    child = QTreeWidgetItem(
                        [f"{tpl.get('name')}  ·  {tpl.get('id')}"])
                    child.setData(0, Qt.UserRole, tpl)
                    child.setToolTip(
                        0, f"{tpl.get('name')}（{cat_label}）")
                    parent.addChild(child)
                tree.addTopLevelItem(parent)
                if term:
                    parent.setExpanded(True)
            if not cats:
                empty = QTreeWidgetItem(["（没有匹配的单位）"])
                empty.setFlags(Qt.ItemIsEnabled)
                tree.addTopLevelItem(empty)

        fill()
        search.textChanged.connect(fill)
        lay.addWidget(tree, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        lay.addWidget(buttons)
        if dlg.exec() != QDialog.Accepted:
            return
        it = tree.currentItem()
        if it is None or it.data(0, Qt.UserRole) is None:
            self._log("增派单位：未选择单位类型")
            return
        self._spawn_units_at_base(base, it.data(0, Qt.UserRole), count_spin.value())

    def _spawn_units_at_base(self, base, tpl, count=1):
        created = []
        for _ in range(count):
            inst = self._make_unit_instance(
                tpl, base.get("nation"), float(base["lat"]), float(base["lon"]),
                home_base=base.get("id"))
            if (inst.get("category") in basemod.AIR_CATS
                    or inst.get("category") in basemod.SHIP_CATS):
                inst["standby"] = True
                inst["state"] = "standby"
            self.deployed_units.append(inst)
            created.append(inst)
        self._relayout_base(base)
        if hasattr(self, "_rebuild_unit_tree"):
            self._rebuild_unit_tree()
        if created:
            self._log(f"增派 {len(created)} 个单位到 {base.get('name')}："
                      + "、".join(u.get("name") for u in created), units=created)
            self._on_unit_selected(created[-1])
        problems = basemod.capacity_problems(base, self.deployed_units)
        if problems:
            self._log(f"{base.get('name')} 超容：" + "、".join(problems))
