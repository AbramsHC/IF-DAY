#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""存档 / 开局 / 想定特性（State 3）。

- 保存想定、另存为、打开存档
- 自动存档（saves/autosave.json）
- 主菜单（新建 / 快速战斗 / 载入 / 自动存档 / 特性 / 退出）
- 快速战斗：空战、舰艇、潜艇、空海反潜 1v1
- 想定特性开关（持久化到存档）
"""
from __future__ import annotations

import copy
import json
import math
import pathlib

from PySide6.QtCore import Qt, QDateTime
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox,
                               QFileDialog, QFormLayout, QHBoxLayout, QLabel,
                               QListWidget, QListWidgetItem, QMessageBox,
                               QPushButton, QSpinBox, QVBoxLayout)

from sim import geo, catalog
from sim import base as basemod
from sim.domains import weapon_domains
from app.runtime_paths import SAVE_DIR, AUTO_SAVE_PATH
from app.version import (APP_NAME, APP_SUBTITLE, ASSISTANT, AUTHOR, BILIBILI,
                         VERSION)

SAVE_FORMAT = "ifday-save"
LEGACY_SAVE_FORMATS = {"cmo-lite-save"}
SAVE_VERSION = 1


class StateUIMixin:
    DEFAULT_FEATURES = {
        "detailed_gun_fire_control": False,
        "unlimited_base_magazines": True,
        "aircraft_damage": True,
        "realistic_submarine_communications": False,
        "terrain_effects": False,
        "night_weather_sorties": False,
        "air_defense_auto": True,
    }
    FEATURE_INFO = [
        ("detailed_gun_fire_control", "详细舰炮火控",
         "非制导武器的精度受到更多因素影响。"),
        ("unlimited_base_magazines", "基地无限弹药",
         "基地弹药/燃油库存不耗尽时，可无限补给。"),
        ("aircraft_damage", "真实飞机损伤",
         "空中目标按隐身 RCS 计算未命中概率；小型战斗机命中即 100% 损毁。"),
        ("realistic_submarine_communications", "真实潜艇通讯",
         "潜艇潜航时可能失去通讯/数据链。"),
        ("terrain_effects", "地形效应",
         "地形影响机动性、探测与武器效果。"),
        ("night_weather_sorties", "夜间与天气影响出动",
         "夜间和恶劣天气可能延迟或阻止航空出动。"),
        ("air_defense_auto", "防空系统常开",
         "模拟运行时，带 SAM/CIWS 的防空单位/阵地自动开火，并自动拦截来袭导弹。"),
    ]
    QUICK_BATTLE_TYPES = [
        ("a2a", "空战对决（战斗机 1v1）"),
        ("surface", "舰艇单挑（水面舰 1v1）"),
        ("sub", "潜艇单挑（潜艇 1v1）"),
        ("asw", "空海反潜（反潜平台 vs 潜艇）"),
    ]
    QUICK_BATTLE_AREAS = [
        ("菲律宾海", 20.0, 128.0),
        ("东海", 28.0, 126.0),
        ("南海", 16.0, 114.0),
        ("日本海", 38.0, 135.0),
        ("关岛以东", 15.0, 146.0),
        ("美国西海岸", 33.0, -122.0),
        ("夏威夷", 20.0, -157.0),
        ("阿拉斯加", 62.0, -150.0),
        ("北大西洋", 45.0, -30.0),
        ("地中海", 35.0, 18.0),
        ("波斯湾", 26.0, 52.0),
        ("印度洋", -10.0, 80.0),
        ("澳大利亚北部", 15.0, 130.0),
    ]
    QUICK_BATTLE_TIMES = [
        ("清晨 06:00", 6), ("上午 09:00", 9), ("正午 12:00", 12),
        ("傍晚 18:00", 18), ("夜间 22:00", 22),
    ]
    QUICK_BATTLE_SEPARATIONS = [5, 10, 25, 50, 100, 200]

    # ---------------- 特性 ----------------
    def _feature_on(self, key):
        return bool(getattr(self, "features", {}).get(
            key, self.DEFAULT_FEATURES.get(key, False)))

    def _open_features_dialog(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("想定特性 · Scenario Features")
        dlg.resize(620, 480)
        lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel("想定特性与拟真开关（随存档保存）"))
        boxes = {}
        for key, label, desc in self.FEATURE_INFO:
            cb = QCheckBox(f"{label}  —  {desc}")
            cb.setChecked(self._feature_on(key))
            boxes[key] = cb
            lay.addWidget(cb)
        lay.addWidget(QLabel(
            "说明：详细火控（影响非制导武器 PK）、基地无限弹药（关闭后补给消耗基地库存）、"
            "防空系统常开已接入；其余开关目前作为想定标志保留。"))
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        lay.addWidget(buttons)
        if dlg.exec() != QDialog.Accepted:
            return
        for key, cb in boxes.items():
            self.features[key] = cb.isChecked()
        self._log("想定特性已更新：" + "、".join(
            f"{label}={'开' if self.features.get(key) else '关'}"
            for key, label, _ in self.FEATURE_INFO if self.features.get(key)
        ) if any(self.features.values()) else "想定特性已更新：全部关闭")

    # ---------------- 存档 ----------------
    def _snapshot_state(self):
        return {
            "format": SAVE_FORMAT,
            "version": SAVE_VERSION,
            "app_version": VERSION,
            "saved_at": QDateTime.currentDateTime().toString(Qt.ISODate),
            "name": self.scenario.get("name", ""),
            "scenario": copy.deepcopy(self.scenario),
            "base_time": self.base_time.toString(Qt.ISODate),
            "sim_seconds": float(self.sim_seconds),
            "speed": float(self.speed),
            "player_nation": getattr(self, "player_nation", "CN"),
            "features": copy.deepcopy(getattr(self, "features", {})),
            "bases": copy.deepcopy(self.bases),
            "units": copy.deepcopy(self.deployed_units),
            "missions": copy.deepcopy(self.missions),
            "groups": copy.deepcopy(self.groups),
            "ref_points": copy.deepcopy(self.ref_points),
            "op_areas": copy.deepcopy(getattr(self, "op_areas", [])),
            "op_area_counter": int(getattr(self, "_op_area_counter", 0)),
            "stats": copy.deepcopy(getattr(self, "stats", {})),
            "contact_marks": copy.deepcopy(getattr(self, "contact_marks", {})),
            "contact_filter": copy.deepcopy(getattr(self, "contact_filter", {})),
            "projectiles": copy.deepcopy(getattr(self, "projectiles", [])),
            "projectile_counter": int(getattr(self, "_projectile_counter", 0)),
            "mission_counter": int(getattr(self, "_mission_counter", 0)),
            "group_counter": int(getattr(self, "_group_counter", 0)),
        }

    def _write_save_file(self, path, silent=False):
        path = pathlib.Path(path)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(self._snapshot_state(), ensure_ascii=False,
                                       indent=1), encoding="utf-8")
        except Exception as exc:
            self._log(f"保存失败：{exc}")
            return False
        self.save_path = path
        if not silent:
            self._log(f"已保存：{path}")
            self.statusBar().showMessage(f"已保存 {path.name}", 3000)
        return True

    def _save_scenario(self):
        if getattr(self, "save_path", None):
            self._write_save_file(self.save_path)
        else:
            self._save_scenario_as()

    def _save_scenario_as(self):
        SAVE_DIR.mkdir(parents=True, exist_ok=True)
        default = SAVE_DIR / "quicksave.json"
        path, _ = QFileDialog.getSaveFileName(
            self, "另存为", str(default), f"{APP_NAME} 存档 (*.json)")
        if not path:
            return
        if not pathlib.Path(path).suffix:
            path += ".json"
        self._write_save_file(path)

    def _open_scenario_dialog(self):
        SAVE_DIR.mkdir(parents=True, exist_ok=True)
        path, _ = QFileDialog.getOpenFileName(
            self, "打开存档", str(SAVE_DIR), f"{APP_NAME} 存档 (*.json)")
        if not path:
            return
        self._load_save_file(path)

    def _load_autosave(self):
        if not AUTO_SAVE_PATH.exists():
            self._log("读取自动存档：没有自动存档文件")
            return
        self._load_save_file(AUTO_SAVE_PATH)

    def _autosave(self, silent=True):
        try:
            SAVE_DIR.mkdir(parents=True, exist_ok=True)
            AUTO_SAVE_PATH.write_text(
                json.dumps(self._snapshot_state(), ensure_ascii=False, indent=1),
                encoding="utf-8")
            if not silent:
                self.statusBar().showMessage("自动存档完成", 2000)
        except Exception as exc:
            if not silent:
                self._log(f"自动存档失败：{exc}")

    def _exit_app(self):
        self._autosave(silent=True)
        self.close()

    def _rebuild_ui_after_state(self):
        if hasattr(self, "_rebuild_unit_tree"):
            self._rebuild_unit_tree()
        if hasattr(self, "_refresh_base_list"):
            self._refresh_base_list()
        if hasattr(self, "_refresh_group_list"):
            self._refresh_group_list()
        if hasattr(self, "_refresh_ref_list"):
            self._refresh_ref_list()
        if hasattr(self, "_ensure_base_targets"):
            self._ensure_base_targets()
        if hasattr(self, "_ensure_oob_base_firepower"):
            self._ensure_oob_base_firepower()
        self.map_view.op_areas = self.op_areas
        self.left_tabs.setTabText(0, f"单位 {self._visible_unit_count()}")
        self.left_tabs.setTabText(1, f"基地 {len(self.bases)}")

    def _clear_transients(self):
        self.selected_unit = None
        self.selected_base = None
        self._attack_attacker = None
        self._attack_target = None
        self._wp_unit = None
        self._wp_xy = []
        self._mission_draft = None
        self.placing_unit_type = None
        self.placing_nation = None
        self.placing_base_spec = None
        self._adding_ref_point = None
        self._op_area_draft = None
        self.map_view.waypoint_mode = False
        self.map_view.waypoints = []
        self.map_view.selected = None
        self.running = False
        self.run_until = None
        self._ad_cooldowns = {}

    def _apply_state(self, data):
        self.scenario = copy.deepcopy(data.get("scenario") or self.scenario)
        bt = QDateTime.fromString(str(data.get("base_time", "")), Qt.ISODate)
        if bt.isValid():
            self.base_time = bt
        self.sim_seconds = float(data.get("sim_seconds", 0.0) or 0.0)
        self.speed = float(data.get("speed", 1.0) or 1.0)
        feats = dict(self.DEFAULT_FEATURES)
        feats.update(data.get("features") or {})
        self.features = feats
        self.bases[:] = copy.deepcopy(data.get("bases") or [])
        self.deployed_units[:] = copy.deepcopy(data.get("units") or [])
        self.missions[:] = copy.deepcopy(data.get("missions") or [])
        self.ref_points[:] = copy.deepcopy(data.get("ref_points") or [])
        self.op_areas[:] = copy.deepcopy(data.get("op_areas") or [])
        self.groups = copy.deepcopy(data.get("groups") or [])
        self._mission_counter = int(data.get("mission_counter", 0) or 0)
        self._op_area_counter = int(data.get("op_area_counter", 0) or 0)
        self._group_counter = int(data.get("group_counter", 0) or 0)
        stats = data.get("stats") or {}
        self.stats = {
            "shots": dict(stats.get("shots") or {}),
            "damage": dict(stats.get("damage") or {}),
            "misses": dict(stats.get("misses") or {}),
            "losses": list(stats.get("losses") or []),
            "intercepts": dict(stats.get("intercepts") or {
                "launched": 0, "success": 0, "failure": 0}),
        }
        self.contact_marks = dict(data.get("contact_marks") or {})
        cf = {"friendly": True, "hostile": True, "unknown": True}
        cf.update(data.get("contact_filter") or {})
        self.contact_filter = cf
        self.projectiles[:] = copy.deepcopy(data.get("projectiles") or [])
        self._projectile_counter = int(data.get("projectile_counter", 0) or 0)
        self.unit_logs = {}
        self._clear_transients()
        pn = data.get("player_nation")
        self.player_nation = pn if pn in ("CN", "US", "RU") else "CN"
        if hasattr(self, "_sync_player_side_ui"):
            self._sync_player_side_ui()
        self.map_view.units = self.deployed_units
        self.map_view.bases = self.bases
        self.map_view.missions = self.missions
        self.map_view.ref_points = self.ref_points
        self.map_view.op_areas = self.op_areas
        self.map_view.projectiles = self.projectiles
        self.overview.units = self.deployed_units
        self.overview.bases = self.bases
        self._rebuild_ui_after_state()
        self._refresh_info()
        self._update_status_strip()
        self._tick()
        self.map_view.update()
        self.overview.update()
        self.setWindowTitle(f"{APP_NAME} v{VERSION} · {self.scenario.get('name', '')}")

    def _load_save_file(self, path):
        path = pathlib.Path(path)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            self._log(f"载入失败：{exc}")
            return False
        if (not isinstance(data, dict)
                or data.get("format") not in ({SAVE_FORMAT} | LEGACY_SAVE_FORMATS)):
            QMessageBox.warning(self, "打开存档",
                                f"不是有效的 {APP_NAME} 存档文件。")
            return False
        try:
            self._apply_state(data)
        except Exception as exc:
            self._log(f"载入失败：{exc}")
            return False
        self.save_path = path
        self._log(f"载入存档：{path.name}（{data.get('name', '')}）")
        return True

    def _new_scenario(self):
        if self.deployed_units or self.missions:
            ans = QMessageBox.question(
                self, "新建想定",
                "将重置为“全球”初始部署，未保存的修改会丢失。继续？",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if ans != QMessageBox.Yes:
                return
        self.save_path = None
        self.features = dict(self.DEFAULT_FEATURES)
        self.bases[:] = catalog.all_bases()
        self.deployed_units[:] = []
        self.missions.clear()
        self.groups.clear()
        self.ref_points.clear()
        self.op_areas.clear()
        self._mission_counter = 0
        self._op_area_counter = 0
        self._group_counter = 0
        self.unit_logs = {}
        self.stats = {"shots": {}, "damage": {}, "misses": {}, "losses": [],
                      "intercepts": {"launched": 0, "success": 0, "failure": 0}}
        self.contact_marks = {}
        self.contact_filter = {"friendly": True, "hostile": True, "unknown": True}
        self.projectiles.clear()
        self._projectile_counter = 0
        self._load_scenario()
        self.sim_seconds = 0.0
        self.running = False
        self.run_until = None
        self.speed = 1.0
        self.base_time = QDateTime(2026, 12, 15, 14, 0, 0)
        scen_time = self.scenario.get("time")
        if scen_time:
            bt = QDateTime.fromString(str(scen_time), Qt.ISODate)
            if bt.isValid():
                self.base_time = bt
        self._clear_transients()
        self.player_nation = "CN"
        if hasattr(self, "_sync_player_side_ui"):
            self._sync_player_side_ui()
        self._rebuild_ui_after_state()
        self._refresh_info()
        self._update_status_strip()
        self._tick()
        self.map_view.update()
        self.overview.update()
        self.setWindowTitle(f"{APP_NAME} v{VERSION} · {self.scenario.get('name', '')}")
        self.statusBar().showMessage("新建想定：全球 · 初始部署", 4000)
        self._log("新建想定：全球 · 初始部署")

    # ---------------- 主菜单 ----------------
    def _open_main_menu(self):
        dlg = QDialog(self)
        dlg.setWindowTitle(f"{APP_NAME} v{VERSION} · 主菜单")
        dlg.resize(440, 680)
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(46, 28, 46, 26)
        lay.setSpacing(8)
        title = QLabel("IF DAY · JOINT OPERATIONS")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("color:#8fb3d9;font-size:12px;letter-spacing:2px;")
        sub = QLabel(APP_NAME)
        sub.setAlignment(Qt.AlignCenter)
        sub.setStyleSheet("color:#e8eef5;font-size:36px;font-weight:bold;")
        tagline = QLabel(APP_SUBTITLE)
        tagline.setAlignment(Qt.AlignCenter)
        tagline.setStyleSheet("color:#8fb3d9;font-size:14px;")
        ver = QLabel(f"v{VERSION}")
        ver.setAlignment(Qt.AlignCenter)
        ver.setStyleSheet("color:#7d8894;font-size:12px;")
        desc = QLabel(f"当前想定：{self.scenario.get('name', '')}")
        desc.setAlignment(Qt.AlignCenter)
        desc.setStyleSheet("color:#8b96a3;")
        lay.addWidget(title)
        lay.addWidget(sub)
        lay.addWidget(tagline)
        lay.addWidget(ver)
        lay.addWidget(desc)
        lay.addSpacing(18)

        def make(text, fn):
            b = QPushButton(text)
            b.setMinimumHeight(36)
            b.setFont(QFont("Microsoft YaHei UI", 10))
            def clicked():
                dlg.accept()
                fn()
            b.clicked.connect(clicked)
            lay.addWidget(b)
            return b

        make("新建想定", self._new_scenario)
        make("快速战斗...", self._open_quick_battle_dialog)
        make("载入存档...", self._open_scenario_dialog)
        make("读取自动存档", self._load_autosave)
        make("载入完整编制...", self._open_load_orbat_dialog)
        make("想定特性...", self._open_features_dialog)
        lay.addSpacing(10)
        b_enter = QPushButton("进入主界面")
        b_enter.setMinimumHeight(34)
        b_enter.clicked.connect(dlg.reject)
        lay.addWidget(b_enter)
        b_exit = QPushButton("退出")
        b_exit.setMinimumHeight(34)
        def do_exit():
            dlg.reject()
            self._exit_app()
        b_exit.clicked.connect(do_exit)
        lay.addWidget(b_exit)
        lay.addSpacing(10)
        credits = QLabel(
            f"制作 {AUTHOR} · AI 协助 {ASSISTANT} · Bilibili：{BILIBILI}")
        credits.setAlignment(Qt.AlignCenter)
        credits.setStyleSheet("color:#65717e;font-size:10px;")
        lay.addWidget(credits)
        lay.addStretch(1)
        dlg.exec()

    # ---------------- 快速战斗 ----------------
    @staticmethod
    def _quick_battle_area_label(name, lat, lon):
        lat_s = f"{abs(lat):.0f}°{'N' if lat >= 0 else 'S'}"
        lon_s = f"{abs(lon):.0f}°{'E' if lon >= 0 else 'W'}"
        return f"{name}（{lat_s}, {lon_s}）"

    def _quick_battle_own_units(self, typ, nation):
        if typ == "a2a":
            cats = {"fighter"}
        elif typ == "surface":
            cats = {"destroyer", "frigate", "cruiser", "corvette"}
        elif typ == "sub":
            cats = {"submarine"}
        elif typ == "asw":
            cats = {"aew", "helicopter", "destroyer", "frigate"}
        else:
            cats = set()
        return [u for u in self.units
                if u.get("nation") == nation and u.get("category") in cats]

    def _quick_battle_enemy_units(self, typ, nation):
        if typ == "asw":
            cats = {"submarine"}
        elif typ == "a2a":
            cats = {"fighter"}
        elif typ == "surface":
            cats = {"destroyer", "frigate", "cruiser", "corvette"}
        elif typ == "sub":
            cats = {"submarine"}
        else:
            cats = set()
        return [u for u in self.units
                if u.get("nation") == nation and u.get("category") in cats]

    def _quick_pick_weapon(self, tpl, typ):
        prefer = {
            "a2a": ("aam",),
            "surface": ("asm", "cruise_missile", "sam"),
            "sub": ("torpedo", "asroc"),
            "asw": ("torpedo", "asroc"),
        }.get(typ, ())
        target_dom = {
            "a2a": "air", "surface": "ship", "sub": "sub", "asw": "sub",
        }.get(typ)
        best = None
        fallback = None
        for w in tpl.get("weapons", []):
            cnt = int(w.get("count", 0))
            if cnt <= 0:
                continue
            wd = self.weapons_by_id.get(w.get("weapon"))
            if not wd:
                continue
            if target_dom and target_dom not in weapon_domains(
                    w.get("weapon"), wd):
                continue
            item = (float(wd.get("range_max_m", 0.0)), w.get("weapon"), cnt)
            if wd.get("kind") in prefer:
                if best is None or item[0] > best[0]:
                    best = item
            elif fallback is None or item[0] > fallback[0]:
                fallback = item
        return best or fallback

    def _nearest_base_for(self, tpl, lat, lon):
        nation = tpl.get("nation")
        cands = [b for b in self.bases
                 if b.get("nation") == nation and basemod.compatible_unit(tpl, b)]
        if not cands:
            cands = [b for b in self.bases if b.get("nation") == nation]
        if not cands:
            return None
        return min(cands, key=lambda b: geo.haversine_m(
            lat, lon, float(b["lat"]), float(b["lon"])))

    def _start_quick_battle(self, spec):
        own = spec.get("own_tpl")
        enemy = spec.get("enemy_tpl")
        if own is None or enemy is None:
            self._log("快速战斗：缺少参战单位")
            return
        typ = spec.get("type", "a2a")
        area_label, lat, lon = spec.get("area", ("菲律宾海", 20.0, 128.0))
        nm = float(spec.get("separation_nm", 25))
        hour = int(spec.get("hour", 9))
        own_nation = own.get("nation", "CN")
        enemy_nation = enemy.get("nation", "US")
        d_km = nm * 1.852
        dlon = d_km / (111.32 * math.cos(math.radians(lat)))
        own_lon = lon - dlon / 2.0
        enemy_lon = lon + dlon / 2.0
        own_lon = ((own_lon + 180.0) % 360.0) - 180.0
        enemy_lon = ((enemy_lon + 180.0) % 360.0) - 180.0
        btime = QDateTime(2026, 12, 15, hour, 0, 0)

        self.deployed_units.clear()
        self.missions.clear()
        self.groups.clear()
        self.ref_points.clear()
        self.op_areas.clear()
        self._mission_counter = 0
        self._op_area_counter = 0
        self._group_counter = 0
        self.unit_logs = {}
        self.stats = {"shots": {}, "damage": {}, "misses": {}, "losses": [],
                      "intercepts": {"launched": 0, "success": 0, "failure": 0}}
        self.contact_marks = {}
        self.contact_filter = {"friendly": True, "hostile": True, "unknown": True}
        self.projectiles.clear()
        self._projectile_counter = 0
        self.sim_seconds = 0.0
        self.running = False
        self.run_until = None
        self.speed = 1.0
        self.base_time = btime
        self.features = dict(self.DEFAULT_FEATURES)
        self.save_path = None
        self._clear_transients()
        self.player_nation = own_nation
        if hasattr(self, "_sync_player_side_ui"):
            self._sync_player_side_ui()

        own_base = self._nearest_base_for(own, lat, own_lon)
        enemy_base = self._nearest_base_for(enemy, lat, enemy_lon)
        own_inst = self._make_unit_instance(
            own, own_nation, lat, own_lon,
            home_base=own_base.get("id") if own_base else None)
        self.deployed_units.append(own_inst)
        enemy_inst = self._make_unit_instance(
            enemy, enemy_nation, lat, enemy_lon,
            home_base=enemy_base.get("id") if enemy_base else None)
        self.deployed_units.append(enemy_inst)

        enemy_inst["roe"] = spec.get("enemy_roe", "free")
        em = spec.get("enemy_emcon", "passive")
        enemy_inst["emcon"] = {"radar": em, "sonar": em, "oecm": em}
        own_inst["roe"] = "free"

        self.scenario = {
            "id": "quick_battle",
            "name": f"快速战斗 · {dict(self.QUICK_BATTLE_TYPES).get(typ, typ)} · {area_label}",
            "map": self.scenario.get("map", "global"),
            "time": btime.toString(Qt.ISODate),
            "notes": "快速战斗（简化）：双方 1v1 自动接战；天气/地形未建模。",
            "deployments": [],
        }
        self._rebuild_ui_after_state()
        self.overview.units = self.deployed_units
        self.overview.bases = self.bases

        for unit, tpl, other in ((own_inst, own, enemy_inst),
                                 (enemy_inst, enemy, own_inst)):
            weapon = self._quick_pick_weapon(tpl, typ)
            if weapon is None:
                continue
            wrange, wid, cnt = weapon
            self._set_unit_script(unit, [{
                "mode": "attack", "target": other.get("uid"),
                "weapon": wid, "count": min(cnt, 8), "cooldown_s": 5.0,
                "auto_limit": True,
                "speed_mps": self._default_speed(unit),
            }])

        self._refresh_base_list()
        self._refresh_info()
        self._on_unit_selected(own_inst)
        self.map_view.center_on({"lat": lat, "lon": lon})
        self._tick()
        self.map_view.update()
        self.overview.update()
        self.setWindowTitle(f"{APP_NAME} v{VERSION} · {self.scenario.get('name', '')}")
        self._log(
            f"快速战斗开始：{dict(self.QUICK_BATTLE_TYPES).get(typ, typ)}"
            f" · {area_label} · 间距 {nm:g} nm · "
            f"己方 {own_inst.get('name')} vs 敌方 {enemy_inst.get('name')}")

    def _open_quick_battle_dialog(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("快速战斗 · Quick Battle")
        dlg.resize(680, 400)
        form = QFormLayout(dlg)
        typ_combo = QComboBox()
        for val, text in self.QUICK_BATTLE_TYPES:
            typ_combo.addItem(text, val)
        form.addRow("战斗类型", typ_combo)
        side_combo = QComboBox()
        side_combo.addItem("CN（己方）", "CN")
        side_combo.addItem("US（己方）", "US")
        side_combo.addItem("RU（己方）", "RU")
        form.addRow("己方阵营", side_combo)
        enemy_side_combo = QComboBox()
        form.addRow("敌方阵营", enemy_side_combo)
        own_combo = QComboBox()
        form.addRow("己方单位", own_combo)
        enemy_combo = QComboBox()
        form.addRow("敌方单位", enemy_combo)
        sep_combo = QComboBox()
        for nm in self.QUICK_BATTLE_SEPARATIONS:
            sep_combo.addItem(f"{nm} nm", nm)
        sep_combo.setCurrentIndex(0)
        form.addRow("初始间距", sep_combo)
        area_combo = QComboBox()
        for name, lat, lon in self.QUICK_BATTLE_AREAS:
            area_combo.addItem(self._quick_battle_area_label(name, lat, lon),
                               (name, lat, lon))
        form.addRow("战斗区域", area_combo)
        time_combo = QComboBox()
        for text, hour in self.QUICK_BATTLE_TIMES:
            time_combo.addItem(text, hour)
        form.addRow("当地时间", time_combo)
        eroe_combo = QComboBox()
        for text, val in (("自由（Weapons Free）", "free"),
                          ("严格（Tight）", "tight"),
                          ("禁止（Hold Fire）", "hold")):
            eroe_combo.addItem(text, val)
        form.addRow("敌方 ROE", eroe_combo)
        eemcon_combo = QComboBox()
        for text, val in (("主动（Active）", "active"),
                          ("被动（Passive）", "passive")):
            eemcon_combo.addItem(text, val)
        eemcon_combo.setCurrentIndex(1)
        form.addRow("敌方 EMCON", eemcon_combo)
        note = QLabel("快速战斗会清空当前部署，仅保留地图与基地；"
                      "当前不建模天气/地形对探测与机动的影响。")
        note.setWordWrap(True)
        form.addRow(note)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        form.addRow(buttons)

        def refresh_enemy_sides():
            side = side_combo.currentData()
            current = enemy_side_combo.currentData()
            enemy_side_combo.blockSignals(True)
            enemy_side_combo.clear()
            for code in ("CN", "US", "RU"):
                if code != side:
                    enemy_side_combo.addItem(f"{code}（敌方）", code)
            idx = enemy_side_combo.findData(current)
            if idx >= 0:
                enemy_side_combo.setCurrentIndex(idx)
            enemy_side_combo.blockSignals(False)

        def refresh_units():
            typ = typ_combo.currentData()
            side = side_combo.currentData()
            other = enemy_side_combo.currentData()
            own_combo.blockSignals(True)
            enemy_combo.blockSignals(True)
            own_combo.clear()
            enemy_combo.clear()
            for u in self._quick_battle_own_units(typ, side):
                if self._quick_pick_weapon(u, typ) is None:
                    continue
                own_combo.addItem(f"{u.get('name')}  ·  {u.get('category')}", u)
            for u in self._quick_battle_enemy_units(typ, other):
                if self._quick_pick_weapon(u, typ) is None:
                    continue
                enemy_combo.addItem(f"{u.get('name')}  ·  {u.get('category')}", u)
            own_combo.blockSignals(False)
            enemy_combo.blockSignals(False)

        def on_side_changed():
            refresh_enemy_sides()
            refresh_units()

        typ_combo.currentIndexChanged.connect(refresh_units)
        side_combo.currentIndexChanged.connect(on_side_changed)
        enemy_side_combo.currentIndexChanged.connect(refresh_units)
        refresh_enemy_sides()
        refresh_units()

        if dlg.exec() != QDialog.Accepted:
            return
        own_tpl = own_combo.currentData()
        enemy_tpl = enemy_combo.currentData()
        if own_tpl is None or enemy_tpl is None:
            QMessageBox.warning(dlg, "快速战斗",
                                "该类型/阵营没有可用的单位组合。")
            return
        self._start_quick_battle({
            "type": typ_combo.currentData(),
            "own_tpl": own_tpl,
            "enemy_tpl": enemy_tpl,
            "separation_nm": sep_combo.currentData(),
            "area": area_combo.currentData(),
            "hour": time_combo.currentData(),
            "enemy_roe": eroe_combo.currentData(),
            "enemy_emcon": eemcon_combo.currentData(),
        })
