# -*- coding: utf-8 -*-
"""CMO 风格主窗口：菜单 + 指令栏 + 地图 + 侧栏 + 消息日志 + 时间条。"""

from __future__ import annotations

import json
import math
import random

from PySide6.QtCore import Qt, QTimer, QDateTime, QPointF
from PySide6.QtGui import (QAction, QFont, QShortcut, QKeySequence,
                           QGuiApplication)
from PySide6.QtWidgets import (QMainWindow, QDockWidget, QListWidget,
                               QListWidgetItem, QTreeWidget, QTreeWidgetItem,
                               QTextEdit, QLabel, QScrollArea,
                               QWidget, QVBoxLayout, QToolBar, QPushButton,
                               QComboBox, QStatusBar, QMenu, QTabWidget,
                               QDialog, QDialogButtonBox, QFormLayout, QCheckBox,
                               QSlider, QLineEdit, QGridLayout, QSpinBox,
                               QHBoxLayout, QInputDialog, QDoubleSpinBox,
                               QMessageBox, QSizePolicy)

from app.tile_map import TileMapView
from app.overview_map import OverviewMap
from sim import geo, behavior, detect, engagement, scripting
from sim import infra, coastline, aircombat, catalog, protection
from sim.domains import target_domain, weapon_domains, domains_label
from sim import base as basemod
from app.base_ui import BaseUIMixin, UNIT_CAT_LABEL
from app.mission_ui import MissionUIMixin
from app.ops_ui import OpsUIMixin
from app.state_ui import StateUIMixin
from app.data_ui import DataUIMixin
from app.runtime_paths import (DATA, USER_ROOT, SAVE_DIR, CACHE_DIR, IS_FROZEN,
                               IS_ANDROID)
from app.online_ui import OnlineUIMixin
from app.update import GITHUB_URL
from app.update_ui import UpdateUIMixin
from app.version import (APP_ID, APP_NAME, APP_SUBTITLE, ASSISTANT, AUTHOR,
                         BILIBILI, BUILD_DATE, VERSION)

UNIT_SERVICE_LABEL = {
    "PLA Navy": "中国海军", "PLA Air Force": "中国空军",
    "PLA Army": "中国陆军", "PLA Rocket Force": "中国火箭军",
    "USN": "美国海军", "USAF": "美国空军", "USMC": "美国海军陆战队",
    "USA": "美国陆军", "USSF": "美国太空军",
    "Russian Navy": "俄罗斯海军", "Russian Aerospace Forces": "俄罗斯空天军",
    "Russian Ground Forces": "俄罗斯陆军",
    "Strategic Rocket Forces": "俄罗斯战略火箭军",
    "Russian Airborne Forces": "俄罗斯空降兵",
    "Joint Command": "联合指挥", "联合作战": "联合作战",
    "CN": "中国", "US": "美国", "RU": "俄罗斯",
}

ANIMATED_WEAPON_KINDS = {
    "aam", "asm", "sam", "asroc", "cruise_missile", "atgm", "rocket",
    "torpedo", "icbm", "irbm", "mrbm", "srbm", "slbm",
}

# 弹丸高度剖面（米）。简化值，供雷达地平线和 SAM 高度上限使用。
PROJECTILE_ALT_M = {
    "aam": 8000.0, "sam": 8000.0, "asm": 100.0, "asroc": 1000.0,
    "cruise_missile": 100.0, "atgm": 500.0, "rocket": 1000.0,
    "torpedo": 0.0, "srbm": 25000.0, "mrbm": 50000.0,
    "irbm": 80000.0, "icbm": 100000.0, "slbm": 100000.0,
    "bomb": 2000.0,
}

# CIWS 以“可拦截 burst 数”近似弹药；数据里的 count 是挂载数。
CIWS_BURSTS_PER_MOUNT = 5

CAT_LABEL = {
    "airbase": "机场", "naval_base": "海军基地", "radar_site": "雷达站",
    "sam_site": "防空阵地", "command_post": "指挥所",
    "missile_site": "导弹阵地", "depot": "仓库",
    "ground_base": "地面部队基地",
}


def _load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


class MainWindow(QMainWindow, BaseUIMixin, MissionUIMixin, OpsUIMixin,
                 StateUIMixin, DataUIMixin, OnlineUIMixin, UpdateUIMixin):
    def __init__(self):
        super().__init__()
        if IS_ANDROID:
            # 手机全屏时仍会被系统挖孔/安全区裁出左侧空隙；主窗口贴满屏幕。
            self.setAttribute(Qt.WA_ContentsMarginsRespectsSafeArea, False)
        self.setWindowTitle(f"{APP_NAME} v{VERSION} · 全球")
        self.resize(1500, 920)

        self.map_data = _load("maps/global.json")
        # 顶层 CN/US 数据 + data/russia/ 的 RU 数据，统一由 catalog 装配。
        self.units = catalog.all_units()
        self.bases = catalog.all_bases()
        self.stationing = catalog.all_stationing()
        self.weapons_by_id = {w["id"]: w for w in catalog.all_weapons()}
        self.sensors_by_id = {s["id"]: s for s in catalog.all_sensors()}
        self.datalinks = catalog.all_datalinks()
        self.datalinks_by_id = {d.get("id"): d for d in self.datalinks}
        self.ref_lat = 25.0
        self.ref_lon = 130.0
        self.selected_unit = None
        self.selected_base = None
        self.player_nation = "CN"
        self._player_side_action = None
        self._attack_attacker = None
        self._attack_target = None
        self._wp_unit = None
        self.placing_unit_type = None
        self.placing_nation = None
        self.placing_base_spec = None
        self.groups = []
        self._group_counter = 0
        self.ref_points = []
        self._adding_ref_point = None
        self.unit_logs = {}
        self.missions = []
        self._mission_draft = None
        self._mission_counter = 0
        self.save_path = None
        self.features = dict(self.DEFAULT_FEATURES)
        self.stats = {"shots": {}, "damage": {}, "misses": {},
                      "losses": [], "intercepts": {"launched": 0,
                                                   "success": 0,
                                                   "failure": 0}}
        self.contact_marks = {}
        self.contact_filter = {"friendly": True, "hostile": True, "unknown": True}
        self.projectiles = []
        self._projectile_counter = 0
        self._ad_cooldowns = {}
        self.op_areas = []
        self._op_area_counter = 0
        self._op_area_draft = None
        self._load_scenario()

        self.sim_seconds = 0.0
        self.running = False
        self.run_until = None
        self.speed = 1.0
        self.base_time = QDateTime(2026, 12, 15, 14, 0, 0)

        self.map_view = TileMapView(self.map_data, self.bases, self.deployed_units)
        self.map_view.sensors_by_id = self.sensors_by_id
        self.map_view.ref_points = self.ref_points
        self.map_view.weapons_by_id = self.weapons_by_id
        self.map_view.op_areas = self.op_areas
        self.map_view.missions = self.missions
        self.map_view.projectiles = self.projectiles
        central = QWidget()
        cl = QVBoxLayout(central)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)
        scene_title = QLabel("场景")
        scene_title.setStyleSheet(
            "QLabel{color:#8fb3d9;font-weight:bold;padding:2px 6px;"
            "background:#161b22;border-bottom:1px solid #2a313b;}")
        cl.addWidget(scene_title)
        cl.addWidget(self.map_view, 1)
        self.setCentralWidget(central)
        self.map_view.base_selected.connect(self._on_base_selected)
        self.map_view.base_activated.connect(self._show_base_window)
        self.map_view.unit_selected.connect(self._on_unit_selected)
        self.map_view.map_clicked.connect(self._on_map_clicked)

        self.overview = OverviewMap(self.map_data, self.bases, self.deployed_units)
        self.map_view.view_changed.connect(self._on_view_changed)
        self.overview.clicked.connect(self._on_overview_clicked)

        self._build_menus()
        self._build_orders_toolbar()
        self._build_window_toolbar()
        self._build_status_strip()
        self._build_left_dock()
        self._build_right_dock()
        self._build_log_dock()
        self._build_timebar()
        self.setStatusBar(QStatusBar())
        self.statusBar().showMessage(
            "左键：选择（不会自动攻击；选中敌方后点“攻击”分配武器） · "
            "右键：查看 · 双击基地：基地设施 · 滚轮缩放 · 拖动平移")

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(250)
        self._autosave_timer = QTimer(self)
        self._autosave_timer.timeout.connect(self._autosave)
        self._autosave_timer.start(60000)
        self._online_init()

        for key, slot in ((Qt.Key_Return, self._finish_waypoints),
                          (Qt.Key_Enter, self._finish_waypoints),
                          (Qt.Key_Escape, self._cancel_modes)):
            sc = QShortcut(QKeySequence(key), self)
            sc.activated.connect(slot)

        self._log("启动：默认载入完整编制")
        self._load_orbat()
        self._log(f"地图 {len(self.map_data.get('land', []))} 个多边形；"
                  f"基地 {len(self.bases)} 个；单位 {len(self.units)} 个")
        b = self.map_data.get("bounds", {})
        self._log(
            f"数据链 {len(self.datalinks)} 条；地图范围 "
            f"{b.get('west', -180):g}–{b.get('east', 180):g}E / "
            f"{b.get('south', -60):g}–{b.get('north', 80):g}N")
        self._fit_initial_window()

    def _load_scenario(self):
        import math
        scen = _load("scenarios/global.json")
        self.scenario = scen
        bases = {b["id"]: b for b in self.bases}
        units = {u["id"]: u for u in self.units}
        groups = {}
        for d in scen.get("deployments", []):
            for _ in range(int(d.get("count", 1) or 1)):
                groups.setdefault(d.get("base"), []).append(d)
        deployed = []
        for base_id, items in groups.items():
            base = bases.get(base_id)
            if not base:
                continue
            n = len(items)
            for i, d in enumerate(items):
                u = units.get(d.get("unit"))
                if not u:
                    continue
                lat, lon = basemod.place_around(base, i, n)
                inst = json.loads(json.dumps(u, ensure_ascii=False))
                inst["standby"] = (
                    inst.get("category", "") in basemod.AIR_CATS
                    or inst.get("category", "") in basemod.SHIP_CATS)
                if inst["standby"]:
                    inst["state"] = "standby"
                inst.pop("standby_on_arrival", None)
                inst.pop("rearm_on_arrival", None)
                inst["lat"] = round(lat, 4)
                inst["lon"] = round(lon, 4)
                inst["home_base"] = base_id
                inst["pos"] = list(geo.to_xy(inst["lat"], inst["lon"],
                                             self.ref_lat, self.ref_lon))
                perf = inst.get("performance", {})
                spd = (perf.get("cruise_speed_mps") or perf.get("max_speed_mps")
                       or (perf.get("max_speed_kmh", 20.0) / 3.6))
                try:
                    inst["speed_mps"] = float(spd)
                except (TypeError, ValueError):
                    inst["speed_mps"] = 20.0
                inst["heading_deg"] = 0.0
                cat = inst.get("category", "")
                ceil = inst.get("performance", {}).get("ceiling_m")
                if cat in ("fighter", "bomber", "aew", "ew", "transport",
                           "tanker", "trainer", "uav", "helicopter") and ceil:
                    inst["alt_m"] = round(float(ceil) * 0.5 / 100.0) * 100.0
                radar = 0.0
                for s in inst.get("sensors", []):
                    sd = self.sensors_by_id.get(s.get("sensor"))
                    if sd and sd.get("kind") == "radar":
                        radar = max(radar, float(sd.get("reference_range_m", 0.0)))
                inst["_radar_range_m"] = radar
                rings = []
                for s in inst.get("sensors", []):
                    sd = self.sensors_by_id.get(s.get("sensor"))
                    if sd:
                        ring = {
                            "name": sd.get("name", s.get("sensor")),
                            "kind": sd.get("kind"),
                            "range_m": float(sd.get("reference_range_m", 0.0)),
                        }
                        if ring["kind"] == "radar":
                            ring["horizon_m"] = detect.effective_radar_range_m(
                                ring["range_m"], detect.antenna_height_m(inst), 0.0)
                        rings.append(ring)
                inst["_sensor_rings"] = rings
                perf2 = inst.get("performance", {})
                inst["_range_m"] = float(perf2.get("range_m")
                                         or perf2.get("ferry_range_m") or 0.0)
                inst["fuel"] = 1.0
                wrange = 0.0
                for w in inst.get("weapons", []):
                    wd = self.weapons_by_id.get(w.get("weapon"))
                    if wd:
                        wrange = max(wrange, float(wd.get("range_max_m", 0.0)))
                inst["_weapon_range_m"] = wrange
                inst.setdefault("damage", 0.0)
                inst.setdefault("systems", 1.0)
                inst.setdefault("emcon", {"radar": "active", "sonar": "active",
                                          "oecm": "active"})
                inst.setdefault("emcon_inherit", False)
                inst.setdefault("wcs", {"air": "free", "surface": "free",
                                        "sub": "free", "land": "free"})
                inst.setdefault("roe", "free")
                inst.setdefault("wra", engagement.default_wra())
                inst.setdefault("script_rules", [])
                deployed.append(inst)
        for i, inst in enumerate(deployed):
            inst["uid"] = f"{inst.get('id')}#{i}"
        if hasattr(self, "deployed_units"):
            self.deployed_units[:] = deployed
        else:
            self.deployed_units = deployed
        self._apply_oob_base_firepower()
        self._ensure_base_targets()

    def _apply_oob_base_firepower(self):
        """按编制表给每个基地配置下属建制火力（地面编制单位）。"""
        if not getattr(self, "stationing", None):
            return
        unit_by_id = {u.get("id"): u for u in self.units}
        for b in self.bases:
            b["weapons"] = basemod.base_firepower_weapons(
                b.get("id"), self.stationing, unit_by_id)
            b["firepower_oob"] = True

    def _ensure_oob_base_firepower(self):
        """旧存档迁移：缺少编制火力标记的基地按编制重建武器。"""
        if not getattr(self, "stationing", None):
            return
        unit_by_id = {u.get("id"): u for u in self.units}
        for b in self.bases:
            if b.get("firepower_oob"):
                continue
            b["weapons"] = basemod.base_firepower_weapons(
                b.get("id"), self.stationing, unit_by_id)
            b["firepower_oob"] = True

    # ---------------- 基地下属目标 ----------------
    def _make_base_subtargets(self, base):
        specs = infra.target_specs(base)
        for idx, s in enumerate(base.get("sensors") or []):
            sd = self.sensors_by_id.get(s.get("sensor"))
            if not sd or sd.get("kind") != "radar":
                continue
            specs.append({
                "kind": "radar",
                "key": f"radar:{s.get('sensor')}:{idx}",
                "index": idx,
                "name": f"雷达 {sd.get('name', s.get('sensor'))}",
                "value": f"{float(sd.get('reference_range_m', 0.0)) / 1000:.0f} km",
                "sensor_id": s.get("sensor"),
                "sensor_index": idx,
            })
        count = len(specs)
        out = []
        base_name = base.get("name", base.get("id", ""))
        for i, spec in enumerate(specs):
            ang = 2.0 * math.pi * i / max(count, 1) - math.pi / 2.0
            radius = 0.26
            lat = round(float(base.get("lat", 0.0)) + radius * math.sin(ang), 4)
            lon = round(float(base.get("lon", 0.0))
                        + radius * math.cos(ang) / max(
                            math.cos(math.radians(float(base.get("lat", 0.0)))),
                            0.1), 4)
            kind = spec.get("kind", "facility")
            fkey = spec.get("key", "")
            tid = f"{base.get('id')}:{kind}:{fkey}"
            max_dp = infra.target_max_dp(spec)
            out.append({
                "id": tid, "base_id": base.get("id"),
                "nation": base.get("nation", ""),
                "name": f"{base_name} · {spec.get('name', '')}",
                "short_name": spec.get("name", ""),
                "kind": kind, "facility_key": fkey,
                "index": int(spec.get("index", 0) or 0),
                "value": spec.get("value", ""),
                "heading_deg": float(spec.get("heading_deg", 0.0) or 0.0),
                "lat": lat, "lon": lon,
                "pos": list(geo.to_xy(lat, lon, self.ref_lat, self.ref_lon)),
                "damage": 0.0, "dp": max_dp, "max_dp": max_dp,
                "systems": 1.0, "state": "operational",
                "category": "facility", "is_subtarget": True,
                "sensor_id": spec.get("sensor_id"),
                "sensor_index": spec.get("sensor_index"),
                "base_name": base_name,
            })
        for target in out:
            protection.ensure_protection(target)
        return out

    def _ensure_base_targets(self, base=None):
        targets = [base] if base is not None else self.bases
        for b in targets:
            b.setdefault("wcs", {"air": "free", "surface": "free",
                                 "sub": "free", "land": "free"})
            b.setdefault("roe", "free")
            b.setdefault("wra", engagement.default_wra())
            if "subtargets" not in b:
                b["subtargets"] = self._make_base_subtargets(b)
                continue
            existing = {t.get("id"): t for t in b.get("subtargets") or []}
            fresh = self._make_base_subtargets(b)
            for nt in fresh:
                if nt.get("id") not in existing:
                    b["subtargets"].append(nt)
                    existing[nt.get("id")] = nt
            for t in b.get("subtargets") or []:
                if "max_dp" not in t:
                    mp = infra.target_max_dp(t)
                    t["max_dp"] = mp
                    old_dmg = float(t.get("damage", 0.0) or 0.0)
                    t["dp"] = mp * max(0.0, 1.0 - old_dmg)
                elif "dp" not in t:
                    mp = float(t.get("max_dp", 0.0) or 0.0)
                    old_dmg = float(t.get("damage", 0.0) or 0.0)
                    t["dp"] = mp * max(0.0, 1.0 - old_dmg)

    # ---------------- 基地设施功能影响 ----------------
    def _base_target_dead(self, base, kind, key=None):
        if not base:
            return False
        for t in base.get("subtargets") or []:
            if t.get("kind") != kind:
                continue
            if key is not None and t.get("facility_key") != key:
                continue
            if t.get("state") in ("dead", "disabled"):
                return True
        return False

    def _base_radar_target_dead(self, base, sensor_id=None, index=None):
        if not base:
            return False
        for t in base.get("subtargets") or []:
            if t.get("kind") != "radar":
                continue
            if sensor_id is not None and t.get("sensor_id") != sensor_id:
                continue
            if index is not None and int(t.get("sensor_index", 0) or 0) != index:
                continue
            if t.get("state") in ("dead", "disabled"):
                return True
        return False

    def _base_air_ops_available(self, base):
        if not base:
            return True
        runways = [t for t in (base.get("subtargets") or [])
                   if t.get("kind") == "runway"]
        if not runways:
            return True
        return any(t.get("state") not in ("dead", "disabled") for t in runways)

    def _base_port_available(self, base):
        if not base:
            return True
        ports = [t for t in (base.get("subtargets") or [])
                 if t.get("kind") == "port"]
        if not ports:
            return True
        return any(t.get("state") not in ("dead", "disabled") for t in ports)

    def _base_launchers_available(self, base):
        return not self._base_target_dead(base, "facility", "launchers")

    def _base_facility_dead(self, base, key):
        return self._base_target_dead(base, "facility", key)

    # ---------------- UI 构建 ----------------
    def _build_menus(self):
        spec = {
            "文件": ["新建想定", "打开想定...", "保存想定", "另存为...",
                     "读取自动存档", "-", "主菜单...", "-", "退出"],
            "编辑": ["撤销", "重做", "-", "复制单位", "删除单位", "过滤器..."],
            "视图": ["地图图层", "影像：Esri World Imagery", "影像：Sentinel-2 cloudless",
                     "单位符号", "测距圈", "显示航线", "-", "全屏", "面板显示"],
            "模式": ["完整编制", "初始部署", "-", "自定义模式...", "快速战斗...",
                     "-", "玩家阵营", "-", "账号设置...", "房间..."],
            "想定": ["暂停/继续", "运行 15 秒", "运行 1 分钟", "运行 5 分钟", "运行 15 分钟",
                     "-", "想定特性...", "损失与消耗...",
                     "想定简报...", "-", "新建基地...", "想定参数"],
            "参考点": ["添加参考点...", "-", "删除全部参考点"],
            "单位": ["航线...", "速度/高度...", "手动攻击目标...", "巡逻...", "自动交战", "返航",
                     "-", "出动", "待命", "弹仓/装填...", "加油", "快速转向",
                     "选择新基地...", "坚守位置",
                     "-", "静默（EMCON）", "编队...", "驻扎基地...",
                     "交战规则（ROE）...", "控制脚本...", "-", "指派任务...", "取消任务"],
            "起飞/出港": [],
            "作战区域": ["绘制作战区域...", "调派单位至作战区域...",
                        "-", "删除作战区域..."],
            "任务": ["任务调度...", "新建任务..."],
            "传感器": ["主动传感器", "被动传感器", "全部开机", "全部关机"],
            "武器": ["开火管制", "武器分配", "弹药状态"],
            "接触": ["接触态势...", "-", "标记为敌方", "标记为友方",
                     "标记为不明", "接触过滤"],
            "工具": ["测距/方位", "通视（LOS）", "导出轨迹", "截图",
                     "-", "数据库浏览器..."],
            "窗口": ["传感器...", "武器/弹药...", "系统与损伤...", "EMCON...",
                     "条令...", "基地...", "编制表...", "-", "接触态势...",
                     "损失与消耗...", "数据库浏览器...", "想定简报...", "-",
                     "单位日志..."],
            "帮助": ["快捷键", "教程", "检查更新...", "关于"],
        }
        mb = self.menuBar()
        if IS_ANDROID:
            # Android 默认会改用不可见的原生菜单栏；强制使用窗口内菜单栏，
            # 否则触摸设备上无法打开文件/模式/想定等菜单。
            mb.setNativeMenuBar(False)
        for title, items in spec.items():
            m = mb.addMenu(title)
            if title == "起飞/出港":
                self._build_launch_menu(m)
                continue
            for it in items:
                if it == "-":
                    m.addSeparator()
                    continue
                act = QAction(it, self)
                if it == "新建想定":
                    act.triggered.connect(self._new_scenario)
                elif it == "打开想定...":
                    act.triggered.connect(self._open_scenario_dialog)
                elif it == "保存想定":
                    act.triggered.connect(self._save_scenario)
                elif it == "另存为...":
                    act.triggered.connect(self._save_scenario_as)
                elif it == "读取自动存档":
                    act.triggered.connect(self._load_autosave)
                elif it == "主菜单...":
                    act.triggered.connect(self._open_main_menu)
                elif it == "完整编制":
                    act.triggered.connect(self._open_load_orbat_dialog)
                elif it == "初始部署":
                    act.triggered.connect(self._new_scenario)
                elif it == "快速战斗...":
                    act.triggered.connect(self._open_quick_battle_dialog)
                elif it == "想定特性...":
                    act.triggered.connect(self._open_features_dialog)
                elif it == "退出":
                    act.triggered.connect(self._exit_app)
                elif it == "全屏":
                    act.triggered.connect(self._toggle_fullscreen)
                elif it == "影像：Esri World Imagery":
                    act.triggered.connect(lambda checked=False: self._set_source("esri"))
                elif it == "影像：Sentinel-2 cloudless":
                    act.triggered.connect(lambda checked=False: self._set_source("eox"))
                elif it == "地图图层":
                    act.triggered.connect(self._open_layer_dialog)
                elif it == "自定义模式...":
                    act.triggered.connect(self._open_custom_mode_dialog)
                elif it == "新建基地...":
                    act.triggered.connect(self._open_new_base_dialog)
                elif it == "载入完整编制...":
                    act.triggered.connect(self._open_load_orbat_dialog)
                elif it == "编制表...":
                    act.triggered.connect(self._open_orbat_window)
                elif it == "接触态势...":
                    act.triggered.connect(self._open_contact_status_window)
                elif it == "标记为敌方":
                    act.triggered.connect(
                        lambda checked=False: self._mark_contact("hostile"))
                elif it == "标记为友方":
                    act.triggered.connect(
                        lambda checked=False: self._mark_contact("friendly"))
                elif it == "标记为不明":
                    act.triggered.connect(
                        lambda checked=False: self._mark_contact("unknown"))
                elif it == "接触过滤":
                    act.triggered.connect(self._open_contact_filter_dialog)
                elif it == "损失与消耗...":
                    act.triggered.connect(self._open_losses_window)
                elif it == "想定简报...":
                    act.triggered.connect(self._open_briefing)
                elif it == "数据库浏览器...":
                    act.triggered.connect(self._open_database_viewer)
                elif it in ("攻击...", "手动攻击目标...", "武器分配"):
                    act.triggered.connect(self._open_weapon_allocation_dialog)
                elif it in ("弹药状态", "弹仓/装填..."):
                    act.triggered.connect(self._open_magazine_dialog)
                elif it == "出动":
                    act.triggered.connect(self._order_sortie)
                elif it == "绘制作战区域...":
                    act.triggered.connect(self._begin_op_area_draw)
                elif it == "调派单位至作战区域...":
                    act.triggered.connect(self._open_op_area_dispatch_dialog)
                elif it == "删除作战区域...":
                    act.triggered.connect(self._open_op_area_delete_dialog)
                elif it == "待命":
                    act.triggered.connect(self._order_standby)
                elif it == "加油":
                    act.triggered.connect(self._order_refuel)
                elif it == "快速转向":
                    act.triggered.connect(self._order_quick_turnaround)
                elif it == "选择新基地...":
                    act.triggered.connect(self._open_select_home_base_dialog)
                elif it == "坚守位置":
                    act.triggered.connect(self._order_hold_position)
                elif it == "添加参考点...":
                    act.triggered.connect(self._open_add_ref_point)
                elif it == "删除全部参考点":
                    act.triggered.connect(self._clear_ref_points)
                elif it == "控制脚本...":
                    act.triggered.connect(self._open_control_script_dialog)
                elif it == "编队...":
                    act.triggered.connect(self._open_group_dialog)
                elif it == "驻扎基地...":
                    act.triggered.connect(self._open_station_dialog)
                elif it == "基地...":
                    act.triggered.connect(self._open_base_window)
                elif it == "指派任务...":
                    act.triggered.connect(self._open_assign_mission_dialog)
                elif it == "取消任务":
                    act.triggered.connect(self._unassign_unit_mission)
                elif it == "任务调度...":
                    act.triggered.connect(self._open_mission_window)
                elif it == "新建任务...":
                    act.triggered.connect(self._open_new_mission_dialog)
                elif it == "传感器...":
                    act.triggered.connect(self._open_sensors_window)
                elif it == "武器/弹药...":
                    act.triggered.connect(self._open_weapons_window)
                elif it == "系统与损伤...":
                    act.triggered.connect(self._open_systems_window)
                elif it == "EMCON...":
                    act.triggered.connect(self._open_emcon_window)
                elif it == "条令...":
                    act.triggered.connect(self._open_doctrine_window)
                elif it == "单位日志...":
                    act.triggered.connect(self._open_unit_log_window)
                elif it == "检查更新...":
                    act.triggered.connect(self._manual_check_updates)
                elif it == "关于":
                    act.triggered.connect(self._open_about_dialog)
                elif it == "玩家阵营":
                    self._player_side_action = act
                    act.setText(f"玩家阵营：{self.player_nation}（切换）")
                    act.triggered.connect(self._toggle_player_nation)
                elif it == "账号设置...":
                    act.triggered.connect(
                        lambda checked=False: self._online_open_center(0))
                elif it == "房间...":
                    act.triggered.connect(
                        lambda checked=False: self._online_open_center(2))
                elif it == "面板显示":
                    act.triggered.connect(self._open_panel_display_dialog)
                else:
                    act.triggered.connect(lambda checked=False, t=f"{title}/{it}": self._menu_action(t))
                m.addAction(act)

    def _build_launch_menu(self, menu):
        """起飞/出港菜单按当前选定单位动态显示可执行项。"""
        self._launch_menu = menu
        self._launch_action = QAction("起飞/出港（选中单位）", self)
        self._launch_action.triggered.connect(self._launch_selected_unit)
        self._launch_air_list_action = QAction("选择起飞的空中载具...", self)
        self._launch_air_list_action.triggered.connect(
            lambda checked=False: self._open_launch_dialog(
                "air", self._launch_base_filter_id()))
        self._launch_ship_list_action = QAction("选择出港的舰艇...", self)
        self._launch_ship_list_action.triggered.connect(
            lambda checked=False: self._open_launch_dialog(
                "ship", self._launch_base_filter_id()))
        menu.addAction(self._launch_action)
        menu.addAction(self._launch_air_list_action)
        menu.addAction(self._launch_ship_list_action)
        menu.aboutToShow.connect(self._refresh_launch_menu)
        self._refresh_launch_menu()

    def _launch_base_filter_id(self):
        base = getattr(self, "selected_base", None)
        if getattr(self, "selected_unit", None) is None and base is not None:
            return base.get("id")
        return None

    def _refresh_launch_menu(self):
        menu = getattr(self, "_launch_menu", None)
        if menu is None:
            return
        selected = self._launch_action
        air_list = self._launch_air_list_action
        ship_list = self._launch_ship_list_action

        def show_lists(show_air, show_ship):
            selected.setVisible(False)
            air_list.setVisible(bool(show_air))
            ship_list.setVisible(bool(show_ship))
            menu.setEnabled(True)

        u = getattr(self, "selected_unit", None)
        if u is None:
            # 未选中单位(含选中基地)时，保留批量选择入口，避免菜单变灰无法点击。
            show_lists(True, True)
            return
        cat = u.get("category")
        can = False
        text = ""
        if cat in basemod.AIR_CATS:
            base = (self._base_by_id(u.get("home_base"))
                    if hasattr(self, "_base_by_id") else None)
            can = (bool(u.get("standby"))
                   and u.get("state") not in ("dead", "disabled")
                   and (base is None or self._base_air_ops_available(base)))
            text = "起飞（选中单位）"
        elif cat in basemod.SHIP_CATS:
            base = (self._base_by_id(u.get("home_base"))
                    if hasattr(self, "_base_by_id") else None)
            can = (bool(u.get("standby"))
                   and u.get("state") not in ("dead", "disabled")
                   and (base is None or self._base_port_available(base)))
            text = "出港（选中单位）"
        if can:
            selected.setText(text)
            selected.setVisible(True)
            air_list.setVisible(False)
            ship_list.setVisible(False)
            menu.setEnabled(True)
        elif cat in basemod.AIR_CATS:
            show_lists(True, False)
        elif cat in basemod.SHIP_CATS:
            show_lists(False, True)
        else:
            show_lists(True, True)

    def _toggle_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def showEvent(self, event):
        super().showEvent(event)
        if not getattr(self, "_initial_dock_layout_done", False):
            self._initial_dock_layout_done = True
            QTimer.singleShot(0, self._apply_initial_dock_sizes)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if getattr(self, "_initial_dock_layout_done", False):
            self._schedule_dock_sizes()

    def _schedule_dock_sizes(self):
        if getattr(self, "_dock_size_timer", None) is None:
            self._dock_size_timer = QTimer(self)
            self._dock_size_timer.setSingleShot(True)
            self._dock_size_timer.timeout.connect(self._apply_initial_dock_sizes)
        self._dock_size_timer.start(60)

    def _fit_initial_window(self):
        """按当前屏幕可用区域限制初始窗口，避免小屏/特殊比例溢出。"""
        screen = self.screen() or QGuiApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            margin = 0 if IS_ANDROID else 24
            w = min(1500, max(320, avail.width() - margin * 2))
            h = min(920, max(240, avail.height() - margin * 2))
            # 先按目标尺寸收起面板，再 resize，避免窗口被旧的最小高度卡住。
            self._configure_responsive_docks(w, h)
            self.resize(w, h)
            if not IS_ANDROID:
                self.move(avail.x() + max(0, (avail.width() - w) // 2),
                          avail.y() + max(0, (avail.height() - h) // 2))
        else:
            self._configure_responsive_docks()

    def _configure_responsive_docks(self, width=None, height=None):
        """窄屏/矮屏启动时自动收起次要面板，地图优先。"""
        w = self.width() if width is None else width
        h = self.height() if height is None else height
        if getattr(self, "left_dock", None) is not None:
            self.left_dock.setVisible(w >= 620 and h >= 480)
        if getattr(self, "right_dock", None) is not None:
            # 手机短屏仍保留单位侧栏；桌面窗口过矮时才收起。
            self.right_dock.setVisible(w >= 620 and (h >= 480 or IS_ANDROID))
        if getattr(self, "log_dock", None) is not None:
            self.log_dock.setVisible(h >= 560)
        if getattr(self, "status_strip", None) is not None:
            # 顶部状态条文字很长，窄屏会锁死主窗口最小宽度；手机短屏也隐藏，给快捷指令栏留位置。
            self.status_strip.setVisible(w >= 800 and h >= 520)
        if getattr(self, "quick_tools", None) is not None:
            show_quick = h < 520
            for action in (getattr(self, "quick_action", None),
                           getattr(self, "quick_spacer_action", None)):
                if action is not None:
                    action.setVisible(show_quick)
            self.quick_tools.setVisible(show_quick)
            self.quick_spacer.setVisible(show_quick)
            # 短屏给高频入口腾位置；暂停/继续和时间压缩仍保留。
            for action in getattr(self, "run_button_actions", []):
                action.setVisible(not show_quick)
            for button in getattr(self, "run_buttons", []):
                button.setVisible(not show_quick)

    def _apply_initial_dock_sizes(self):
        w = max(self.width(), 1)
        h = max(self.height(), 1)
        docks, sizes = [], []
        if (getattr(self, "left_dock", None) is not None
                and self.left_dock.isVisible()):
            docks.append(self.left_dock)
            sizes.append(max(200, min(360, int(w * 0.24))))
        if (getattr(self, "right_dock", None) is not None
                and self.right_dock.isVisible()):
            docks.append(self.right_dock)
            sizes.append(max(220, min(320, int(w * 0.21))))
        if docks:
            self.resizeDocks(docks, sizes, Qt.Horizontal)
        if (getattr(self, "log_dock", None) is not None
                and self.log_dock.isVisible()):
            self.resizeDocks(
                [self.log_dock],
                [max(80, min(160, int(h * 0.18)))],
                Qt.Vertical)

    def _open_panel_display_dialog(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("面板显示")
        dlg.resize(380, 220)
        lay = QVBoxLayout(dlg)
        note = QLabel(
            "窄屏启动时会自动收起部分面板；可在这里随时恢复。\n"
            "收起后地图会占用更多空间。")
        note.setWordWrap(True)
        lay.addWidget(note)
        checks = {}
        for key, label in (("left", "全景 / 其他（左侧）"),
                           ("right", "单位（右侧）"),
                           ("log", "信息 / 日志（底部）"),
                           ("status", "顶部状态条")):
            dock = {"left": getattr(self, "left_dock", None),
                    "right": getattr(self, "right_dock", None),
                    "log": getattr(self, "log_dock", None),
                    "status": getattr(self, "status_strip", None)}[key]
            cb = QCheckBox(label)
            cb.setChecked(bool(dock is not None and dock.isVisible()))
            cb.setEnabled(dock is not None)
            lay.addWidget(cb)
            checks[key] = (cb, dock)
        lay.addStretch(1)
        buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("应用")
        buttons.button(QDialogButtonBox.Cancel).setText("取消")
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        lay.addWidget(buttons)
        if dlg.exec() == QDialog.Accepted:
            for cb, dock in checks.values():
                if dock is not None:
                    dock.setVisible(cb.isChecked())
            QTimer.singleShot(0, self._apply_initial_dock_sizes)

    def _set_source(self, key: str):
        self.map_view.set_source(key)
        self._log(f"地图影像：{key}")

    def _open_layer_dialog(self):
        mv = self.map_view
        dlg = QDialog(self)
        dlg.setWindowTitle("地图图层")
        form = QFormLayout(dlg)

        base_combo = QComboBox()
        for name, key in (("卫星影像 (Esri)", "esri"), ("Sentinel-2 cloudless", "eox")):
            base_combo.addItem(name, key)
        for i in range(base_combo.count()):
            if base_combo.itemData(i) == mv.source_key:
                base_combo.setCurrentIndex(i)
                break
        form.addRow("底图", base_combo)

        cb_relief = QCheckBox("地形起伏 (Esri Shaded Relief)")
        cb_relief.setChecked("relief" in mv.overlay_keys)
        cb_ocean = QCheckBox("水深 (Esri Ocean Base)")
        cb_ocean.setChecked("ocean" in mv.overlay_keys)
        cb_roads = QCheckBox("路网 (Esri Transportation)")
        cb_roads.setChecked("roads" in mv.overlay_keys)
        cb_labels = QCheckBox("地名 (Esri Boundaries & Places)")
        cb_labels.setChecked("labels" in mv.overlay_keys)
        form.addRow("叠加层", cb_relief)
        form.addRow("", cb_ocean)
        form.addRow("", cb_roads)
        form.addRow("", cb_labels)

        slider = QSlider(Qt.Horizontal)
        slider.setRange(0, 100)
        slider.setValue(int(mv.layer_opacity.get("relief", 0.55) * 100))
        form.addRow("地形/水深 透明度", slider)

        slider_dim = QSlider(Qt.Horizontal)
        slider_dim.setRange(0, 100)
        slider_dim.setValue(int(mv.layer_dim.get("relief", 0.35) * 100))
        form.addRow("地形/水深 压暗", slider_dim)

        cb_grid = QCheckBox("经纬网")
        cb_grid.setChecked(mv.show_grid)
        cb_bases = QCheckBox("基地")
        cb_bases.setChecked(mv.show_bases)
        cb_units = QCheckBox("单位")
        cb_units.setChecked(mv.show_units)
        cb_radar = QCheckBox("雷达范围")
        cb_radar.setChecked(getattr(mv, "show_radar", True))
        form.addRow("矢量", cb_grid)
        form.addRow("", cb_bases)
        form.addRow("", cb_units)
        form.addRow("", cb_radar)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        form.addRow(buttons)

        if dlg.exec() == QDialog.Accepted:
            mv.set_source(base_combo.currentData())
            ov = set()
            for cb, key in ((cb_relief, "relief"), (cb_ocean, "ocean"),
                            (cb_roads, "roads"), (cb_labels, "labels")):
                if cb.isChecked():
                    ov.add(key)
            mv.set_overlays(ov)
            op = slider.value() / 100.0
            mv.layer_opacity["relief"] = op
            mv.layer_opacity["ocean"] = op
            dim = slider_dim.value() / 100.0
            mv.layer_dim["relief"] = dim
            mv.layer_dim["ocean"] = dim * 0.4
            mv.show_grid = cb_grid.isChecked()
            mv.show_bases = cb_bases.isChecked()
            mv.show_units = cb_units.isChecked()
            mv.show_radar = cb_radar.isChecked()
            mv.update()
            self._log(f"图层：底图 {base_combo.currentData()}，叠加 {sorted(ov)}，"
                      f"地形透明度 {op:.2f}")

    def _build_orders_toolbar(self):
        tb = QToolBar("快捷指令")
        tb.setMovable(False)
        tb.setFloatable(False)
        tb.setObjectName("orders")
        self.addToolBar(Qt.TopToolBarArea, tb)

        orders = [
            ("航线", "#2f5f8a"), ("攻击", "#8a3b3b"), ("巡逻", "#2f6b46"),
            ("自动交战", "#8a3b3b"), ("返航", "#6b5a2f"), ("静默", "#4b5563"),
            ("速度/高度", "#3d4a5c"), ("编队", "#3d4a5c"), ("ROE", "#5a3d6b"),
        ]
        for text, color in orders:
            b = QPushButton(text)
            b.setFixedHeight(24)
            b.setStyleSheet(
                f"QPushButton {{ background-color: {color}; color: #e8eef5;"
                f" border: 1px solid rgba(255,255,255,0.12); padding: 2px 10px; }}"
                f"QPushButton:hover {{ background-color: {color}; border-color: #9fc4e8; }}")
            b.clicked.connect(lambda checked=False, t=text: self._order(t))
            tb.addWidget(b)
        tb.addSeparator()
        self.count_label = QLabel(f" 单位 {len(self.units)} · 基地 {len(self.bases)}")
        self.count_label.setStyleSheet("color: #7d8894;")
        tb.addWidget(self.count_label)

    @staticmethod
    def _section_label(text: str) -> QLabel:
        lab = QLabel(text)
        lab.setStyleSheet("QLabel{color:#8fb3d9;font-weight:bold;padding:2px 4px;"
                          "background:#161b22;border-bottom:1px solid #2a313b;}")
        return lab

    def _build_left_dock(self):
        dock = QDockWidget("全景 / 其他", self)
        dock.setObjectName("bases")
        wrap = QWidget()
        lay = QVBoxLayout(wrap)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setSpacing(4)

        lay.addWidget(self._section_label("全景"))
        lay.addWidget(self.overview)

        lay.addWidget(self._section_label("其他"))
        tabs = QTabWidget()
        tabs.setDocumentMode(True)

        self.unit_list = QTreeWidget()
        self.unit_list.setHeaderLabels(["单位", "所属"])
        self.unit_list.setFont(QFont("Microsoft YaHei UI", 9))
        self.unit_list.setRootIsDecorated(True)
        self.unit_list.setIndentation(14)
        self.unit_list.setUniformRowHeights(True)
        self.unit_list.setColumnWidth(0, 180)
        self.unit_list.header().setStretchLastSection(True)
        self._unit_tree_expanded = set()
        self.unit_list.setToolTip(
            "左键点击单位 = 选择/查看（不会自动攻击）。"
            " 未起飞的空中载具和未出港的舰艇不在此列出，请在基地窗口查看/出动/出港。")
        self.unit_list.itemClicked.connect(self._on_unit_clicked)
        self.unit_list.itemExpanded.connect(self._on_unit_tree_expanded)
        self.unit_list.itemCollapsed.connect(self._on_unit_tree_collapsed)
        self._rebuild_unit_tree()

        self.base_list = QListWidget()
        self.base_list.setFont(QFont("Microsoft YaHei UI", 9))
        self.base_list.itemClicked.connect(self._on_list_clicked)
        self._refresh_base_list()

        self.group_list = QListWidget()
        self.group_list.setFont(QFont("Microsoft YaHei UI", 9))
        self.group_list.itemClicked.connect(self._on_group_clicked)

        self.ref_list = QListWidget()
        self.ref_list.setFont(QFont("Microsoft YaHei UI", 9))
        self.ref_list.itemClicked.connect(self._on_ref_clicked)

        self.left_tabs = tabs
        tabs.addTab(self.unit_list, f"单位 {self._visible_unit_count()}")
        tabs.addTab(self.base_list, f"基地 {len(self.bases)}")
        tabs.addTab(self.group_list, "群组")
        tabs.addTab(self.ref_list, "参考点")
        lay.addWidget(tabs, 1)

        dock.setWidget(wrap)
        dock.setMinimumWidth(200)
        self.left_dock = dock
        self.addDockWidget(Qt.LeftDockWidgetArea, dock)

    def _build_right_dock(self):
        dock = QDockWidget("单位", self)
        dock.setObjectName("info")
        wrap = QWidget()
        lay = QVBoxLayout(wrap)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setSpacing(4)

        # ---- GROUP（编队）----
        self.group_header = self._section_label("GROUP · 群组")
        self.group_header.setVisible(False)
        lay.addWidget(self.group_header)
        self.group_widget = QWidget()
        gl = QVBoxLayout(self.group_widget)
        gl.setContentsMargins(6, 2, 6, 2)
        gl.setSpacing(2)
        self.group_label = QLabel("—")
        self.group_label.setWordWrap(True)
        self.group_label.setTextFormat(Qt.RichText)
        gl.addWidget(self.group_label)
        form_row = QHBoxLayout()
        form_row.addWidget(QLabel("队形"))
        self.group_formation_combo = QComboBox()
        for text, val in (("纵队", "line_astern"), ("横队", "line_abreast"),
                          ("菱形", "diamond")):
            self.group_formation_combo.addItem(text, val)
        self.group_formation_combo.currentIndexChanged.connect(
            lambda _idx: self._on_group_formation_changed())
        form_row.addWidget(self.group_formation_combo)
        form_row.addStretch(1)
        gl.addLayout(form_row)
        thr_row = QHBoxLayout()
        thr_row.addWidget(QLabel("Throttle"))
        self.group_throttle_buttons = []
        for text, frac in (("停车", 0.0), ("慢速", 0.3), ("巡航", 0.55),
                           ("全速", 0.8), ("极速", 1.0)):
            b = QPushButton(text)
            b.setFixedHeight(22)
            b.clicked.connect(lambda checked=False, f=frac: self._apply_group_throttle(f))
            thr_row.addWidget(b)
            self.group_throttle_buttons.append(b)
        gl.addLayout(thr_row)
        self.group_weapons_label = QLabel("")
        self.group_weapons_label.setWordWrap(True)
        self.group_weapons_label.setTextFormat(Qt.RichText)
        gl.addWidget(self.group_weapons_label)
        self.group_fuel_label = QLabel("")
        self.group_fuel_label.setWordWrap(True)
        self.group_fuel_label.setTextFormat(Qt.RichText)
        gl.addWidget(self.group_fuel_label)
        geg = QGridLayout()
        self.group_emcon_combos = {}
        for row, (key, label) in enumerate((("radar", "雷达"), ("sonar", "声呐"),
                                            ("oecm", "OECM"))):
            geg.addWidget(QLabel(label), row, 0)
            cb = QComboBox()
            cb.addItem("主动", "active")
            cb.addItem("被动", "passive")
            cb.currentIndexChanged.connect(
                lambda _idx, k=key: self._on_group_emcon_changed(k))
            self.group_emcon_combos[key] = cb
            geg.addWidget(cb, row, 1)
        gl.addLayout(geg)
        self.group_emcon_inherit = QCheckBox("继承自上级")
        self.group_emcon_inherit.toggled.connect(self._on_group_emcon_inherit)
        gl.addWidget(self.group_emcon_inherit)
        self.group_widget.setVisible(False)
        lay.addWidget(self.group_widget)

        # ---- UNIT STATUS ----
        lay.addWidget(self._section_label("UNIT STATUS · 单位状态"))
        box = QWidget()
        bl = QVBoxLayout(box)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(0)
        self.info_label = QLabel("未选中单位")
        self.info_label.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.info_label.setWordWrap(True)
        self.info_label.setMargin(8)
        self.info_label.setTextFormat(Qt.RichText)
        self.status_label = QLabel("")
        self.status_label.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.status_label.setWordWrap(True)
        self.status_label.setMargin(8)
        self.status_label.setTextFormat(Qt.RichText)
        bl.addWidget(self.info_label)
        bl.addWidget(self.status_label)
        lay.addWidget(box)

        # ---- UNIT WEAPONS ----
        lay.addWidget(self._section_label("UNIT WEAPONS · 单位武器"))
        self.weapons_status_label = QLabel("—")
        self.weapons_status_label.setWordWrap(True)
        self.weapons_status_label.setTextFormat(Qt.RichText)
        self.weapons_status_label.setStyleSheet("padding: 2px 6px;")
        lay.addWidget(self.weapons_status_label)

        # ---- UNIT FUEL ----
        lay.addWidget(self._section_label("UNIT FUEL · 燃油"))
        self.fuel_label = QLabel("—")
        self.fuel_label.setWordWrap(True)
        self.fuel_label.setTextFormat(Qt.RichText)
        self.fuel_label.setStyleSheet("padding: 2px 6px;")
        lay.addWidget(self.fuel_label)

        # ---- UNIT EMCON ----
        lay.addWidget(self._section_label("UNIT EMCON · 电磁管控"))
        emcon_w = QWidget()
        eg = QGridLayout(emcon_w)
        eg.setContentsMargins(6, 2, 6, 2)
        eg.setHorizontalSpacing(6)
        eg.setVerticalSpacing(2)
        self.emcon_combos = {}
        for row, (key, label) in enumerate((
                ("radar", "雷达"), ("sonar", "声呐"), ("oecm", "OECM"))):
            eg.addWidget(QLabel(label), row, 0)
            cb = QComboBox()
            cb.addItem("主动", "active")
            cb.addItem("被动", "passive")
            cb.currentIndexChanged.connect(
                lambda _idx, k=key: self._on_emcon_changed(k))
            self.emcon_combos[key] = cb
            eg.addWidget(cb, row, 1)
        self.emcon_inherit = QCheckBox("继承自上级")
        self.emcon_inherit.toggled.connect(self._on_emcon_inherit)
        eg.addWidget(self.emcon_inherit, 3, 0, 1, 2)
        lay.addWidget(emcon_w)

        # ---- DOCTRINE ----
        lay.addWidget(self._section_label("DOCTRINE · 条令"))
        doc_w = QWidget()
        dg = QGridLayout(doc_w)
        dg.setContentsMargins(6, 2, 6, 2)
        dg.setHorizontalSpacing(6)
        dg.setVerticalSpacing(2)
        self.wcs_combos = {}
        wcs_label = {"air": "对空 WCS", "surface": "对海 WCS",
                     "sub": "对潜 WCS", "land": "对陆 WCS"}
        for row, key in enumerate(("air", "surface", "sub", "land")):
            dg.addWidget(QLabel(wcs_label[key]), row, 0)
            cb = QComboBox()
            for text, val in (("自由", "free"), ("严格", "tight"), ("禁止", "hold")):
                cb.addItem(text, val)
            cb.currentIndexChanged.connect(
                lambda _idx, k=key: self._on_wcs_changed(k))
            self.wcs_combos[key] = cb
            dg.addWidget(cb, row, 1)
        dg.addWidget(QLabel("开火规则 ROE"), 4, 0)
        self.roe_combo = QComboBox()
        for text, val in (("自由", "free"), ("严格", "tight"), ("禁止", "hold")):
            self.roe_combo.addItem(text, val)
        self.roe_combo.currentIndexChanged.connect(self._on_roe_changed)
        dg.addWidget(self.roe_combo, 4, 1)
        lay.addWidget(doc_w)

        # ---- CONTACT STATUS ----
        lay.addWidget(self._section_label("CONTACT STATUS · 接触态势"))
        self.contact_label = QLabel("—")
        self.contact_label.setWordWrap(True)
        self.contact_label.setTextFormat(Qt.RichText)
        self.contact_label.setStyleSheet("padding: 2px 6px;")
        lay.addWidget(self.contact_label)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(wrap)
        self.right_scroll = scroll
        dock.setWidget(scroll)
        self.addDockWidget(Qt.RightDockWidgetArea, dock)
        dock.setMinimumWidth(220)
        self.right_dock = dock

    def _build_log_dock(self):
        dock = QDockWidget("信息 · Message Log", self)
        dock.setObjectName("log")
        self.log_view = QTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setFont(QFont("Consolas", 9))
        dock.setWidget(self.log_view)
        self.addDockWidget(Qt.BottomDockWidgetArea, dock)
        dock.setMaximumHeight(160)
        self.log_dock = dock

    def _build_window_toolbar(self):
        bar = QToolBar("二级窗口", self)
        bar.setObjectName("windowbar")
        bar.setMovable(False)
        bar.setFloatable(False)
        for text, fn in (("传感器", self._open_sensors_window),
                         ("武器", self._open_weapons_window),
                         ("系统", self._open_systems_window),
                         ("EMCON", self._open_emcon_window),
                         ("条令", self._open_doctrine_window),
                         ("基地", self._open_base_window),
                         ("接触", self._open_contact_status_window),
                         ("数据库", self._open_database_viewer),
                         ("损失", self._open_losses_window),
                         ("简报", self._open_briefing),
                         ("日志", self._open_unit_log_window)):
            b = QPushButton(text)
            b.setFixedHeight(24)
            b.setStyleSheet("QPushButton { padding: 2px 6px; }")
            b.clicked.connect(lambda checked=False, f=fn: f())
            bar.addWidget(b)
        self.addToolBar(bar)

    def _build_status_strip(self):
        bar = QToolBar("状态条", self)
        bar.setObjectName("statusstrip")
        bar.setMovable(False)
        bar.setFloatable(False)
        self.top_status_label = QLabel("")
        self.top_status_label.setStyleSheet(
            "color:#9aa7b4;font-size:9pt;padding:2px 8px;")
        bar.addWidget(self.top_status_label)
        self.status_strip = bar
        self.addToolBar(bar)

    def _update_status_strip(self):
        dt = self.base_time.addSecs(int(self.sim_seconds))
        try:
            west, east, south, north = self.map_view.visible_bounds()
            span = geo.haversine_m((south + north) / 2.0, west,
                                   (south + north) / 2.0, east)
            span_text = f"视野 {span / 1000:.0f} km"
        except Exception:
            span_text = ""
        self.top_status_label.setText(
            f"时间 {dt.toString('yyyy-MM-dd HH:mm:ss')}    "
            f"想定 {self.scenario.get('name', '')}    "
            f"玩家 {getattr(self, 'player_nation', 'CN')}    "
            f"单位 {self._visible_unit_count()} · 基地 {len(self.bases)}    {span_text}")

    def _build_timebar(self):
        tb = QToolBar("时间")
        tb.setMovable(False)
        tb.setObjectName("timebar")
        self.addToolBar(Qt.BottomToolBarArea, tb)

        self.time_label = QLabel("时间 2026-12-15 14:00:00")
        self.time_label.setStyleSheet("color: #c7d0da; padding: 0 8px;")
        tb.addWidget(self.time_label)

        self.btn_run = QPushButton("▶")
        self.btn_run.setFixedWidth(34)
        self.btn_run.clicked.connect(self._toggle_run)
        tb.addWidget(self.btn_run)

        self.run_buttons = []
        self.run_button_actions = []
        for label, secs in (("15s", 15), ("1m", 60), ("5m", 300), ("15m", 900)):
            b = QPushButton(label)
            b.clicked.connect(lambda checked=False, s=secs: self._run_for(s))
            self.run_buttons.append(b)
            self.run_button_actions.append(tb.addWidget(b))

        tb.addSeparator()
        combo = QComboBox()
        combo.addItems(["×1", "×5", "×10", "×30", "×300"])
        combo.currentTextChanged.connect(self._set_speed)
        self.speed_combo = combo
        tb.addWidget(QLabel(" 时间压缩 "))
        tb.addWidget(combo)

        # 手机短屏：高频入口放在时间压缩右侧，避免顶部工具栏溢出后找不到。
        self.quick_spacer = QWidget()
        self.quick_spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.quick_spacer_action = tb.addWidget(self.quick_spacer)
        self.quick_tools = QWidget()
        quick_lay = QHBoxLayout(self.quick_tools)
        quick_lay.setContentsMargins(0, 0, 0, 0)
        quick_lay.setSpacing(3)
        quick_specs = (
            ("攻击", lambda: self._order("攻击"), "#8a3b3b"),
            ("自动交战", lambda: self._order("自动交战"), "#8a3b3b"),
            ("基地", self._open_base_window, None),
            ("传感器", self._open_sensors_window, None),
            ("武器", self._open_weapons_window, None),
            ("条令", self._open_doctrine_window, None),
            ("接触", self._open_contact_status_window, None),
        )
        for text, callback, color in quick_specs:
            b = QPushButton(text)
            b.setFixedHeight(24)
            if color:
                b.setStyleSheet(
                    f"QPushButton {{ background-color: {color}; color: #e8eef5;"
                    f" border: 1px solid rgba(255,255,255,0.12); padding: 2px 6px; }}"
                    f"QPushButton:hover {{ background-color: {color}; border-color: #9fc4e8; }}")
            else:
                b.setStyleSheet("QPushButton { padding: 2px 6px; }")
            b.clicked.connect(lambda checked=False, f=callback: f())
            quick_lay.addWidget(b)
        self.quick_tools.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Preferred)
        self.quick_action = tb.addWidget(self.quick_tools)

    # ---------------- 交互 ----------------
    def _on_list_clicked(self, item):
        base = item.data(Qt.UserRole)
        if base:
            self.map_view.select_base(base)
            self.map_view.center_on(base)
            self._on_base_selected(base)

    def _target_is_hostile(self, viewer, target):
        if viewer is None or target is None:
            return False
        tid = target.get("uid") or target.get("id")
        mark = getattr(self, "contact_marks", {}).get(tid)
        if mark == "hostile":
            return True
        if mark in ("friendly", "unknown"):
            return False
        return target.get("nation") != viewer.get("nation")

    def _quick_strike(self, viewer, target):
        """用当前单位所有匹配目标的未分配武器，生成对同一目标的攻击指令。"""
        if viewer is None or target is None or viewer is target:
            return False
        if not self._online_can_control(viewer):
            return False
        if viewer.get("state") in ("dead", "disabled"):
            return False
        if target.get("state") in ("dead", "disabled"):
            return False
        if target.get("standby"):
            self._log(
                f"全部武器打击：{target.get('name')} 处于"
                f"{basemod.standby_label(target) or '待命'}状态，"
                f"当前不能作为打击目标",
                units=[viewer, target])
            return False
        if not self._target_is_hostile(viewer, target):
            return False
        is_base = (target.get("uid") is None
                   and ("capacity" in target
                        or bool(target.get("is_subtarget"))))
        tdom = target_domain(target, is_base)
        tset = {tdom} if tdom else set()
        picks = []
        for w in viewer.get("weapons", []):
            wid = w.get("weapon")
            if not wid:
                continue
            wd = self.weapons_by_id.get(wid)
            if not wd:
                continue
            avail = self._weapon_available_for(viewer, wid)
            if avail <= 0:
                continue
            wdom = weapon_domains(wid, wd)
            if tset and wdom and not (tset & wdom):
                continue
            picks.append((wid, avail))
        if not picks:
            self._log(
                f"全部武器打击：{viewer.get('name')} 没有可用于 "
                f"{target.get('name')} 的剩余武器",
                units=[viewer, target])
            return False
        if viewer.get("category") not in (basemod.AIR_CATS
                                           | basemod.SHIP_CATS):
            d0 = geo.haversine_m(
                float(viewer.get("lat", 0.0)), float(viewer.get("lon", 0.0)),
                float(target.get("lat", 0.0)), float(target.get("lon", 0.0)))
            near_picks = []
            for wid, avail in picks:
                wd = self.weapons_by_id.get(wid, {})
                if d0 <= float(wd.get("range_max_m", 0.0)):
                    near_picks.append((wid, avail))
            if not near_picks:
                self._log(
                    f"全部武器打击：{target.get('name')} 距离 "
                    f"{d0 / 1000.0:.0f} km，超出 "
                    f"{viewer.get('name')} 可用武器射程；"
                    f"地面单位不自动接近，请先机动进入射程",
                    units=[viewer, target])
                return False
            picks = near_picks
        sc = viewer.get("script") or {"orders": [], "index": 0}
        orders = sc.get("orders", [])
        idx = int(sc.get("index", 0) or 0)
        if idx < 0 or idx > len(orders):
            idx = len(orders)
        if viewer.get("standby"):
            base = self._base_by_id(viewer.get("home_base"))
            if base is not None:
                if (viewer.get("category") in basemod.AIR_CATS
                        and not self._base_air_ops_available(base)):
                    self._log(f"{viewer.get('name')}：{base.get('name')} 跑道已毁，"
                              f"无法起飞", units=[viewer])
                    return False
                if (viewer.get("category") in basemod.SHIP_CATS
                        and not self._base_port_available(base)):
                    self._log(f"{viewer.get('name')}：{base.get('name')} 港口已毁，"
                              f"无法出港", units=[viewer])
                    return False
        new_orders = []
        target_id = target.get("uid") or target.get("id")
        for wid, avail in picks:
            new_orders.append({
                "mode": "attack", "weapon": wid, "target": target_id,
                "count": int(avail), "cooldown_s": 5.0,
                "speed_mps": self._default_speed(viewer),
            })
        orders[idx:idx] = new_orders
        sc["orders"] = orders
        sc["index"] = idx
        viewer["script"] = sc
        if viewer.get("standby"):
            if (viewer.get("category") in basemod.SHIP_CATS
                    and hasattr(self, "_sail_unit")):
                self._sail_unit(viewer)
            else:
                viewer["standby"] = False
                if hasattr(self, "_refresh_unit_list_marker"):
                    self._refresh_unit_list_marker(viewer)
        viewer["state"] = "engage"
        parts = []
        for wid, avail in picks:
            wd = self.weapons_by_id.get(wid, {})
            parts.append(f"{wd.get('name', wid)}×{avail}")
        self._log(
            f"全部武器打击：{viewer.get('name')} → {target.get('name')}："
            + "、".join(parts),
            units=[viewer, target])
        self._refresh_info()
        self._sync_route()
        self.map_view.update()
        return True

    def _on_unit_clicked(self, item):
        u = item.data(0, Qt.UserRole)
        if not isinstance(u, dict):
            return
        self.map_view.select_unit(u)
        self.map_view.center_on(u)
        self._on_unit_selected(u)

    def _on_unit_tree_expanded(self, item):
        key = item.data(0, Qt.UserRole + 1)
        if key:
            self._unit_tree_expanded.add(key)

    def _on_unit_tree_collapsed(self, item):
        key = item.data(0, Qt.UserRole + 1)
        if key:
            self._unit_tree_expanded.discard(key)

    def _unit_tree_visible(self, u):
        return not (u.get("standby")
                    and (u.get("category") in basemod.AIR_CATS
                         or u.get("category") in basemod.SHIP_CATS))

    def _visible_unit_count(self):
        return sum(1 for u in self.deployed_units if self._unit_tree_visible(u))

    def _rebuild_unit_tree(self):
        tree = getattr(self, "unit_list", None)
        if tree is None:
            return
        expanded = getattr(self, "_unit_tree_expanded", set())
        groups = {}
        for u in self.deployed_units:
            if not self._unit_tree_visible(u):
                continue
            cat = u.get("category") or "unknown"
            groups.setdefault(cat, []).append(u)
        order = list(UNIT_CAT_LABEL.keys())
        cats = [c for c in order if c in groups]
        cats += sorted(c for c in groups if c not in order)
        tree.blockSignals(True)
        tree.clear()
        for cat in cats:
            units = sorted(groups[cat], key=lambda x: (
                str(x.get("name") or ""), str(x.get("nation") or ""),
                str(x.get("home_base") or "")))
            cat_label = UNIT_CAT_LABEL.get(cat, cat)
            group = QTreeWidgetItem([f"{cat_label}（{len(units)}）", ""])
            key = f"cat:{cat}"
            group.setData(0, Qt.UserRole + 1, key)
            group.setFirstColumnSpanned(True)
            for u in units:
                base = self._base_by_id(u.get("home_base")) if hasattr(self, "_base_by_id") else None
                svc = u.get("service") or (base.get("service") if base else None) or u.get("nation") or "—"
                svc_label = UNIT_SERVICE_LABEL.get(svc, svc)
                aff = svc_label
                if base is not None:
                    aff += f" · {base.get('name')}"
                elif u.get("home_base"):
                    aff += f" · {u.get('home_base')}"
                suffix = basemod.standby_label(u)
                name_text = f"{u.get('name')}"
                if suffix:
                    name_text += f"  ·  {suffix}"
                child = QTreeWidgetItem([name_text, aff])
                child.setData(0, Qt.UserRole, u)
                child.setToolTip(
                    0, f"{u.get('name')}（{cat_label}） · {u.get('nation', '')} · "
                       f"{u.get('home_base') or '无母基地'}")
                child.setToolTip(1, f"所属 {aff}")
                group.addChild(child)
            tree.addTopLevelItem(group)
            if key in expanded:
                group.setExpanded(True)
        tree.blockSignals(False)
        if hasattr(self, "left_tabs"):
            self.left_tabs.setTabText(0, f"单位 {self._visible_unit_count()}")

    def _remember_attack_selection(self, obj):
        """记住玩家方攻击者与目标。

        玩家阵营内的单位/基地视为攻击方；其他阵营视为目标。
        这样先点敌方再点己方时，攻击方会切回己方，同时保留之前选中的目标。
        """
        if obj is None:
            return
        player = getattr(self, "player_nation", "CN")
        attacker = getattr(self, "_attack_attacker", None)
        target = getattr(self, "_attack_target", None)
        if (attacker is not None
                and attacker.get("state") in ("dead", "disabled")):
            attacker = None
        if target is not None and target.get("state") in ("dead", "disabled"):
            target = None
        if obj.get("nation") == player:
            self._attack_attacker = obj
            if (target is not None and target is not obj
                    and self._target_is_hostile(obj, target)):
                self._attack_target = target
            else:
                self._attack_target = None
            return
        self._attack_target = obj
        if (attacker is not None
                and attacker.get("nation") == player):
            self._attack_attacker = attacker
        else:
            self._attack_attacker = None

    def _on_unit_selected(self, u: dict):
        self.selected_unit = u
        self.selected_base = None
        self._remember_attack_selection(u)
        self.map_view.select_unit(u)
        self._refresh_info()
        self._sync_route()
        if self._attack_target is u and self._attack_attacker is not None:
            self.statusBar().showMessage(
                f"已选为攻击目标：{u.get('name')} · 攻击方："
                f"{self._attack_attacker.get('name')} · 点击“攻击”选择武器")
        elif self._attack_target is u:
            self.statusBar().showMessage(
                f"已选为敌方目标：{u.get('name')} · 请选择己方单位后点击“攻击”")
        elif self._attack_attacker is u and self._attack_target is not None:
            self.statusBar().showMessage(
                f"攻击方：{u.get('name')} · 目标："
                f"{self._attack_target.get('name')} · 点击“攻击”选择武器")
        else:
            self.statusBar().showMessage(
                f"{u.get('name')}  @ {u.get('home_base', '')}")

    def _sync_route(self):
        """把当前选中单位的行为画到地图上。"""
        u = self.selected_unit
        if u is None or not u.get("script"):
            self.map_view.set_route([], False)
            return
        sc = u["script"]
        orders = sc.get("orders", [])
        idx = sc.get("index", 0)
        if idx >= len(orders):
            self.map_view.set_route([], False)
            return
        order = orders[idx]
        mode = order.get("mode")
        if mode == "cruise":
            wps = order.get("waypoints", []) or []
            wi = int(sc.get("wp_index", 0) or 0)
            if wi < 0 or wi >= len(wps):
                wi = 0
            pts = [(u["lat"], u["lon"])]
            for wx, wy in wps[wi:]:
                pts.append(geo.to_latlon(wx, wy, self.ref_lat, self.ref_lon))
            self.map_view.set_route(pts, False)
        elif mode == "orbit":
            cx, cy = order["center"][0], order["center"][1]
            r = float(order.get("radius_m", 30000.0))
            pts = []
            for i in range(49):
                a = 2.0 * math.pi * i / 48.0
                pts.append(geo.to_latlon(cx + r * math.cos(a), cy + r * math.sin(a),
                                         self.ref_lat, self.ref_lon))
            self.map_view.set_route(pts, True)
        elif mode == "rtb":
            pts = [(u["lat"], u["lon"])]
            home = order.get("home")
            if home:
                pts.append(geo.to_latlon(home[0], home[1], self.ref_lat, self.ref_lon))
            self.map_view.set_route(pts, False)
        else:
            self.map_view.set_route([], False)

    def _protection_text(self, u: dict) -> str:
        p = protection.get_protection(u)
        if not p:
            return ""
        return (f"<span style='color:#7d8894'>防护类型</span>  "
                f"{protection.protection_type_label(u)}<br>"
                f"<span style='color:#7d8894'>防护</span>  "
                f"设计 {p[0]:g}% · 附加 {p[1]:g}% · 冲击波 {p[2]:g}%<br>")

    def _format_unit_detail(self, u: dict) -> str:
        perf = u.get("performance", {})
        perf_text = ", ".join(f"{k}={v}" for k, v in perf.items()) or "—"
        sensors = ", ".join(f"{s.get('sensor')}×{s.get('count', 1)}"
                            for s in u.get("sensors", [])) or "无"
        weapons = ", ".join(f"{w.get('weapon')}×{w.get('count', 1)}"
                            for w in u.get("weapons", [])) or "无"
        sig = u.get("signatures", {}) or {}
        sig_text = ", ".join(f"{k}={v}" for k, v in sig.items() if v is not None) or "—"
        hb = self._base_by_id(u.get("home_base"))
        hb_txt = (f"{hb.get('name')}（{hb.get('id')}）" if hb
                  else (u.get("home_base") or "—"))
        oob = u.get("oob_count")
        oob_txt = (f"<span style='color:#7d8894'>编制数量</span>  {oob}<br>"
                   if oob is not None else "")
        mission_txt = ""
        mid = u.get("mission")
        if mid:
            m = next((x for x in getattr(self, "missions", [])
                      if x.get("id") == mid), None)
            if m is not None:
                mission_txt = (f"<span style='color:#7d8894'>任务</span>  "
                               f"{m.get('name')}<br>")
        rule_count = len(u.get("script_rules") or [])
        rule_txt = (f"<span style='color:#7d8894'>控制脚本</span>  "
                    f"{rule_count} 条<br>" if rule_count else "")
        return (
            f"<div style='line-height:150%'>"
            f"<b style='font-size:13px'>{u.get('name')}</b>  "
            f"<span style='color:#7d8894'>({u.get('nation', '?')})</span><br>"
            f"<span style='color:#7d8894'>类别</span>  {u.get('category')}<br>"
            f"{self._protection_text(u)}"
            f"<span style='color:#7d8894'>位置</span>  {u.get('lat')}N  {u.get('lon')}E<br>"
            f"<span style='color:#7d8894'>母基地</span>  {hb_txt}<br>"
            f"{oob_txt}"
            f"{mission_txt}"
            f"{rule_txt}"
            f"<span style='color:#7d8894'>数据链</span>  {u.get('datalink') or '无'}<br>"
            f"<span style='color:#7d8894'>性能</span>  {perf_text}<br>"
            f"<span style='color:#7d8894'>签名</span>  {sig_text}<br>"
            f"<span style='color:#7d8894'>传感器</span>  {sensors}<br>"
            f"<span style='color:#7d8894'>武器</span>  {weapons}<br>"
            f"<span style='color:#7d8894'>置信度</span>  {u.get('confidence')}<br>"
            f"<span style='color:#7d8894'>备注</span>  {u.get('notes', '')}"
            f"</div>"
        )

    def _format_unit_status(self, u: dict) -> str:
        sc = u.get("script")
        order_txt = "—"
        if sc:
            orders = sc.get("orders", [])
            idx = sc.get("index", 0)
            if idx < len(orders):
                o = orders[idx]
                mode = o.get("mode")
                order_txt = str(mode)
                if mode == "cruise":
                    order_txt += f"（航路点 {len(o.get('waypoints', []))}）"
                elif mode == "orbit":
                    order_txt += f"（半径 {float(o.get('radius_m', 0)) / 1000:.0f} km）"
                elif mode == "auto_engage":
                    order_txt += f"（射程 {float(o.get('max_range_m', 0)) / 1000:.0f} km）"
        dmg = float(u.get("damage", 0.0) or 0.0)
        sysv = float(u.get("systems", 1.0) if u.get("systems") is not None else 1.0)
        sysv = max(0.0, min(1.0, sysv))
        blocks = int(round(sysv * 10))
        bar = "█" * blocks + "░" * (10 - blocks)
        fuel = u.get("fuel")
        fuel_txt = f"{float(fuel) * 100:.0f}%" if fuel is not None else "—"
        alt = u.get("alt_m")
        alt_txt = (f"<span style='color:#7d8894'>高度</span>  {float(alt):.0f} m<br>"
                   if alt is not None else "")
        rcs_txt = ""
        if (u.get("category") in basemod.AIR_CATS
                and (u.get("signatures") or {}).get("rcs_m2") is not None):
            rcs_val = float((u.get("signatures") or {}).get("rcs_m2"))
            if self._aircraft_damage_enabled():
                miss = aircombat.stealth_miss_chance(u)
                rcs_txt = (f"<span style='color:#7d8894'>RCS</span>  "
                           f"{rcs_val:g} m²（隐身未命中 {miss * 100:.0f}%）<br>")
            else:
                rcs_txt = (f"<span style='color:#7d8894'>RCS</span>  "
                           f"{rcs_val:g} m²<br>")
        state_map = {"idle": "idle", "standby": "待命", "cruise": "巡航",
                     "orbit": "巡逻", "follow": "护航", "engage": "交战",
                     "auto_engage": "自动交战", "rtb": "返航",
                     "dead": "击毁", "disabled": "失能"}
        state_txt = state_map.get(u.get("state"), u.get("state"))
        if u.get("state") == "standby":
            state_txt = basemod.standby_label(u) or state_txt
        ad_txt = ""
        if self._sam_weapons(u):
            ad_txt = ("<span style='color:#7d8894'>防空自动</span>  "
                      f"{self._ad_auto_status_text(u)}<br>")
        attack_note = ""
        attacker = getattr(self, "_attack_attacker", None)
        if self._attack_target is u and attacker is not None:
            attack_note = (
                f"<span style='color:#ffb74d'>攻击目标</span>  "
                f"攻击方 {attacker.get('name', '?')}<br>")
        elif self._attack_target is u:
            attack_note = (
                "<span style='color:#ffb74d'>攻击目标</span>  "
                "待选择己方单位<br>")
        elif self._attack_attacker is u and self._attack_target is not None:
            attack_note = (
                f"<span style='color:#ffb74d'>攻击目标</span>  "
                f"{self._attack_target.get('name', '?')}<br>")
        return (
            f"<div style='line-height:150%'>"
            f"{attack_note}"
            f"<span style='color:#7d8894'>状态</span>  {state_txt}<br>"
            f"<span style='color:#7d8894'>静默</span>  {'开' if u.get('silent') else '关'}<br>"
            f"<span style='color:#7d8894'>航向</span>  {float(u.get('heading_deg', 0)):.0f}°<br>"
            f"<span style='color:#7d8894'>速度</span>  {float(u.get('speed_mps', 0)):.1f} m/s<br>"
            f"{alt_txt}"
            f"{rcs_txt}"
            f"<span style='color:#7d8894'>损伤</span>  {dmg * 100:.1f}%<br>"
            f"<span style='color:#7d8894'>系统</span>  "
            f"<span style='color:#4caf50'>{bar}</span> {sysv * 100:.0f}%<br>"
            f"{self._protection_text(u)}"
            f"<span style='color:#7d8894'>燃油</span>  {fuel_txt}<br>"
            f"<span style='color:#7d8894'>ROE</span>  {u.get('roe', '—')}<br>"
            f"{ad_txt}"
            f"<span style='color:#7d8894'>行为</span>  {order_txt}"
            f"</div>"
        )

    def _on_base_selected(self, base: dict):
        self.selected_base = base
        self.selected_unit = None
        self._remember_attack_selection(base)
        self.map_view.select_base(base)
        self.map_view.set_route([], False)
        self._refresh_info()
        if self._attack_target is base and self._attack_attacker is not None:
            self.statusBar().showMessage(
                f"已选为攻击目标：{base.get('name')} · 攻击方："
                f"{self._attack_attacker.get('name')} · 点击“攻击”选择武器")
        elif self._attack_target is base:
            self.statusBar().showMessage(
                f"已选为敌方目标：{base.get('name')} · 请选择己方单位后点击“攻击”")
        elif self._attack_attacker is base and self._attack_target is not None:
            self.statusBar().showMessage(
                f"攻击方：{base.get('name')} · 目标："
                f"{self._attack_target.get('name')} · 点击“攻击”选择武器")
        else:
            self.statusBar().showMessage(
                f"{base.get('name')}  {base.get('lat')}N {base.get('lon')}E")

    def _refresh_info(self):
        if hasattr(self, "_refresh_launch_menu"):
            self._refresh_launch_menu()
        u = self.selected_unit
        if u is not None:
            self.info_label.setText(self._format_unit_detail(u))
            self.status_label.setText(self._format_unit_status(u))
            self._refresh_controls(u)
            self._refresh_group_panel()
            self._refresh_sidebar_extras(u)
            return
        b = self.selected_base
        if b is not None:
            self.info_label.setText(self._format_base_detail(b))
            self.status_label.setText(self._format_base_status(b))
            self._refresh_controls(None, base=b)
            self._refresh_group_panel()
            self._refresh_sidebar_extras(None)
            return
        self.info_label.setText("未选中单位")
        self.status_label.setText("—")
        self._refresh_controls(None)
        self._refresh_group_panel()
        self._refresh_sidebar_extras(None)

    def _refresh_controls(self, u, base=None):
        """同步 EMCON / 条令控件（None = 禁用）。"""
        emcon = (u or {}).get("emcon") or {"radar": "active", "sonar": "active",
                                           "oecm": "active"}
        kinds = set()
        if u is not None:
            for s in u.get("sensors", []):
                sd = self.sensors_by_id.get(s.get("sensor"))
                if sd:
                    kinds.add(sd.get("kind"))
        inherit = bool((u or {}).get("emcon_inherit", False))
        doc = u if u is not None else base
        controllable = self._online_can_control(doc) if doc is not None else False
        for key, kind in (("radar", "radar"), ("sonar", "sonar"), ("oecm", "ecm")):
            cb = self.emcon_combos[key]
            cb.blockSignals(True)
            idx = cb.findData(emcon.get(key, "active"))
            if idx >= 0:
                cb.setCurrentIndex(idx)
            cb.blockSignals(False)
            cb.setEnabled(u is not None and kind in kinds and not inherit
                          and controllable)
        self.emcon_inherit.blockSignals(True)
        self.emcon_inherit.setChecked(inherit)
        self.emcon_inherit.setEnabled(u is not None and controllable)
        self.emcon_inherit.blockSignals(False)

        wcs = (doc or {}).get("wcs") or {"air": "free", "surface": "free",
                                         "sub": "free", "land": "free"}
        for key, cb in self.wcs_combos.items():
            cb.blockSignals(True)
            idx = cb.findData(wcs.get(key, "free"))
            if idx >= 0:
                cb.setCurrentIndex(idx)
            cb.blockSignals(False)
            cb.setEnabled(doc is not None and controllable)
        self.roe_combo.blockSignals(True)
        idx = self.roe_combo.findData((doc or {}).get("roe", "free"))
        if idx >= 0:
            self.roe_combo.setCurrentIndex(idx)
        self.roe_combo.blockSignals(False)
        self.roe_combo.setEnabled(doc is not None and controllable)

    def _on_emcon_changed(self, key):
        u = self.selected_unit
        if u is None:
            return
        if not self._online_can_control(u):
            return
        em = u.setdefault("emcon", {"radar": "active", "sonar": "active",
                                    "oecm": "active"})
        em[key] = self.emcon_combos[key].currentData()
        self._log(f"{u.get('name')}：EMCON {key} = "
                  f"{self.emcon_combos[key].currentText()}", units=[u])

    def _on_emcon_inherit(self, checked):
        u = self.selected_unit
        if u is None:
            return
        if not self._online_can_control(u):
            return
        u["emcon_inherit"] = bool(checked)
        self._refresh_controls(u)
        self._log(f"{u.get('name')}：EMCON "
                  f"{'继承自上级' if checked else '手动'}", units=[u])

    def _on_wcs_changed(self, key):
        u = self.selected_unit or self.selected_base
        if u is None:
            return
        if not self._online_can_control(u):
            self._refresh_controls(self.selected_unit, base=self.selected_base)
            return
        w = u.setdefault("wcs", {"air": "free", "surface": "free",
                                 "sub": "free", "land": "free"})
        w[key] = self.wcs_combos[key].currentData()
        self._log(f"{u.get('name')}：WCS {key} = {self.wcs_combos[key].currentText()}",
                  units=[u])

    def _on_roe_changed(self):
        u = self.selected_unit or self.selected_base
        if u is None:
            return
        if not self._online_can_control(u):
            self._refresh_controls(self.selected_unit, base=self.selected_base)
            return
        u["roe"] = self.roe_combo.currentData()
        self._log(f"{u.get('name')}：ROE = {self.roe_combo.currentText()}", units=[u])

    # ---------------- 群组 ----------------
    def _group_of(self, u):
        gid = (u or {}).get("group")
        if not gid:
            return None
        return next((g for g in self.groups if g.get("id") == gid), None)

    def _group_members(self, g):
        by_uid = {x.get("uid"): x for x in self.deployed_units}
        members = [by_uid[uid] for uid in g.get("members", []) if uid in by_uid]
        leader_uid = g.get("leader")
        idx = next((i for i, m in enumerate(members) if m.get("uid") == leader_uid), 0)
        if idx > 0:
            members.insert(0, members.pop(idx))
        return members

    def _is_group_follower(self, u):
        g = self._group_of(u)
        if g is None or not g.get("leader"):
            return False
        return u.get("uid") != g.get("leader")

    def _activate_group_follower(self, u):
        """编队成员随组长行动：需要时自动起飞/出港。

        返回 True 表示该成员已处于活动状态，可以参与队形跟随。
        """
        if u.get("state") in ("dead", "disabled"):
            return False
        if not u.get("standby"):
            return True
        if u.get("_group_launch_failed"):
            return False
        cat = u.get("category", "")
        ok = False
        if cat in basemod.AIR_CATS:
            ok = self._launch_air_unit(u, auto_patrol=False)
        elif cat in basemod.SHIP_CATS:
            ok = self._sail_unit(u)
        else:
            u["standby"] = False
            u["state"] = "idle"
            if hasattr(self, "_refresh_unit_list_marker"):
                self._refresh_unit_list_marker(u)
            ok = True
        if not ok:
            u["_group_launch_failed"] = True
            return False
        u.pop("_group_launch_failed", None)
        u["script"] = None
        u["mission"] = None
        if hasattr(self, "_detach_unit_from_missions"):
            self._detach_unit_from_missions(u)
        return not u.get("standby")

    def _refresh_group_panel(self):
        u = self.selected_unit
        g = self._group_of(u)
        self.group_header.setVisible(g is not None)
        self.group_widget.setVisible(g is not None)
        if g is None:
            return
        members = self._group_members(g)
        leader = members[0] if members else None
        counts = {}
        for m in members:
            nm = m.get("name", "")
            counts[nm] = counts.get(nm, 0) + 1
        comp = ", ".join(f"{n}×{c}" for n, c in counts.items())
        speed = float(leader.get("speed_mps", 0.0)) if leader else 0.0
        hdg = float(leader.get("heading_deg", 0.0)) if leader else 0.0
        state = leader.get("state") if leader else "—"
        form_cn = {"line_astern": "纵队", "line_abreast": "横队",
                   "diamond": "菱形"}.get(g.get("formation", "line_astern"), "—")
        self.group_formation_combo.blockSignals(True)
        fi = self.group_formation_combo.findData(g.get("formation", "line_astern"))
        if fi >= 0:
            self.group_formation_combo.setCurrentIndex(fi)
        self.group_formation_combo.blockSignals(False)
        leader_name = leader.get("name") if leader else "—"
        self.group_label.setText(
            f"<b>{g.get('name')}</b> · {len(members)} 个单位<br>"
            f"<span style='color:#7d8894'>组成</span>  {comp}<br>"
            f"<span style='color:#7d8894'>组长</span>  {leader_name}<br>"
            "<span style='color:#7d8894'>跟随</span>  组长<br>"
            f"<span style='color:#7d8894'>队形</span>  {form_cn} · "
            f"<span style='color:#7d8894'>航向</span>  {hdg:.0f}° · "
            f"<span style='color:#7d8894'>速度</span>  {speed:.1f} m/s<br>"
            f"<span style='color:#7d8894'>状态</span>  {state}")
        totals = {}
        for m in members:
            for w in m.get("weapons", []):
                wid = w.get("weapon")
                totals[wid] = totals.get(wid, 0) + int(w.get("count", 0))
        parts = []
        for wid, n in sorted(totals.items(), key=lambda kv: -kv[1]):
            if n <= 0:
                continue
            wd = self.weapons_by_id.get(wid, {})
            parts.append(f"{wd.get('name', wid)} ×{n}")
        self.group_weapons_label.setText(
            "<span style='color:#7d8894'>GROUP WEAPONS</span>  "
            + (", ".join(parts) or "无"))
        fuel_lines = []
        for m in members:
            rng = float(m.get("_range_m", 0.0) or 0.0)
            fuel = float(m.get("fuel", 1.0) if m.get("fuel") is not None else 1.0)
            if rng <= 0:
                fuel_lines.append(f"{m.get('name')}: 燃油 —（无航程数据）")
                continue
            remain_km = rng * fuel / 1000.0
            hb = next((b for b in self.bases if b.get("id") == m.get("home_base")), None)
            if hb:
                d = geo.haversine_m(float(m["lat"]), float(m["lon"]),
                                    float(hb["lat"]), float(hb["lon"]))
                fuel_lines.append(f"{m.get('name')}: {fuel * 100:.0f}% · "
                                  f"剩余 {remain_km:.0f} km · 距母港 {d / 1000:.0f} km")
            else:
                fuel_lines.append(f"{m.get('name')}: {fuel * 100:.0f}% · "
                                  f"剩余 {remain_km:.0f} km")
        self.group_fuel_label.setText(
            "<span style='color:#7d8894'>GROUP FUEL</span><br>"
            + "<br>".join(fuel_lines))
        em = g.get("emcon") or (leader or {}).get("emcon") or {
            "radar": "active", "sonar": "active", "oecm": "active"}
        g.setdefault("emcon", dict(em))
        inherit = bool(g.get("emcon_inherit", False))
        self.group_emcon_inherit.blockSignals(True)
        self.group_emcon_inherit.setChecked(inherit)
        self.group_emcon_inherit.blockSignals(False)
        for key, cb in self.group_emcon_combos.items():
            idx = cb.findData(em.get(key, "active"))
            cb.blockSignals(True)
            if idx >= 0:
                cb.setCurrentIndex(idx)
            cb.blockSignals(False)
            cb.setEnabled(leader is not None and not inherit)

    def _on_group_formation_changed(self):
        u = self.selected_unit
        g = self._group_of(u)
        if g is None:
            return
        g["formation"] = self.group_formation_combo.currentData()
        self._log(f"{g.get('name')}：队形 = {self.group_formation_combo.currentText()}",
                  units=self._group_members(g))
        self._refresh_info()

    def _apply_group_throttle(self, frac: float):
        u = self.selected_unit
        g = self._group_of(u)
        if g is None:
            return
        v = 0.0
        for m in self._group_members(g):
            perf = m.get("performance", {})
            vmax = perf.get("max_speed_mps") or (perf.get("max_speed_kmh", 20.0) / 3.6)
            try:
                v = float(vmax) * frac
            except (TypeError, ValueError):
                v = 0.0
            m["speed_mps"] = v
            sc = m.get("script")
            if sc:
                orders = sc.get("orders", [])
                idx = sc.get("index", 0)
                if idx < len(orders) and isinstance(orders[idx], dict):
                    orders[idx]["speed_mps"] = v
        self._log(f"{g.get('name')}：油门 {int(round(frac * 100))}% → 速度 {v:.1f} m/s",
                  units=self._group_members(g))
        self._refresh_info()

    def _on_group_emcon_changed(self, key):
        u = self.selected_unit
        g = self._group_of(u)
        if g is None:
            return
        val = self.group_emcon_combos[key].currentData()
        g.setdefault("emcon", {"radar": "active", "sonar": "active",
                               "oecm": "active"})[key] = val
        for m in self._group_members(g):
            em = m.setdefault("emcon", {"radar": "active", "sonar": "active",
                                        "oecm": "active"})
            em[key] = val
        self._log(f"{g.get('name')}：EMCON {key} = "
                  f"{self.group_emcon_combos[key].currentText()}",
                  units=self._group_members(g))
        self._refresh_info()

    def _on_group_emcon_inherit(self, checked):
        u = self.selected_unit
        g = self._group_of(u)
        if g is None:
            return
        g["emcon_inherit"] = bool(checked)
        em = g.setdefault("emcon", dict((u or {}).get("emcon") or {
            "radar": "active", "sonar": "active", "oecm": "active"}))
        for m in self._group_members(g):
            m["emcon_inherit"] = bool(checked)
            if checked:
                m["emcon"] = dict(em)
        self._log(f"{g.get('name')}：EMCON 继承自上级 = {bool(checked)}",
                  units=self._group_members(g))
        self._refresh_info()

    def _open_group_dialog(self):
        u = self.selected_unit
        if u is None:
            self._log("编队：请先选中一个单位")
            return
        g = self._group_of(u)
        dlg = QDialog(self)
        dlg.setWindowTitle("编队 · Group")
        dlg.resize(660, 720)
        form = QFormLayout(dlg)
        name_edit = QLineEdit(g.get("name") if g else f"编队 {len(self.groups) + 1}")
        form.addRow("编队名称", name_edit)
        # 编队列表按当前地图视角中心到单位的距离由近到远排序。
        view_lat = float(getattr(self.map_view, "center_lat", 25.0))
        view_lon = float(getattr(self.map_view, "center_lon", 127.5))
        distances = {}
        for x in self.deployed_units:
            try:
                distances[x.get("uid")] = geo.haversine_m(
                    view_lat, view_lon,
                    float(x.get("lat", view_lat)), float(x.get("lon", view_lon)))
            except (TypeError, ValueError):
                distances[x.get("uid")] = 1.0e18
        ordered_units = sorted(
            self.deployed_units,
            key=lambda x: (distances.get(x.get("uid"), 1.0e18),
                           str(x.get("name", "")), str(x.get("uid", ""))))
        lst = QListWidget()
        member_uids = set(g.get("members", [])) if g else {u.get("uid")}
        for x in ordered_units:
            dist = distances.get(x.get("uid"), 1.0e18) / 1000.0
            it = QListWidgetItem(
                f"{x.get('name')}  ·  {x.get('category')}  [{x.get('nation')}]"
                f"  ·  {dist:.0f} km")
            it.setData(Qt.UserRole, x.get("uid"))
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if x.get("uid") in member_uids else Qt.Unchecked)
            lst.addItem(it)
        form.addRow("成员（距视角中心由近到远）", lst)
        leader_combo = QComboBox()
        for x in ordered_units:
            dist = distances.get(x.get("uid"), 1.0e18) / 1000.0
            leader_combo.addItem(
                f"{x.get('name')}  ({x.get('category')})  ·  {dist:.0f} km",
                x.get("uid"))
        cur_leader = (g.get("leader") if g else None) or u.get("uid")
        li = leader_combo.findData(cur_leader)
        if li >= 0:
            leader_combo.setCurrentIndex(li)
        form.addRow("组长（距视角中心由近到远）", leader_combo)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        form.addRow(buttons)
        if dlg.exec() != QDialog.Accepted:
            return
        chosen = []
        for i in range(lst.count()):
            it = lst.item(i)
            if it.checkState() == Qt.Checked:
                chosen.append(it.data(Qt.UserRole))
        if not chosen:
            self._log("编队：至少选择一个单位")
            return
        name = name_edit.text().strip() or f"编队 {len(self.groups) + 1}"
        if g is None:
            self._group_counter += 1
            g = {"id": f"g{self._group_counter}", "name": name, "members": [],
                 "formation": "line_astern", "leader": None,
                 "emcon": dict(u.get("emcon") or {
                     "radar": "active", "sonar": "active", "oecm": "active"}),
                 "emcon_inherit": False}
            self.groups.append(g)
        g["name"] = name
        leader_uid = leader_combo.currentData()
        if leader_uid not in chosen:
            chosen.append(leader_uid)
        g["leader"] = leader_uid
        chosen_set = set(chosen)
        for x in self.deployed_units:
            uid = x.get("uid")
            old_gid = x.get("group")
            if uid in chosen_set:
                if old_gid and old_gid != g["id"]:
                    old = next((gg for gg in self.groups if gg.get("id") == old_gid), None)
                    if old and uid in old.get("members", []):
                        old["members"].remove(uid)
                x["group"] = g["id"]
            elif old_gid == g["id"]:
                x["group"] = None
        g["members"] = chosen
        leader_unit = next((x for x in self.deployed_units
                            if x.get("uid") == leader_uid), None)
        chosen_units = [x for x in self.deployed_units
                        if x.get("uid") in chosen_set]
        follower_count = 0
        for x in self.deployed_units:
            if x.get("uid") not in chosen_set or x is leader_unit:
                continue
            x["script"] = None
            x["mission"] = None
            x.pop("_group_launch_failed", None)
            if hasattr(self, "_detach_unit_from_missions"):
                self._detach_unit_from_missions(x)
            if not x.get("standby"):
                x["state"] = "idle"
            follower_count += 1
        if follower_count:
            self._log(f"编队 {name}：{follower_count} 个成员跟随组长 {leader_unit.get('name', '?') if leader_unit else '?'}",
                      units=chosen_units)
        if g.get("emcon_inherit"):
            for x in self.deployed_units:
                if x.get("uid") in chosen_set:
                    x["emcon"] = dict(g.get("emcon", {}))
                    x["emcon_inherit"] = True
        self.groups = [gg for gg in self.groups if gg.get("members")]
        self._log(f"编队 {name}：{len(chosen)} 个单位", units=chosen_units)
        self._refresh_group_list()
        self._refresh_info()

    def _refresh_group_list(self):
        self.group_list.clear()
        for g in self.groups:
            item = QListWidgetItem(f"{g.get('name')}  ({len(g.get('members', []))})")
            item.setData(Qt.UserRole, g)
            self.group_list.addItem(item)

    def _on_group_clicked(self, item):
        g = item.data(Qt.UserRole)
        members = self._group_members(g) if g else []
        if members:
            self._on_unit_selected(members[0])
            self.map_view.center_on(members[0])

    # ---------------- 参考点 ----------------
    def _open_add_ref_point(self):
        name, ok = QInputDialog.getText(self, "添加参考点", "名称：",
                                        text=f"RP {len(self.ref_points) + 1}")
        if not ok:
            return
        name = (name or "").strip() or f"RP {len(self.ref_points) + 1}"
        self.placing_unit_type = None
        self.placing_nation = None
        self._wp_unit = None
        self._op_area_draft = None
        self.map_view.waypoint_mode = False
        self.map_view.waypoints = []
        self._adding_ref_point = name
        self._log(f"参考点 {name}：左键点击地图放置，Esc 取消")
        self.statusBar().showMessage("参考点模式：左键点击地图放置，Esc 取消")

    def _clear_ref_points(self):
        self.ref_points.clear()
        self.map_view.update()
        self._refresh_ref_list()
        self._log("已删除全部参考点")

    # ---------------- 作战区域 ----------------
    def _begin_op_area_draw(self):
        default = f"作战区域 {self._op_area_counter + 1}"
        name, ok = QInputDialog.getText(
            self, "绘制作战区域", "作战区域名称：", text=default)
        if not ok:
            return
        name = (name or "").strip() or default
        self._mission_draft = None
        self._op_area_draft = None
        self.placing_base_spec = None
        self.placing_unit_type = None
        self.placing_nation = None
        self._adding_ref_point = None
        self._wp_unit = None
        self._wp_xy = []
        self.map_view.waypoints = []
        self.map_view.waypoint_mode = True
        self._op_area_draft = {"name": name, "points": []}
        self.statusBar().showMessage(
            "作战区域绘制：左键添加顶点，Enter 完成，Esc 取消")
        self._log(f"绘制作战区域 {name}：左键点击地图添加顶点，Enter 完成，Esc 取消")

    def _finish_op_area_draw(self):
        draft = self._op_area_draft
        if draft is None:
            return
        pts = draft.get("points") or []
        if len(pts) < 3:
            self._log("作战区域至少需要 3 个顶点；继续左键添加，Esc 取消")
            return
        self._op_area_counter = int(getattr(self, "_op_area_counter", 0)) + 1
        area_id = f"oparea_{self._op_area_counter}"
        while any(a.get("id") == area_id for a in self.op_areas):
            self._op_area_counter += 1
            area_id = f"oparea_{self._op_area_counter}"
        area = {"id": area_id, "name": draft.get("name", ""),
                "points": [[round(float(p[0]), 4), round(float(p[1]), 4)]
                           for p in pts]}
        self.op_areas.append(area)
        self.map_view.op_areas = self.op_areas
        self._op_area_draft = None
        self.map_view.waypoint_mode = False
        self.map_view.waypoints = []
        self.map_view.update()
        self.statusBar().showMessage("")
        self._log(f"作战区域已绘制：{area.get('name')}（{len(pts)} 个顶点）")
        self._open_op_area_dispatch_dialog(area.get("id"))

    def _dispatch_unit_to_area(self, u, area):
        if u is None or area is None:
            return False
        if u.get("state") in ("dead", "disabled"):
            return False
        area_xy = [list(geo.to_xy(float(p[0]), float(p[1]),
                                  self.ref_lat, self.ref_lon))
                   for p in area.get("points") or []]
        if len(area_xy) < 3:
            return False
        center_x = sum(p[0] for p in area_xy) / len(area_xy)
        center_y = sum(p[1] for p in area_xy) / len(area_xy)
        orders = [
            {"mode": "cruise", "waypoints": [[center_x, center_y]],
             "loop": False, "speed_mps": self._default_speed(u)},
            {"mode": "auto_engage",
             "max_range_m": self._best_weapon_range(u),
             "cooldown_s": 5.0},
        ]
        self._set_unit_script(u, orders)
        self._log(f"{u.get('name')} 调派至作战区域 {area.get('name')}"
                  f"（到达区域中心后自动交战）", units=[u])
        return True

    def _open_op_area_dispatch_dialog(self, area_id=None):
        if not self.op_areas:
            self._log("调派：请先绘制作战区域")
            return
        dlg = QDialog(self)
        dlg.setWindowTitle("调派单位至作战区域")
        dlg.resize(760, 620)
        lay = QVBoxLayout(dlg)
        form = QFormLayout()
        area_combo = QComboBox()
        for a in self.op_areas:
            area_combo.addItem(a.get("name", a.get("id", "")), a.get("id"))
        if area_id:
            idx = area_combo.findData(area_id)
            if idx >= 0:
                area_combo.setCurrentIndex(idx)
        form.addRow("作战区域", area_combo)
        lay.addLayout(form)
        lay.addWidget(QLabel(
            "勾选要调派至该区域的单位；空中/舰艇会先自动起飞/出港，"
            "到达区域中心后直接进入自动交战。"))
        cands = [u for u in self.deployed_units
                 if u.get("state") not in ("dead", "disabled")]
        def base_name(u):
            b = next((x for x in self.bases
                      if x.get("id") == u.get("home_base")), None)
            return b.get("name", "") if b else ""
        cands.sort(key=lambda u: (
            UNIT_CAT_LABEL.get(u.get("category"), u.get("category", "")),
            base_name(u), u.get("name", "")))
        selected_uid = (self.selected_unit or {}).get("uid")
        lst = QListWidget()
        lst.setFont(QFont("Microsoft YaHei UI", 9))
        for u in cands:
            base = base_name(u)
            status = basemod.standby_label(u)
            text = f"{u.get('name')}  ·  {base or '无母基地'}"
            if status:
                text += f"  ·  {status}"
            it = QListWidgetItem(text)
            it.setData(Qt.UserRole, u.get("uid"))
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            if selected_uid and u.get("uid") == selected_uid:
                it.setCheckState(Qt.Checked)
            else:
                it.setCheckState(Qt.Unchecked)
            lst.addItem(it)
        lay.addWidget(lst, 1)
        row = QHBoxLayout()
        b_all = QPushButton("全选")
        b_none = QPushButton("全不选")
        def set_all(state):
            for i in range(lst.count()):
                lst.item(i).setCheckState(state)
        b_all.clicked.connect(lambda checked=False: set_all(Qt.Checked))
        b_none.clicked.connect(lambda checked=False: set_all(Qt.Unchecked))
        row.addWidget(b_all)
        row.addWidget(b_none)
        row.addStretch(1)
        lay.addLayout(row)
        buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("调派")
        buttons.button(QDialogButtonBox.Cancel).setText("取消")
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        lay.addWidget(buttons)
        if dlg.exec() != QDialog.Accepted:
            return
        aid = area_combo.currentData()
        area = next((a for a in self.op_areas if a.get("id") == aid), None)
        if area is None:
            return
        chosen = set()
        for i in range(lst.count()):
            it = lst.item(i)
            if it.checkState() == Qt.Checked:
                chosen.add(it.data(Qt.UserRole))
        if not chosen:
            self._log("调派：没有勾选单位")
            return
        count = 0
        for u in cands:
            if u.get("uid") not in chosen:
                continue
            if self._dispatch_unit_to_area(u, area):
                count += 1
        if count:
            self._log(f"调派：{count} 个单位前往作战区域 {area.get('name')}")

    def _open_op_area_delete_dialog(self):
        if not self.op_areas:
            self._log("没有作战区域可删除")
            return
        names = [a.get("name", a.get("id", "")) for a in self.op_areas]
        name, ok = QInputDialog.getItem(
            self, "删除作战区域", "选择要删除的作战区域：", names, 0, False)
        if not ok:
            return
        idx = names.index(name) if name in names else -1
        if idx < 0:
            return
        area = self.op_areas.pop(idx)
        self.map_view.update()
        self._log(f"已删除作战区域：{area.get('name')}")

    def _refresh_ref_list(self):
        self.ref_list.clear()
        for rp in self.ref_points:
            item = QListWidgetItem(
                f"{rp.get('name', '')}  ·  {rp['lat']:.2f}N {rp['lon']:.2f}E")
            item.setData(Qt.UserRole, rp)
            self.ref_list.addItem(item)

    def _on_ref_clicked(self, item):
        rp = item.data(Qt.UserRole)
        if rp:
            self.map_view.center_on(rp)

    def _on_view_changed(self):
        self.overview.set_view_bounds(self.map_view.visible_bounds())

    def _on_overview_clicked(self, lat: float, lon: float):
        self.map_view.center_on({"lat": lat, "lon": lon})

    @staticmethod
    def _format_base_detail(b: dict) -> str:
        p = protection.get_protection(b)
        prot_txt = ""
        if p:
            prot_txt = (
                f"<span style='color:#7d8894'>防护类型</span>  "
                f"{protection.protection_type_label(b)}<br>"
                f"<span style='color:#7d8894'>防护</span>  "
                f"设计 {p[0]:g}% · 附加 {p[1]:g}% · 冲击波 {p[2]:g}%<br>")
        return (
            f"<div style='line-height:150%'>"
            f"<b style='font-size:13px'>{b.get('name')}</b>  "
            f"<span style='color:#7d8894'>({b.get('nation')})</span><br>"
            f"<span style='color:#7d8894'>类别</span>  {b.get('category')} "
            f"（{CAT_LABEL.get(b.get('category'), '')}）<br>"
            f"{prot_txt}"
            f"<span style='color:#7d8894'>军种</span>  {b.get('service') or '—'}<br>"
            f"<span style='color:#7d8894'>位置</span>  {b.get('lat')}N  {b.get('lon')}E<br>"
            f"<span style='color:#7d8894'>数据链</span>  {b.get('datalink') or '无'}<br>"
            f"<span style='color:#7d8894'>置信度</span>  {b.get('confidence')}<br>"
            f"<span style='color:#7d8894'>来源</span>  {b.get('source', '')}<br>"
            f"<span style='color:#7d8894'>备注</span>  {b.get('notes', '')}"
            f"</div>"
        )

    def _format_base_status(self, b: dict) -> str:
        usage = basemod.capacity_usage(b, self.deployed_units)
        st = basemod.stationed_units(self.deployed_units, b.get("id"))
        coast = self._base_coast_info(b)
        runways = infra.runway_rows(b)
        facilities = infra.facility_rows(b, usage)
        ports = infra.port_rows(b, usage, bool(coast.get("coastal")))
        runway_text = "；".join(r["value"] for r in runways) or "无"
        facility_text = "；".join(
            f"{r['name']} {r['value']}" for r in facilities) or "无"
        if ports:
            port_text = "；".join(
                f"{p['name']}（泊位 {p['used_berths']}/{p['berths']}，"
                f"干船坞 {p['drydocks']}）" for p in ports)
        elif coast.get("coastal"):
            port_text = "无（沿海未设港）"
        else:
            port_text = "无"
        sensors = ", ".join(f"{s.get('sensor')}×{s.get('count', 1)}"
                            for s in b.get("sensors", [])) or "无"
        weapons = ", ".join(
            f"{self.weapons_by_id.get(w.get('weapon'), {}).get('name', w.get('weapon'))}"
            f"×{w.get('count', 1)}"
            for w in b.get("weapons", [])) or "无"
        dmg = float(b.get("damage", 0.0) or 0.0)
        sysv = float(b.get("systems", 1.0) if b.get("systems") is not None else 1.0)
        ad_txt = ""
        if self._sam_weapons(b):
            ad_txt = (f"<br><span style='color:#7d8894'>防空自动</span>  "
                      f"{self._ad_auto_status_text(b)}")
        attack_note = ""
        attacker = getattr(self, "_attack_attacker", None)
        if self._attack_target is b and attacker is not None:
            attack_note = (
                f"<span style='color:#ffb74d'>攻击目标</span>  "
                f"攻击方 {attacker.get('name', '?')}<br>")
        elif self._attack_target is b:
            attack_note = (
                "<span style='color:#ffb74d'>攻击目标</span>  "
                "待选择己方单位<br>")
        elif self._attack_attacker is b and self._attack_target is not None:
            attack_note = (
                f"<span style='color:#ffb74d'>攻击目标</span>  "
                f"{self._attack_target.get('name', '?')}<br>")
        return (
            f"<div style='line-height:150%'>"
            f"{attack_note}"
            f"<span style='color:#7d8894'>状态</span>  {b.get('state')}<br>"
            f"<span style='color:#7d8894'>损伤</span>  {dmg * 100:.1f}%<br>"
            f"<span style='color:#7d8894'>系统</span>  {max(0.0, min(1.0, sysv)) * 100:.0f}%<br>"
            f"<span style='color:#7d8894'>静默</span>  {'开' if b.get('silent') else '关'}<br>"
            f"<span style='color:#7d8894'>驻军</span>  {len(st)} 个单位"
            f"（航空 {usage.get('air', 0)} · 舰艇 {usage.get('sea', 0)} · "
            f"地面 {usage.get('ground', 0)}）<br>"
            f"<span style='color:#7d8894'>海岸线</span>  {coastline.coast_text(coast)}<br>"
            f"<span style='color:#7d8894'>跑道</span>  {runway_text}<br>"
            f"<span style='color:#7d8894'>配套</span>  {facility_text}<br>"
            f"<span style='color:#7d8894'>港口</span>  {port_text}<br>"
            f"<span style='color:#7d8894'>传感器</span>  {sensors}<br>"
            f"<span style='color:#7d8894'>武器</span>  {weapons}"
            f"{ad_txt}"
            f"</div>"
        )

    # ---------------- 时间 ----------------
    def _toggle_run(self):
        if self._online_time_locked():
            return
        self.running = not self.running
        self.run_until = None
        self.btn_run.setText("⏸" if self.running else "▶")

    def _run_for(self, secs):
        if self._online_time_locked():
            return
        self.running = True
        self.run_until = self.sim_seconds + secs
        self.btn_run.setText("⏸")

    def _set_speed(self, text):
        if self._online_time_locked():
            return
        try:
            self.speed = float(text.replace("×", ""))
        except ValueError:
            self.speed = 1.0

    def _tick(self):
        if getattr(self, "_online_guest", False):
            # 客机不运行本地模拟；只做本地操作补丁检测和 UI 刷新。
            self._online_guest_tick()
            dt = self.base_time.addSecs(int(self.sim_seconds))
            self.time_label.setText("时间 " + dt.toString("yyyy-MM-dd HH:mm:ss"))
            zulu = dt.addSecs(-8 * 3600)
            self.map_view.time_line = (f"本地时间 {dt.toString('HH:mm:ss')} · "
                                       f"世界时 {zulu.toString('HH:mm:ss')}")
            self._update_status_strip()
            return
        dt_sim = 0.0
        if self.running:
            dt_sim = 0.25 * self.speed
            self.sim_seconds += dt_sim
            if self.run_until is not None and self.sim_seconds >= self.run_until:
                self.running = False
                self.run_until = None
                self.btn_run.setText("▶")
                self._log("到达运行时长，暂停")
        if dt_sim > 0.0:
            self._advance_units(dt_sim)
            if hasattr(self, "_advance_base_scripts"):
                self._advance_base_scripts(dt_sim)
            if hasattr(self, "_advance_missions"):
                self._advance_missions()
            if hasattr(self, "_air_defense_step"):
                self._air_defense_step(dt_sim)
            if hasattr(self, "_advance_projectiles"):
                self._advance_projectiles(dt_sim)
        dt = self.base_time.addSecs(int(self.sim_seconds))
        self.time_label.setText("时间 " + dt.toString("yyyy-MM-dd HH:mm:ss"))
        zulu = dt.addSecs(-8 * 3600)
        self.map_view.time_line = (f"本地时间 {dt.toString('HH:mm:ss')} · "
                                   f"世界时 {zulu.toString('HH:mm:ss')}")
        self._update_status_strip()
        if getattr(self, "_online_host", False):
            self._online_host_tick()

    def _weapon_target_distance(self, attacker, target_id):
        target = self._find_target(target_id)
        if target is None:
            return 1.0e18
        return geo.haversine_m(
            float(attacker.get("lat", 0.0)), float(attacker.get("lon", 0.0)),
            float(target.get("lat", 0.0)), float(target.get("lon", 0.0)))

    def _find_target(self, tid):
        if not tid:
            return None
        for x in self.deployed_units:
            if x.get("uid") == tid:
                return x
        for b in self.bases:
            if b.get("id") == tid:
                return b
            for st in b.get("subtargets") or []:
                if st.get("id") == tid:
                    return st
        return None

    def _contacts_for(self, unit: dict) -> list:
        out = []
        target_ids = {unit.get("uid")}
        group = self._group_of(unit)
        if group:
            target_ids.update(group.get("members") or [])
        threat_ids = {
            p.get("shooter_uid")
            for p in (getattr(self, "projectiles", None) or [])
            if p.get("target_uid") in target_ids and not p.get("intercepted")
        }
        for o in self.deployed_units:
            if o is unit or o.get("standby"):
                continue
            d = geo.haversine_m(float(unit["lat"]), float(unit["lon"]),
                                float(o["lat"]), float(o["lon"]))
            mark = getattr(self, "contact_marks", {}).get(o.get("uid"))
            if mark in ("hostile", "friendly", "unknown"):
                classification = mark
            else:
                classification = ("hostile" if o.get("nation") != unit.get("nation")
                                  else "friendly")
            hostile = classification == "hostile"
            out.append({
                "id": o.get("uid"),
                "pos": o["pos"],
                "category": o.get("category", ""),
                "hostile": hostile,
                "classification": classification,
                "alt_m": o.get("alt_m"),
                "speed_mps": o.get("speed_mps"),
                "threat": o.get("uid") in threat_ids,
                "dead": o.get("state") in ("dead", "disabled"),
                "detected": detect.unit_detects(
                    unit, o, unit.get("_sensor_rings", []), d),
            })
        # 敌方基地加入接触表（detected=False）：供攻击指令解析目标，不参与自动交战/接触列表
        for b in self.bases:
            if b.get("nation") == unit.get("nation"):
                continue
            mark = getattr(self, "contact_marks", {}).get(b.get("id"))
            if mark in ("hostile", "friendly", "unknown"):
                classification = mark
            else:
                classification = ("hostile" if b.get("nation") != unit.get("nation")
                                  else "friendly")
            hostile = classification == "hostile"
            bx, by = geo.to_xy(float(b.get("lat", 0.0)), float(b.get("lon", 0.0)),
                               self.ref_lat, self.ref_lon)
            out.append({
                "id": b.get("id"),
                "pos": [bx, by],
                "category": "base",
                "hostile": hostile,
                "classification": classification,
                "dead": b.get("state") in ("dead", "disabled"),
                "detected": False,
                "is_base": True,
            })
            for st in b.get("subtargets") or []:
                sid = st.get("id")
                smark = getattr(self, "contact_marks", {}).get(sid)
                if smark in ("hostile", "friendly", "unknown"):
                    sclassification = smark
                else:
                    sclassification = classification
                shostile = sclassification == "hostile"
                out.append({
                    "id": sid,
                    "pos": st.get("pos") or [bx, by],
                    "category": "facility",
                    "hostile": shostile,
                    "classification": sclassification,
                    "dead": st.get("state") in ("dead", "disabled"),
                    "detected": False,
                    "is_base": True,
                    "is_subtarget": True,
                })
        return out

    def _advance_units(self, dt_sim: float):
        moved = False
        changed = False
        for u in self.deployed_units:
            if u.get("standby"):
                continue
            if self._auto_withdraw_if_needed(u):
                changed = True
            elif self._process_script_rules(u):
                changed = True
            if self._is_group_follower(u):
                # 非组长编队成员不执行独立脚本，由队形跟随逻辑统一带动。
                continue
            if not u.get("script") or u.get("state") in ("dead", "disabled"):
                continue
            before = (u["pos"][0], u["pos"][1])
            events = behavior.tick(u, dt_sim, contacts=self._contacts_for(u))
            parked = False
            for ev in events:
                if ev.get("type") == "fire":
                    self._handle_fire(ev)
                    changed = True
                elif ev.get("type") == "order_complete":
                    if hasattr(self, "_on_unit_order_complete"):
                        if self._on_unit_order_complete(u, ev):
                            changed = True
                            parked = True
                elif ev.get("type") == "attack_out_of_range":
                    tgt = self._find_target(ev.get("target"))
                    wd = self.weapons_by_id.get(ev.get("weapon"), {})
                    dist_km = float(ev.get("range_m", 0.0)) / 1000.0
                    wr_km = float(ev.get("weapon_range_m", 0.0)) / 1000.0
                    self._log(
                        f"{u.get('name')}：目标 "
                        f"{tgt.get('name') if tgt else ev.get('target')} "
                        f"距离 {dist_km:.0f} km，超出 "
                        f"{wd.get('name', ev.get('weapon'))} 射程 "
                        f"{wr_km:.0f} km；地面单位不自动接近，"
                        f"请先机动进入射程",
                        units=[u, tgt] if tgt is not None else [u])
                    changed = True
            if not parked and (u["pos"][0], u["pos"][1]) != before:
                self._consume_fuel(u, before)
                lat, lon = geo.to_latlon(u["pos"][0], u["pos"][1],
                                         self.ref_lat, self.ref_lon)
                u["lat"] = round(lat, 4)
                u["lon"] = round(lon, 4)
                moved = True
        if self._advance_formations(dt_sim):
            moved = True
        if moved or changed:
            self.map_view.update()
            if self.selected_unit is not None:
                self._refresh_info()
                if hasattr(self, "_sync_route"):
                    self._sync_route()

    def _advance_base_scripts(self, dt_sim: float):
        """处理基地（火箭军/防空阵地等）的武器攻击指令。"""
        if dt_sim <= 0.0:
            return
        changed = False
        for b in self.bases:
            if b.get("state") in ("dead", "disabled"):
                continue
            sc = b.get("script")
            if not sc:
                continue
            orders = sc.get("orders") or []
            idx = int(sc.get("index", 0) or 0)
            if idx >= len(orders):
                b["script"] = None
                if b.get("state") == "engage":
                    b["state"] = "idle"
                changed = True
                continue
            if not self._base_launchers_available(b):
                self._log(f"{b.get('name')}：发射架已毁，取消攻击", units=[b])
                b["script"] = None
                if b.get("state") == "engage":
                    b["state"] = "idle"
                changed = True
                continue
            cooldown = float(sc.get("cooldown_s", 0.0) or 0.0)
            if cooldown > 0.0:
                sc["cooldown_s"] = max(0.0, cooldown - dt_sim)
                continue
            order = orders[idx] or {}
            if order.get("mode") != "attack":
                sc["index"] = idx + 1
                changed = True
                continue
            target = self._find_target(order.get("target"))
            if (target is None or target.get("state") in ("dead", "disabled")
                    or target.get("standby")):
                sc["index"] = idx + 1
                changed = True
                continue
            wid = order.get("weapon")
            wd = self.weapons_by_id.get(wid)
            if not wd:
                sc["index"] = idx + 1
                changed = True
                continue
            have = sum(int(w.get("count", 0) or 0)
                       for w in b.get("weapons", [])
                       if w.get("weapon") == wid)
            count = int(order.get("count", 1) or 0)
            if have <= 0 or count <= 0:
                sc["index"] = idx + 1
                changed = True
                continue
            d = geo.haversine_m(
                float(b.get("lat", 0.0)), float(b.get("lon", 0.0)),
                float(target.get("lat", 0.0)), float(target.get("lon", 0.0)))
            if d > float(wd.get("range_max_m", 0.0)):
                continue
            self._handle_fire({
                "unit": b.get("id"),
                "target": target.get("uid") or target.get("id"),
                "weapon": wid,
                "range_m": d,
            })
            order["count"] = count - 1
            sc["cooldown_s"] = float(order.get("cooldown_s", 5.0) or 5.0)
            changed = True
            if count - 1 <= 0:
                sc["index"] = idx + 1
                if idx + 1 >= len(orders):
                    b["script"] = None
                    if b.get("state") == "engage":
                        b["state"] = "idle"
        if changed:
            self.map_view.update()
            if self.selected_base is not None:
                self._refresh_info()

    def _consume_fuel(self, u: dict, before):
        rng = float(u.get("_range_m", 0.0) or 0.0)
        if rng <= 0.0:
            return
        d = math.hypot(geo.wrap_pos_dx(u["pos"][0] - before[0]),
                       u["pos"][1] - before[1])
        if d <= 0.0:
            return
        prev = float(u.get("fuel", 1.0) if u.get("fuel") is not None else 1.0)
        u["fuel"] = max(0.0, prev - d / rng)
        if prev > 0.0 and u["fuel"] <= 0.0:
            self._log(f"{u.get('name')} 燃油耗尽", units=[u])

    def _advance_formations(self, dt_sim: float) -> bool:
        if dt_sim <= 0.0:
            return False
        moved = False
        for g in self.groups:
            members = self._group_members(g)
            if len(members) < 2:
                continue
            leader = members[0]
            if leader.get("state") in ("dead", "disabled") or leader.get("standby"):
                continue
            hdg = math.radians(float(leader.get("heading_deg", 0.0)))
            fx, fy = math.sin(hdg), math.cos(hdg)
            rx, ry = math.cos(hdg), -math.sin(hdg)
            spacing = float(g.get("spacing_m", 2000.0))
            form = g.get("formation", "line_astern")
            offsets = []
            for i in range(1, len(members)):
                if form == "line_abreast":
                    side = 1 if i % 2 else -1
                    k = (i + 1) // 2
                    offsets.append((k * spacing * side, 0.0))
                elif form == "diamond":
                    k = (i + 1) // 2
                    side = -1 if i % 2 else 1
                    offsets.append((k * spacing * side * 0.7, -k * spacing * 0.7))
                else:
                    offsets.append((0.0, -i * spacing))
            for m, (off_r, off_f) in zip(members[1:], offsets):
                if m.get("state") in ("dead", "disabled"):
                    continue
                if m.get("script"):
                    # 编队成员由组长统一带动，不再执行自己的旧航线/巡逻。
                    m["script"] = None
                    m["mission"] = None
                    if hasattr(self, "_detach_unit_from_missions"):
                        self._detach_unit_from_missions(m)
                    if not m.get("standby"):
                        m["state"] = "idle"
                if m.get("standby") and not self._activate_group_follower(m):
                    continue
                tx = leader["pos"][0] + rx * off_r + fx * off_f
                ty = leader["pos"][1] + ry * off_r + fy * off_f
                dx = geo.wrap_pos_dx(tx - m["pos"][0])
                dy = ty - m["pos"][1]
                d = math.hypot(dx, dy)
                if d < 100.0:
                    continue
                spd = float(m.get("speed_mps", 0.0) or 0.0)
                if spd <= 0.0:
                    continue
                step = min(spd * dt_sim, d)
                before = (m["pos"][0], m["pos"][1])
                m["pos"] = [m["pos"][0] + dx / d * step, m["pos"][1] + dy / d * step]
                m["heading_deg"] = math.degrees(math.atan2(dx, dy)) % 360.0
                self._consume_fuel(m, before)
                lat, lon = geo.to_latlon(m["pos"][0], m["pos"][1],
                                         self.ref_lat, self.ref_lon)
                m["lat"] = round(lat, 4)
                m["lon"] = round(lon, 4)
                moved = True
        return moved

    def _weapon_available_for(self, u, wid):
        total = 0
        for w in u.get("weapons", []):
            if w.get("weapon") == wid:
                total += int(w.get("count", 0))
        sc_now = u.get("script") or {}
        olist = sc_now.get("orders", [])
        i0 = int(sc_now.get("index", 0))
        allocated = sum(int(o.get("count", 1)) for o in olist[i0:]
                        if o.get("mode") == "attack" and o.get("weapon") == wid)
        return max(0, total - allocated)

    def _weapon_hit_pk(self, wd):
        pk = float(wd.get("pk", 0.5))
        if (hasattr(self, "_feature_on")
                and self._feature_on("detailed_gun_fire_control")
                and wd.get("kind") in ("gun", "ciws")):
            pk *= 0.7
        return pk

    def _aircraft_damage_enabled(self):
        if hasattr(self, "_feature_on"):
            return bool(self._feature_on("aircraft_damage"))
        return True

    # ---------------- 防空系统常开 ----------------
    def _ad_sensor_detects(self, system: dict, target: dict, d: float) -> bool:
        """SAM 自动交战前的雷达探测/锁定判定（无雷达数据时保留兼容）。"""
        rings = []
        if system.get("uid") is not None:
            rings = [r for r in (system.get("_sensor_rings") or [])
                     if r.get("kind") == "radar"]
        else:
            had_radar = False
            for idx, s in enumerate(system.get("sensors") or []):
                sd = self.sensors_by_id.get(s.get("sensor"))
                if not sd or sd.get("kind") != "radar":
                    continue
                had_radar = True
                if self._base_radar_target_dead(
                        system, s.get("sensor"), idx):
                    continue
                ring = {
                    "name": sd.get("name", s.get("sensor")),
                    "kind": "radar",
                    "range_m": float(sd.get("reference_range_m", 0.0)),
                }
                ring["horizon_m"] = detect.effective_radar_range_m(
                    ring["range_m"], detect.antenna_height_m(system), 0.0)
                rings.append(ring)
            if not rings:
                return not had_radar
        if not rings:
            return True
        return any(detect.sensor_detects(system, target, r, d) for r in rings)

    def _ad_launch_allowed(self, wd: dict, system: dict, target: dict,
                           d: float) -> bool:
        rmin = float(wd.get("range_min_m", 0.0) or 0.0)
        rmax = float(wd.get("range_max_m", 0.0) or 0.0)
        if d < rmin or d > rmax:
            return False
        alt = target.get("alt_m")
        if alt is not None:
            lo = wd.get("target_alt_min_m")
            hi = wd.get("target_alt_max_m")
            if lo is not None and float(alt) < float(lo):
                return False
            if hi is not None and float(alt) > float(hi):
                return False
        spd = target.get("speed_mps")
        smax = wd.get("target_speed_max_mps")
        if spd is not None and smax is not None:
            if float(spd) > float(smax):
                return False
        s_alt = system.get("alt_m")
        llo = wd.get("launch_alt_min_m")
        lhi = wd.get("launch_alt_max_m")
        if s_alt is not None:
            if llo is not None and float(s_alt) < float(llo):
                return False
            if lhi is not None and float(s_alt) > float(lhi):
                return False
        return True

    def _ad_fire_control_allows(self, system: dict) -> bool:
        if system.get("auto_fire") is False:
            return False
        roe = system.get("roe", "free")
        if roe == "hold":
            return False
        wcs = system.get("wcs") or {}
        if (wcs.get("air") or "free") == "hold":
            return False
        return True

    def _ad_auto_status_text(self, system: dict) -> str:
        if not self._feature_on("air_defense_auto"):
            return "关闭（防空常开特性）"
        if system.get("auto_fire") is False:
            return "关闭（单位设置）"
        if system.get("roe", "free") == "hold":
            return "禁止（ROE）"
        if ((system.get("wcs") or {}).get("air") or "free") == "hold":
            return "禁止（对空 WCS）"
        if system.get("uid") is None:
            if not self._base_launchers_available(system):
                return "不可用（发射架已毁）"
            radars = []
            for idx, s in enumerate(system.get("sensors") or []):
                sd = self.sensors_by_id.get(s.get("sensor"))
                if sd and sd.get("kind") == "radar":
                    radars.append((s.get("sensor"), idx))
            if radars and all(self._base_radar_target_dead(
                    system, sid, idx) for sid, idx in radars):
                return "不可用（雷达已毁）"
        return "自动开火"

    def _ad_sam_fire_allowed(self, system: dict, target: dict,
                             wd: dict, d: float) -> bool:
        if system.get("uid") is None and not self._base_launchers_available(system):
            return False
        if not self._ad_fire_control_allows(system):
            return False
        if not self._ad_sensor_detects(system, target, d):
            return False
        if not self._ad_launch_allowed(wd, system, target, d):
            return False
        return True

    def _sam_weapons(self, obj: dict):
        out = []
        for w in obj.get("weapons") or []:
            try:
                count = int(w.get("count", 0) or 0)
            except (TypeError, ValueError):
                count = 0
            if count <= 0:
                continue
            wd = self.weapons_by_id.get(w.get("weapon"))
            if wd and wd.get("kind") == "sam":
                out.append((w, wd))
        return out

    def _interceptor_weapons(self, obj: dict):
        """可拦截来袭导弹的武器：SAM 与 CIWS。"""
        out = []
        for w in obj.get("weapons") or []:
            try:
                count = int(w.get("count", 0) or 0)
            except (TypeError, ValueError):
                count = 0
            if count <= 0:
                continue
            wd = self.weapons_by_id.get(w.get("weapon"))
            if not wd or wd.get("kind") not in ("sam", "ciws"):
                continue
            if wd.get("kind") == "ciws":
                bursts = int(w.get(
                    "ciws_bursts",
                    CIWS_BURSTS_PER_MOUNT * max(1, count)) or 0)
                if bursts <= 0:
                    continue
            out.append((w, wd))
        return out

    def _intercept_cooldown_s(self, wd: dict) -> float:
        return 1.0 if wd.get("kind") == "ciws" else 5.0

    def _ad_is_hostile(self, system: dict, target: dict) -> bool:
        tid = target.get("uid") or target.get("id")
        mark = getattr(self, "contact_marks", {}).get(tid)
        if mark == "hostile":
            return True
        if mark in ("friendly", "unknown"):
            return False
        return target.get("nation") != system.get("nation")

    def _ad_script_auto_engages(self, system: dict) -> bool:
        sc = system.get("script") or {}
        orders = sc.get("orders") or []
        idx = int(sc.get("index", 0) or 0)
        if idx >= len(orders):
            return False
        order = orders[idx] or {}
        if order.get("mode") in ("auto_engage", "patrol", "attack"):
            return True
        return bool(order.get("auto_engage"))

    def _launch_interceptor(self, system: dict, incoming: dict,
                            w: dict, wd: dict, distance_m: float):
        """消耗拦截弹并生成一枚飞向来袭弹丸的拦截弹。"""
        key = system.get("uid") or system.get("id")
        wid = w.get("weapon")
        if wd.get("kind") == "ciws":
            mounts = max(1, int(w.get("count", 1) or 1))
            w.setdefault("ciws_bursts",
                         CIWS_BURSTS_PER_MOUNT * mounts)
            w["ciws_bursts"] = max(0, int(w.get("ciws_bursts", 0) or 0) - 1)
        else:
            w["count"] = max(0, int(w.get("count", 0) or 0) - 1)
        self._ad_cooldowns[key] = self._intercept_cooldown_s(wd)
        stats = getattr(self, "stats", None)
        if stats is not None:
            shots = stats.setdefault("shots", {})
            shots[wid] = int(shots.get(wid, 0)) + 1
            ic = stats.setdefault("intercepts", {
                "launched": 0, "success": 0, "failure": 0,
            })
            ic["launched"] = int(ic.get("launched", 0)) + 1
        self._spawn_projectile(system, incoming, wid, wd, 1.0, distance_m)
        interceptor = self.projectiles[-1]
        interceptor["intercept"] = True
        interceptor["intercept_pk"] = self._weapon_hit_pk(wd)
        interceptor["target_name"] = incoming.get("weapon_name", "导弹")
        self._log(
            f"{system.get('name')} 发射 {wd.get('name', wid)} 拦截 "
            f"{incoming.get('weapon_name', '来袭导弹')}"
            f"（{incoming.get('shooter_name', '?')} 发射）",
            units=[system])

    def _intercept_incoming_step(self) -> bool:
        """SAM / CIWS 对飞向己方目标的敌方导弹进行自动拦截。

        调用方先推进冷却；每套系统每个 tick 最多发射一枚拦截弹。
        仅拦截飞向己方单位/基地/设施的子目标弹药，不拦截鱼雷。
        """
        if not self.projectiles or not self._feature_on("air_defense_auto"):
            return False
        by_uid = {}
        for u in self.deployed_units:
            by_uid[u.get("uid")] = u
        for b in self.bases:
            by_uid[b.get("id")] = b
            for st in b.get("subtargets") or []:
                by_uid[st.get("id")] = st
        active_targets = {
            p.get("target_uid") for p in self.projectiles
            if p.get("intercept")
        }
        systems = []
        for u in self.deployed_units:
            if u.get("standby") or u.get("state") in ("dead", "disabled"):
                continue
            if self._interceptor_weapons(u):
                systems.append(u)
        for b in self.bases:
            if b.get("state") in ("dead", "disabled"):
                continue
            if self._interceptor_weapons(b):
                systems.append(b)
        fired = False
        for system in systems:
            key = system.get("uid") or system.get("id")
            if not key:
                continue
            if self._ad_cooldowns.get(key, 0.0) > 0.0:
                continue
            if (system.get("uid") is None
                    and not self._base_launchers_available(system)):
                continue
            if not self._ad_fire_control_allows(system):
                continue
            weapons = self._interceptor_weapons(system)
            if not weapons:
                continue
            best = None
            best_score = 1.0e18
            best_d = 0.0
            for p in self.projectiles:
                if (p.get("intercept") or p.get("intercepted")
                        or p.get("kind") == "torpedo"):
                    continue
                pid = p.get("id")
                if not pid or pid in active_targets:
                    continue
                target = by_uid.get(p.get("target_uid"))
                if target is None or target.get("state") in ("dead", "disabled"):
                    continue
                if target.get("nation") != system.get("nation"):
                    continue
                if p.get("shooter_nation") == system.get("nation"):
                    continue
                lat = p.get("lat")
                lon = p.get("lon")
                if lat is None or lon is None:
                    continue
                d = geo.haversine_m(float(system.get("lat", 0.0)),
                                    float(system.get("lon", 0.0)),
                                    float(lat), float(lon))
                if not self._ad_sensor_detects(system, p, d):
                    continue
                choices = []
                for w, wd in weapons:
                    if self._ad_launch_allowed(wd, system, p, d):
                        choices.append((w, wd))
                if not choices:
                    continue
                speed = max(1.0, float(p.get("speed_mps", 600.0) or 600.0))
                dist_to_target = geo.haversine_m(
                    float(lat), float(lon),
                    float(target.get("lat", 0.0)),
                    float(target.get("lon", 0.0)))
                score = dist_to_target / speed
                if score < best_score:
                    best = (p, choices)
                    best_score = score
                    best_d = d
            if best is None:
                continue
            p, choices = best
            w, wd = max(
                choices, key=lambda item: float(item[1].get("range_max_m", 0.0)))
            self._launch_interceptor(system, p, w, wd, best_d)
            active_targets.add(p.get("id"))
            fired = True
        return fired

    def _air_defense_step(self, dt_sim: float) -> bool:
        """模拟运行时，SAM 系统自动开火；不必先给 auto_engage 指令。"""
        if dt_sim <= 0.0 or not self._feature_on("air_defense_auto"):
            return False
        for key in list(self._ad_cooldowns):
            remain = float(self._ad_cooldowns[key]) - dt_sim
            if remain <= 0.0:
                del self._ad_cooldowns[key]
            else:
                self._ad_cooldowns[key] = remain
        targets = [u for u in self.deployed_units
                   if not u.get("standby")
                   and u.get("state") not in ("dead", "disabled")
                   and u.get("category") in basemod.AIR_CATS]
        systems = []
        for u in self.deployed_units:
            if u.get("standby") or u.get("state") in ("dead", "disabled"):
                continue
            if self._interceptor_weapons(u):
                systems.append(u)
        for b in self.bases:
            if b.get("state") in ("dead", "disabled"):
                continue
            if self._interceptor_weapons(b):
                systems.append(b)
        changed_radar = False
        fired = False
        for system in systems:
            key = system.get("uid") or system.get("id")
            if not key:
                continue
            em = system.get("emcon")
            if isinstance(em, dict) and em.get("radar") != "active":
                em["radar"] = "active"
                changed_radar = True
            if system.get("silent"):
                system["silent"] = False
                changed_radar = True
            if self._ad_script_auto_engages(system):
                continue
            if (system.get("uid") is None
                    and not self._base_launchers_available(system)):
                continue
            if not self._ad_fire_control_allows(system):
                continue
            if self._ad_cooldowns.get(key, 0.0) > 0.0:
                continue
            weapons = self._sam_weapons(system)
            if not weapons:
                continue
            max_range = max(float(wd.get("range_max_m", 0.0))
                            for _w, wd in weapons)
            best = None
            best_d = 1.0e18
            for t in targets:
                if not self._ad_is_hostile(system, t):
                    continue
                target_id = t.get("uid") or t.get("id")
                if not behavior.auto_attack_allowed(system, target_id, t):
                    continue
                d = geo.haversine_m(
                    float(system.get("lat", 0.0)),
                    float(system.get("lon", 0.0)),
                    float(t.get("lat", 0.0)), float(t.get("lon", 0.0)))
                if d > max_range or d >= best_d:
                    continue
                if not self._ad_sensor_detects(system, t, d):
                    continue
                if not any(self._ad_launch_allowed(wd, system, t, d)
                           for _w, wd in weapons):
                    continue
                best, best_d = t, d
            if best is None:
                continue
            choices = []
            for w, wd in weapons:
                if self._ad_launch_allowed(wd, system, best, best_d):
                    choices.append((w, wd))
            if not choices:
                continue
            w, wd = max(
                choices, key=lambda item: float(item[1].get("range_max_m", 0.0)))
            self._ad_cooldowns[key] = 5.0
            self._handle_fire({
                "unit": key,
                "target": best.get("uid") or best.get("id"),
                "weapon": w.get("weapon"),
                "range_m": best_d,
                "auto": True,
            })
            behavior.record_auto_attack(system, best.get("uid") or best.get("id"))
            fired = True
        if self._intercept_incoming_step():
            fired = True
        if changed_radar:
            self.map_view.update()
        return fired

    def _unit_ammo_exhausted(self, u) -> bool:
        """空中/水面载具：所有挂载武器都打空时视为弹药耗尽。"""
        if u is None:
            return False
        if u.get("category") not in (basemod.AIR_CATS | basemod.SHIP_CATS):
            return False
        return engagement.ammo_exhausted(u)

    def _detach_group_member(self, u):
        """把弹药耗尽、准备返航的组员从编队中移出，避免被队形带回。"""
        g = self._group_of(u)
        if g is None:
            return
        uid = u.get("uid")
        if uid in g.get("members", []):
            g["members"] = [x for x in g.get("members", []) if x != uid]
        u["group"] = None
        if not g.get("members"):
            self.groups = [x for x in self.groups if x is not g]
        if hasattr(self, "_refresh_group_list"):
            self._refresh_group_list()
        if hasattr(self, "_refresh_info"):
            self._refresh_info()

    def _auto_withdraw_if_needed(self, u):
        """低燃油/重损时自动脱离当前脚本并返航（空中/水面载具）。"""
        if u is None or u.get("standby"):
            return False
        if u.get("state") in ("dead", "disabled"):
            return False
        if u.get("category") not in (basemod.AIR_CATS | basemod.SHIP_CATS):
            return False
        if not u.get("script"):
            return False
        if not self._online_can_control(u):
            return False
        reason = engagement.withdraw_reason(u)
        if not reason:
            return False
        sc = u.get("script") or {}
        orders = sc.get("orders") or []
        idx = int(sc.get("index", 0) or 0)
        if u.get("state") == "rtb" or (
                idx < len(orders)
                and isinstance(orders[idx], dict)
                and orders[idx].get("mode") == "rtb"):
            return False
        home = self._home_xy(u)
        if not home:
            return False
        if self._is_group_follower(u):
            self._detach_group_member(u)
        self._set_unit_script(
            u, [{"mode": "rtb", "home": home,
                 "speed_mps": self._default_speed(u)}])
        text = "燃油低" if reason == "low_fuel" else "损伤严重"
        base = self._base_by_id(u.get("home_base"))
        self._log(
            f"{u.get('name')}：{text}，自动脱离返航"
            + (f" → {base.get('name')}" if base else ""),
            units=[u])
        return True

    def _unit_target_ids(self, u):
        ids = {u.get("uid")}
        group = self._group_of(u)
        if group:
            ids.update(group.get("members") or [])
        return ids

    def _unit_under_attack(self, u):
        ids = self._unit_target_ids(u)
        for p in getattr(self, "projectiles", None) or []:
            if p.get("target_uid") in ids and not p.get("intercepted"):
                return True
        return False

    def _unit_ammo_fraction(self, u):
        try:
            max_by_id = self._max_weapon_counts(u)
        except (AttributeError, TypeError, ValueError):
            max_by_id = {}
        if not max_by_id:
            return 1.0
        total_max = sum(max(0, int(n or 0)) for n in max_by_id.values())
        if total_max <= 0:
            return 1.0
        total_now = 0
        for w in u.get("weapons") or []:
            wid = w.get("weapon")
            limit = int(max_by_id.get(wid, 0) or 0)
            if limit <= 0:
                continue
            try:
                count = int(w.get("count", 0) or 0)
            except (TypeError, ValueError):
                count = 0
            total_now += max(0, min(count, limit))
        return max(0.0, min(1.0, total_now / total_max))

    def _nearest_hostile_contact_km(self, u):
        best = None
        for c in self._contacts_for(u):
            if c.get("dead") or c.get("is_base") or not c.get("detected"):
                continue
            if not c.get("hostile"):
                continue
            d = math.hypot(geo.wrap_pos_dx(c["pos"][0] - u["pos"][0]),
                           c["pos"][1] - u["pos"][1])
            if best is None or d < best:
                best = d
        return None if best is None else best / 1000.0

    def _script_rule_context(self, u, rules):
        needed = set()
        for rule in rules:
            when = rule.get("when") if isinstance(rule, dict) else None
            if isinstance(when, dict):
                needed.update(when.keys())
        context = {"sim_seconds": float(getattr(self, "sim_seconds", 0.0) or 0.0)}
        if "fuel_below_pct" in needed:
            fuel = u.get("fuel")
            context["fuel_pct"] = (None if fuel is None
                                   else max(0.0, min(1.0, float(fuel))) * 100.0)
        if "ammo_below_pct" in needed:
            context["ammo_pct"] = self._unit_ammo_fraction(u) * 100.0
        if "damage_above_pct" in needed:
            try:
                damage = float(u.get("damage", 0.0) or 0.0)
            except (TypeError, ValueError):
                damage = 0.0
            systems = u.get("systems")
            if systems is not None:
                try:
                    damage = max(damage, 1.0 - float(systems))
                except (TypeError, ValueError):
                    pass
            context["damage_pct"] = max(0.0, min(1.0, damage)) * 100.0
        if "under_attack" in needed:
            context["under_attack"] = self._unit_under_attack(u)
        if "contact_within_km" in needed:
            context["hostile_contact_km"] = self._nearest_hostile_contact_km(u)
        return context

    def _apply_script_rule_action(self, u, rule):
        action = rule.get("action") if isinstance(rule, dict) else None
        action = action if isinstance(action, dict) else {}
        typ = action.get("type")
        if typ == "emcon":
            em = u.setdefault("emcon", {"radar": "active", "sonar": "active",
                                        "oecm": "active"})
            for key in ("radar", "sonar", "oecm"):
                value = action.get(key)
                if value in ("active", "passive"):
                    em[key] = value
            self._log(f"{u.get('name')}：控制脚本设置 EMCON "
                      f"雷达 {em.get('radar')} / 声呐 {em.get('sonar')} / "
                      f"OECM {em.get('oecm')}", units=[u])
            if hasattr(self, "map_view"):
                self.map_view.update()
            return True
        if typ == "rtb":
            home = self._home_xy(u)
            if not home:
                self._log(f"{u.get('name')}：控制脚本要求返航，但没有母基地",
                          units=[u])
                return False
            orders = [{"mode": "rtb", "home": home,
                       "speed_mps": self._default_speed(u)}]
        elif typ == "hold":
            orders = [{"mode": "hold"}]
        elif typ == "auto_engage":
            orders = [{"mode": "auto_engage",
                       "max_range_m": self._best_weapon_range(u),
                       "cooldown_s": 5.0}]
        elif typ == "patrol":
            try:
                radius_km = max(1.0, float(action.get("radius_km", 30.0)))
            except (TypeError, ValueError):
                radius_km = 30.0
            orders = [{"mode": "patrol", "center": list(u["pos"]),
                       "radius_m": radius_km * 1000.0, "direction": 1.0,
                       "speed_mps": self._default_speed(u),
                       "max_range_m": self._best_weapon_range(u),
                       "cooldown_s": 5.0}]
        else:
            self._log(f"{u.get('name')}：控制脚本动作无法执行（{typ or '未知'}）",
                      units=[u])
            return False
        if self._is_group_follower(u):
            self._detach_group_member(u)
        self._set_unit_script(u, orders, force=True)
        return True

    def _process_script_rules(self, u):
        rules = u.get("script_rules")
        if not isinstance(rules, list) or not rules:
            return False
        context = self._script_rule_context(u, rules)
        for rule in rules:
            if not isinstance(rule, dict):
                continue
            if not rule.get("enabled", True):
                rule["active"] = False
                continue
            if rule.get("once", True) and rule.get("fired"):
                continue
            if not scripting.conditions_match(rule.get("when"), context):
                rule["active"] = False
                continue
            if rule.get("active"):
                continue
            applied = self._apply_script_rule_action(u, rule)
            if applied:
                if rule.get("once", True):
                    rule["fired"] = True
                else:
                    rule["active"] = True
                self._log(
                    f"{u.get('name')}：控制脚本「{rule.get('name') or '未命名'}」触发",
                    units=[u])
                self._refresh_info()
                return True
            # 动作执行失败也标记，避免每帧重复刷日志。
            if rule.get("once", True):
                rule["fired"] = True
            else:
                rule["active"] = True
            return False
        return False

    def _auto_rtb_if_out_of_ammo(self, shooter):
        if not self._unit_ammo_exhausted(shooter):
            return False
        sc = shooter.get("script") or {}
        orders = sc.get("orders") or []
        idx = int(sc.get("index", 0) or 0)
        if shooter.get("state") == "rtb" or (
                idx < len(orders)
                and isinstance(orders[idx], dict)
                and orders[idx].get("mode") == "rtb"):
            return False
        home = self._home_xy(shooter)
        if not home:
            self._log(f"{shooter.get('name')} 弹药耗尽，但没有母基地，无法返航",
                      units=[shooter])
            return False
        if self._is_group_follower(shooter):
            self._detach_group_member(shooter)
        self._set_unit_script(
            shooter, [{"mode": "rtb", "home": home,
                       "speed_mps": self._default_speed(shooter)}])
        base = self._base_by_id(shooter.get("home_base"))
        self._log(
            f"{shooter.get('name')} 弹药耗尽，自动脱离返航"
            + (f" → {base.get('name')}" if base else ""),
            units=[shooter])
        return True

    def _handle_fire(self, ev: dict):
        shooter = next((x for x in self.deployed_units
                        if x.get("uid") == ev.get("unit")), None)
        if shooter is None:
            shooter = next((b for b in self.bases
                            if b.get("id") == ev.get("unit")), None)
        target = self._find_target(ev.get("target"))
        wid = ev.get("weapon")
        wd = self.weapons_by_id.get(wid, {})
        if shooter is None:
            return
        range_m = float(ev.get("range_m", 0.0) or 0.0)
        if (target is not None and target.get("state") != "dead"
                and wd.get("kind") == "sam"
                and aircombat.is_air_target(target)):
            d = geo.haversine_m(float(shooter.get("lat", 0.0)),
                                float(shooter.get("lon", 0.0)),
                                float(target.get("lat", 0.0)),
                                float(target.get("lon", 0.0)))
            if not self._ad_sam_fire_allowed(shooter, target, wd, d):
                return
            if range_m <= 0.0:
                range_m = d
        stats = getattr(self, "stats", None)
        if stats is not None:
            shots = stats.setdefault("shots", {})
            shots[wid] = int(shots.get(wid, 0)) + 1
        for w in shooter.get("weapons", []):
            if w.get("weapon") == wid and int(w.get("count", 0)) > 0:
                w["count"] = int(w["count"]) - 1
                break
        self._auto_rtb_if_out_of_ammo(shooter)
        if target is None:
            self._log(f"{shooter.get('name')} 发射 {wd.get('name', wid)} "
                      f"→ 目标 {ev.get('target')}", units=[shooter])
            return
        if target.get("state") == "dead":
            return
        # 非空中目标的占位损伤模型：pk × min(1, 弹头质量/150kg)
        # 空中目标在 _apply_fire_damage 中改用隐身未命中概率 + 空中毁伤模型。
        pk = self._weapon_hit_pk(wd)
        dmg = pk * min(1.0, float(wd.get("warhead_kg", 50.0)) / 150.0)
        if wd.get("kind") in ANIMATED_WEAPON_KINDS:
            self._spawn_projectile(shooter, target, wid, wd, dmg, range_m)
            self._log(
                f"{shooter.get('name')} 发射 {wd.get('name', wid)} → "
                f"{target.get('name')}（{range_m / 1000.0:.0f} km，飞行中）",
                units=[shooter])
            return
        self._apply_fire_damage(shooter, target, wid, wd, dmg, range_m)

    def _spawn_projectile(self, shooter, target, wid, wd, dmg, range_m):
        self._projectile_counter += 1
        speed = float(wd.get("speed_mps", 0.0) or 0.0)
        if speed <= 0.0:
            speed = 600.0
        p = {
            "id": f"missile_{self._projectile_counter}",
            "shooter_uid": shooter.get("uid") or shooter.get("id"),
            "shooter_name": shooter.get("name", "?"),
            "shooter_nation": shooter.get("nation", ""),
            "target_uid": target.get("uid") or target.get("id"),
            "weapon": wid,
            "weapon_name": wd.get("name", wid),
            "kind": wd.get("kind", ""),
            "lat": float(shooter.get("lat", 0.0)),
            "lon": float(shooter.get("lon", 0.0)),
            "launch_lat": float(shooter.get("lat", 0.0)),
            "launch_lon": float(shooter.get("lon", 0.0)),
            "target_lat": float(target.get("lat", 0.0)),
            "target_lon": float(target.get("lon", 0.0)),
            "speed_mps": speed,
            "damage": float(dmg),
            "range_m": float(range_m),
            "alt_m": float(PROJECTILE_ALT_M.get(wd.get("kind", ""), 1000.0)),
            "is_projectile": True,
        }
        self.projectiles.append(p)
        self.map_view.update()

    def _apply_fire_damage(self, shooter, target, wid, wd, dmg, range_m,
                           shooter_name=None, impact=False):
        if target is None or target.get("state") == "dead":
            return
        by_name = shooter.get("name") if shooter is not None else (
            shooter_name or "?")
        stats = getattr(self, "stats", None)
        air_note = ""
        dp_note = ""
        if aircombat.is_air_target(target) and self._aircraft_damage_enabled():
            miss, hit = aircombat.hit_chance(target, self._weapon_hit_pk(wd))
            rcs = aircombat.rcs_of(target)
            rcs_txt = f"{rcs:g}" if rcs is not None else "—"
            if random.random() >= hit:
                if stats is not None:
                    misses = stats.setdefault("misses", {})
                    misses[wid] = int(misses.get(wid, 0)) + 1
                self._log(
                    f"{by_name} 的 {wd.get('name', wid)} 未命中 "
                    f"{target.get('name')}（{range_m / 1000.0:.0f} km）"
                    f" · 隐身未命中概率 {miss * 100:.0f}%"
                    f" · 最终命中率 {hit * 100:.0f}% · RCS {rcs_txt} m²",
                    units=[x for x in (shooter, target) if x is not None])
                return
            dmg = aircombat.damage_on_hit(target, wd)
            if aircombat.is_small_fighter(target):
                air_note = (
                    f" · 小型战斗机命中即 100% 损毁"
                    f"（隐身未命中概率 {miss * 100:.0f}%，"
                    f"命中率 {hit * 100:.0f}%，RCS {rcs_txt} m²）")
            else:
                air_note = (f" · RCS {rcs_txt} m²，隐身未命中概率 "
                            f"{miss * 100:.0f}%，命中率 {hit * 100:.0f}%")
        if target.get("is_subtarget") and float(target.get("max_dp", 0.0) or 0.0) > 0.0:
            max_dp = float(target.get("max_dp"))
            old_dmg = float(target.get("damage", 0.0) or 0.0)
            old_dp = float(target.get("dp", max_dp * (1.0 - old_dmg)) or 0.0)
            warhead = float(wd.get("warhead_kg", 0.0) or 0.0)
            dp_dmg = warhead * self._weapon_hit_pk(wd)
            if dp_dmg <= 0.0:
                dp_dmg = max(0.0, dmg * max_dp)
            new_dp = max(0.0, old_dp - dp_dmg)
            target["dp"] = new_dp
            dmg = (old_dp - new_dp) / max_dp
            dp_note = f" · DP {new_dp:.0f}/{max_dp:.0f}"
        target["damage"] = min(1.0, float(target.get("damage", 0.0)) + dmg)
        target["systems"] = max(0.0, 1.0 - target["damage"])
        if stats is not None:
            dmgstats = stats.setdefault("damage", {})
            dmgstats[wid] = float(dmgstats.get(wid, 0.0)) + dmg
        if impact:
            text = (f"{by_name} 的 {wd.get('name', wid)} 命中 "
                    f"{target.get('name')}（{range_m / 1000.0:.0f} km）"
                    f" → 损伤 {target['damage'] * 100:.1f}%{dp_note}{air_note}")
        else:
            text = (f"{by_name} 发射 {wd.get('name', wid)} 攻击 "
                    f"{target.get('name')}（{range_m / 1000.0:.0f} km）"
                    f" → 损伤 {target['damage'] * 100:.1f}%{dp_note}{air_note}")
        log_units = [x for x in (shooter, target) if x is not None]
        self._log(text, units=log_units)
        if target["damage"] >= 1.0 and target.get("state") != "dead":
            target["state"] = "dead"
            self._log(f"{target.get('name')} 被击毁", units=[target])
            if stats is not None:
                stats.setdefault("losses", []).append({
                    "time": self._sim_stamp(),
                    "name": target.get("name", "?"),
                    "nation": target.get("nation", ""),
                    "category": target.get("category", ""),
                    "by": by_name,
                    "weapon": wd.get("name", wid),
                    "weapon_id": wid,
                })
            if (self.selected_unit is target or self.selected_base is target
                    or (target.get("is_subtarget")
                        and self.selected_base is not None
                        and target.get("base_id") == self.selected_base.get("id"))):
                self._refresh_info()

    def _advance_interceptors(self, dt_sim):
        """推进拦截弹；命中后来袭弹丸，未命中则拦截弹自毁。"""
        if dt_sim <= 0.0 or not getattr(self, "projectiles", None):
            return False
        interceptors = [p for p in self.projectiles if p.get("intercept")]
        if not interceptors:
            return False
        by_id = {p.get("id"): p for p in self.projectiles}
        keep = [p for p in self.projectiles
                if not p.get("intercept") and not p.get("intercepted")]
        changed = False
        stats = getattr(self, "stats", None)
        for p in interceptors:
            target = by_id.get(p.get("target_uid"))
            if (target is None or target.get("intercepted")
                    or not target.get("is_projectile")):
                changed = True
                continue
            tlat = float(target.get("lat", 0.0))
            tlon = float(target.get("lon", 0.0))
            p["target_lat"] = tlat
            p["target_lon"] = tlon
            lat = float(p.get("lat", 0.0))
            lon = float(p.get("lon", 0.0))
            d = geo.haversine_m(lat, lon, tlat, tlon)
            speed = float(p.get("speed_mps", 600.0) or 600.0)
            step = speed * dt_sim
            if d <= step or d <= 1.0:
                pk = float(p.get("intercept_pk", 0.5) or 0.5)
                ok = random.random() < pk
                if stats is not None:
                    ic = stats.setdefault("intercepts", {
                        "launched": 0, "success": 0, "failure": 0,
                    })
                    key = "success" if ok else "failure"
                    ic[key] = int(ic.get(key, 0)) + 1
                if ok:
                    target["intercepted"] = True
                    self._log(
                        f"{p.get('shooter_name', '?')} 的 "
                        f"{p.get('weapon_name', p.get('weapon', '?'))} 拦截成功："
                        f"击落 {target.get('weapon_name', '来袭导弹')}"
                        f"（{target.get('shooter_name', '?')} 发射）")
                else:
                    self._log(
                        f"{p.get('shooter_name', '?')} 的 "
                        f"{p.get('weapon_name', p.get('weapon', '?'))} 拦截失败："
                        f"{target.get('weapon_name', '来袭导弹')} 继续飞行")
                changed = True
                continue
            aim_lat, aim_lon = tlat, tlon
            th = target.get("heading_deg")
            if th is None and target.get("target_lat") is not None:
                th = (math.degrees(math.atan2(
                    float(target.get("target_lon", 0.0)) - tlon,
                    float(target.get("target_lat", 0.0)) - tlat)) + 360.0) % 360.0
            tv = max(0.0, float(target.get("speed_mps", 0.0) or 0.0))
            if th is not None and tv > 0.0:
                coslat = max(1e-6, math.cos(math.radians(lat)))
                rx = (tlon - lon) * 111320.0 * coslat
                ry = (tlat - lat) * 111320.0
                rad = math.radians(float(th))
                vx = tv * math.sin(rad)
                vy = tv * math.cos(rad)
                A = speed * speed - (vx * vx + vy * vy)
                B = -2.0 * (rx * vx + ry * vy)
                C = -(rx * rx + ry * ry)
                disc = B * B - 4.0 * A * C
                t_lead = None
                if disc >= 0.0:
                    if abs(A) < 1e-6:
                        if abs(B) > 1e-9:
                            t_lead = -C / B
                    else:
                        sq = math.sqrt(disc)
                        roots = ((-B + sq) / (2.0 * A),
                                 (-B - sq) / (2.0 * A))
                        pos = [r for r in roots if r > 0.0]
                        if pos:
                            t_lead = min(pos)
                if t_lead is None or t_lead <= 0.0 or t_lead > 600.0:
                    t_lead = d / max(speed, 1.0)
                lead_x = rx + vx * t_lead
                lead_y = ry + vy * t_lead
                aim_lat = lat + lead_y / 111320.0
                aim_lon = lon + lead_x / (111320.0 * coslat)
            d_aim = geo.haversine_m(lat, lon, aim_lat, aim_lon)
            if d_aim <= 1.0:
                p["lat"] = aim_lat
                p["lon"] = aim_lon
            else:
                frac = min(1.0, step / d_aim)
                p["lat"] = lat + (aim_lat - lat) * frac
                p["lon"] = lon + (aim_lon - lon) * frac
                p["heading_deg"] = (math.degrees(
                    math.atan2(aim_lon - lon, aim_lat - lat)) + 360.0) % 360.0
            keep.append(p)
            changed = True
        self.projectiles[:] = [p for p in keep if not p.get("intercepted")]
        if changed:
            self.map_view.update()
        return changed

    def _advance_projectiles(self, dt_sim):
        if dt_sim <= 0.0 or not getattr(self, "projectiles", None):
            return
        self._advance_interceptors(dt_sim)
        if not self.projectiles:
            return
        in_flight_interceptors = [p for p in self.projectiles
                                  if p.get("intercept")]
        normal_projectiles = [p for p in self.projectiles
                              if not p.get("intercept")]
        by_uid = {u.get("uid"): u for u in self.deployed_units}
        for b in self.bases:
            by_uid[b.get("id")] = b
            for st in b.get("subtargets") or []:
                by_uid[st.get("id")] = st
        remain = []
        changed = False
        for p in normal_projectiles:
            target = by_uid.get(p.get("target_uid"))
            if target is None or target.get("state") in ("dead", "disabled"):
                changed = True
                continue
            tlat = float(target.get("lat", 0.0))
            tlon = float(target.get("lon", 0.0))
            p["target_lat"] = tlat
            p["target_lon"] = tlon
            lat = float(p.get("lat", 0.0))
            lon = float(p.get("lon", 0.0))
            d = geo.haversine_m(lat, lon, tlat, tlon)
            speed = float(p.get("speed_mps", 600.0) or 600.0)
            step = speed * dt_sim
            if d <= step or d <= 1.0:
                wid = p.get("weapon")
                wd = self.weapons_by_id.get(wid, {})
                shooter = by_uid.get(p.get("shooter_uid"))
                self._apply_fire_damage(
                    shooter, target, wid, wd,
                    float(p.get("damage", 0.0)), d,
                    shooter_name=p.get("shooter_name"), impact=True)
                changed = True
                continue
            frac = step / d
            p["lat"] = lat + (tlat - lat) * frac
            p["lon"] = lon + (tlon - lon) * frac
            p["heading_deg"] = (math.degrees(math.atan2(tlon - lon, tlat - lat))
                                + 360.0) % 360.0
            remain.append(p)
            changed = True
        self.projectiles[:] = remain + in_flight_interceptors
        if changed:
            self.map_view.update()

    # ---------------- 日志 ----------------
    def _sim_stamp(self):
        return self.base_time.addSecs(int(self.sim_seconds)).toString("HH:mm:ss")

    def _log(self, text: str, units=None):
        stamp = self._sim_stamp()
        self.log_view.append(f"<span style='color:#6b7785'>[{stamp}]</span>"
                             f" <span style='color:#c7d0da'>{text}</span>")
        if not units:
            return
        if isinstance(units, dict):
            units = [units]
        for u in units:
            if not isinstance(u, dict):
                continue
            key = u.get("uid") or u.get("id")
            if not key:
                continue
            lines = self.unit_logs.setdefault(key, [])
            lines.append(f"[{stamp}] {text}")
            if len(lines) > 500:
                del lines[:len(lines) - 500]

    def _open_about_dialog(self):
        mode = "打包版" if IS_FROZEN else "源码模式"
        dlg = QDialog(self)
        dlg.setWindowTitle(f"关于 {APP_NAME}")
        dlg.resize(650, 430)
        lay = QVBoxLayout(dlg)
        text = f"""
        <div style='line-height:165%'>
        <h2 style='margin-top:0'>{APP_NAME} v{VERSION}</h2>
        <span style='color:#8fb3d9'>{APP_SUBTITLE}</span><br><br>
        <span style='color:#7d8894'>制作</span>  {AUTHOR}<br>
        <span style='color:#7d8894'>AI 协助</span>  {ASSISTANT}<br>
        <span style='color:#7d8894'>Bilibili</span>  {BILIBILI}<br><br>
        <span style='color:#7d8894'>构建日期</span>  {BUILD_DATE}<br>
        <span style='color:#7d8894'>运行方式</span>  {mode}<br>
        <span style='color:#7d8894'>用户数据</span>  {USER_ROOT}<br>
        <span style='color:#7d8894'>存档目录</span>  {SAVE_DIR}<br>
        <span style='color:#7d8894'>缓存目录</span>  {CACHE_DIR}<br><br>
        <b>版本更新</b><br>
        程序会在启动时到 GitHub 查询最新 Release；也可在“帮助 → 检查更新...”
        手动检查。Windows 自动下载并替换重启，Android 下载 APK 后调用系统安装器。
        用户数据、存档和缓存放在独立目录，更新版本不会清空。<br>
        <a href='{GITHUB_URL}/releases'>{GITHUB_URL}/releases</a>
        </div>
        """
        lab = QLabel(text)
        lab.setTextFormat(Qt.RichText)
        lab.setWordWrap(True)
        lab.setOpenExternalLinks(True)
        lay.addWidget(lab)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok)
        buttons.button(QDialogButtonBox.Ok).setText("关闭")
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        lay.addWidget(buttons)
        dlg.exec()

    def _sync_player_side_ui(self):
        if self._player_side_action is not None:
            self._player_side_action.setText(
                f"玩家阵营：{self.player_nation}（切换）")
        if hasattr(self, "_update_status_strip"):
            self._update_status_strip()
        if hasattr(self, "_refresh_info") and getattr(self, "selected_unit", None) is not None:
            self._refresh_info()

    def _set_player_nation(self, nation: str, *, log: bool = True):
        if nation not in ("CN", "US", "RU"):
            return
        if nation == self.player_nation:
            return
        self.player_nation = nation
        self._attack_attacker = None
        self._attack_target = None
        self._sync_player_side_ui()
        if log:
            self._log(f"玩家阵营切换为 {nation}；攻击上下文已清空")

    def _toggle_player_nation(self):
        if getattr(self, "online_room", None) is not None:
            self._log("联机房间中玩家阵营固定，不能切换")
            return
        order = ("CN", "US", "RU")
        nxt = order[(order.index(self.player_nation) + 1) % len(order)]
        self._set_player_nation(nxt)

    def _menu_action(self, text: str):
        self._log(f"菜单指令：{text}（未连接仿真）")

    # ---------------- 单位指令 ----------------
    def _best_weapon_range(self, u: dict) -> float:
        best = 0.0
        for w in u.get("weapons", []):
            wd = self.weapons_by_id.get(w.get("weapon"))
            if wd:
                best = max(best, float(wd.get("range_max_m", 0.0)))
        return best or 100000.0

    @staticmethod
    def _default_speed(u: dict) -> float:
        perf = u.get("performance", {})
        spd = (perf.get("cruise_speed_mps") or perf.get("max_speed_mps")
               or (perf.get("max_speed_kmh", 20.0) / 3.6))
        try:
            return float(spd) or 10.0
        except (TypeError, ValueError):
            return 10.0

    def _home_xy(self, u: dict):
        b = next((x for x in self.bases if x["id"] == u.get("home_base")), None)
        if b is None:
            return None
        lat = float(b["lat"]) + 0.22
        lon = float(b["lon"])
        return list(geo.to_xy(lat, lon, self.ref_lat, self.ref_lon))

    def _set_unit_script(self, u: dict, orders: list, mission_id=None,
                         force=False):
        if u is not None and not force and not self._online_can_control(u):
            self._log("联机房间：只能操作己方单位", units=[u])
            return
        if u.get("standby") and orders and orders[0].get("mode") != "hold":
            base = self._base_by_id(u.get("home_base"))
            if base is not None:
                if (u.get("category") in basemod.AIR_CATS
                        and not self._base_air_ops_available(base)):
                    self._log(f"{u.get('name')}：{base.get('name')} 跑道已毁，"
                              f"无法起飞", units=[u])
                    return
                if (u.get("category") in basemod.SHIP_CATS
                        and not self._base_port_available(base)):
                    self._log(f"{u.get('name')}：{base.get('name')} 港口已毁，"
                              f"无法出港", units=[u])
                    return
            if (u.get("category") in basemod.SHIP_CATS
                    and hasattr(self, "_sail_unit")):
                self._sail_unit(u)
            else:
                u["standby"] = False
                if hasattr(self, "_refresh_unit_list_marker"):
                    self._refresh_unit_list_marker(u)
                self._log(f"{u.get('name')} 自动出动", units=[u])
        u.pop("standby_on_arrival", None)
        u.pop("rearm_on_arrival", None)
        if mission_id is None and hasattr(self, "missions"):
            uid = u.get("uid")
            for m in list(self.missions):
                if uid in m.get("units", []):
                    m["units"] = [x for x in m["units"] if x != uid]
                    if not m["units"]:
                        if m in self.missions:
                            self.missions.remove(m)
        u["script"] = {"orders": orders, "index": 0}
        u["mission"] = mission_id
        state = {"cruise": "cruise", "orbit": "orbit", "patrol": "orbit",
                 "follow": "follow", "auto_engage": "auto_engage",
                 "attack": "engage", "rtb": "rtb", "hold": "idle"}.get(
                     orders[0].get("mode"), "idle")
        u["state"] = state
        self._log(f"{u.get('name')}：行为 {orders[0].get('mode')}", units=[u])
        self._refresh_info()
        self._sync_route()
        self.map_view.update()

    def _order(self, text: str):
        u = self.selected_unit
        if u is not None and not self._online_can_control(u):
            self._log("联机房间：只能操作己方单位", units=[u])
            return
        if text == "攻击":
            self._open_weapon_allocation_dialog()
            return
        if text == "静默":
            if u is None:
                self._log("请先选中一个单位")
                return
            u["silent"] = not u.get("silent", False)
            self._log(f"{u.get('name')}：静默 {'开' if u['silent'] else '关'}",
                      units=[u])
            self._refresh_info()
            return
        if u is None:
            self._log(f"指令「{text}」：请先选中一个单位")
            return
        spd = self._default_speed(u)
        if text == "航线":
            self.placing_unit_type = None
            self.placing_nation = None
            self._wp_unit = u
            self._wp_xy = []
            self.map_view.waypoint_mode = True
            self.map_view.waypoints = []
            self._log("航线：左键点击地图添加航路点，Enter 完成，Esc 取消", units=[u])
            self.statusBar().showMessage("航线模式：左键添加航路点")
        elif text == "自动交战":
            self._set_unit_script(u, [{"mode": "auto_engage",
                                       "max_range_m": self._best_weapon_range(u),
                                       "cooldown_s": 5.0}])
        elif text == "巡逻":
            self._set_unit_script(u, [{
                "mode": "orbit", "center": list(u["pos"]),
                "radius_m": 30000.0, "direction": 1.0,
                "speed_mps": spd, "turns": 3}])
        elif text == "返航":
            home = self._home_xy(u)
            if home:
                self._set_unit_script(u, [{"mode": "rtb", "home": home,
                                           "speed_mps": spd}])
            else:
                self._log("没有母基地，无法返航", units=[u])
        elif text == "速度/高度":
            self._open_speed_alt_dialog()
        elif text == "编队":
            self._open_group_dialog()
        elif text == "ROE":
            u["roe"] = "hold" if u.get("roe") == "free" else "free"
            self._log(f"{u.get('name')}：ROE = {u['roe']}", units=[u])
        else:
            self._log(f"未知指令：{text}")

    def _open_custom_mode_dialog(self):
        if getattr(self, "online_room", None) is not None:
            self._log("联机房间中不能使用自定义放置模式")
            return
        dlg = QDialog(self)
        dlg.setWindowTitle("自定义模式 · 放置单位")
        form = QFormLayout(dlg)

        side = QComboBox()
        side.addItem("己方 (CN · 红)", "CN")
        side.addItem("敌方 (US · 蓝)", "US")
        form.addRow("阵营", side)

        search = QLineEdit()
        search.setPlaceholderText("搜索单位...")
        form.addRow("搜索", search)

        lst = QListWidget()
        for u in self.units:
            item = QListWidgetItem(f"{u.get('name')}  ·  {u.get('category')}")
            item.setData(Qt.UserRole, u)
            lst.addItem(item)
        form.addRow("单位类型", lst)

        def filter_list(text):
            t = text.strip().lower()
            for i in range(lst.count()):
                it = lst.item(i)
                it.setHidden(t not in it.text().lower())
        search.textChanged.connect(filter_list)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        form.addRow(buttons)

        if dlg.exec() == QDialog.Accepted:
            cur = lst.currentItem()
            if cur is None:
                self._log("自定义模式：未选择单位类型")
                return
            u = cur.data(Qt.UserRole)
            self.placing_unit_type = u
            self.placing_nation = side.currentData()
            self.map_view.waypoint_mode = False
            self.map_view.waypoints = []
            self._wp_unit = None
            self._log(f"自定义模式：{u.get('name')}（{side.currentText()}）"
                      f" — 左键点击地图放置，Esc 退出")
            self.statusBar().showMessage("放置模式：左键点击地图放置单位，Esc 退出")

    def _open_weapon_allocation_dialog(self):
        selected = self.selected_unit or self.selected_base
        attacker = getattr(self, "_attack_attacker", None)
        target = getattr(self, "_attack_target", None)
        if attacker is not None and attacker.get("state") in ("dead", "disabled"):
            attacker = None
        if target is not None and target.get("state") in ("dead", "disabled"):
            target = None
        if target is not None:
            if attacker is None:
                self._log("武器分配：请先选择己方单位作为攻击方")
                return
            u = attacker
        elif (selected is not None
              and selected.get("state") not in ("dead", "disabled")):
            u = selected
        elif attacker is not None:
            u = attacker
            target = None
        else:
            self._log("武器分配：请先选中一个单位或基地")
            return
        if not u.get("weapons"):
            self._log("武器分配：该单位/基地没有可用武器")
            return
        if not self._online_can_control(u):
            self._log("联机房间：只能操作己方单位")
            return
        is_base_attacker = u.get("uid") is None
        if is_base_attacker and not self._base_launchers_available(u):
            self._log("武器分配：该基地发射架已毁，无法开火")
            return
        enemies = [o for o in self.deployed_units
                   if o is not u and o.get("nation") != u.get("nation")
                   and o.get("state") not in ("dead", "disabled")
                   and not o.get("standby")]
        enemy_bases = [b for b in self.bases
                       if b.get("nation") != u.get("nation")
                       and b.get("state") not in ("dead", "disabled")]

        weapon_master = []
        for w in u.get("weapons", []):
            wd = self.weapons_by_id.get(w.get("weapon"))
            if not wd or int(w.get("count", 0)) <= 0:
                continue
            wid = w.get("weapon")
            weapon_master.append({
                "id": wid,
                "label": (f"{wd.get('name', wid)} ×{w.get('count')}   "
                          f"{float(wd.get('range_max_m', 0)) / 1000:.0f} km  "
                          f"PK {wd.get('pk')}"),
                "domains": weapon_domains(wid, wd),
            })
        target_master = []
        for o in enemies:
            d = geo.haversine_m(float(u["lat"]), float(u["lon"]),
                                float(o["lat"]), float(o["lon"]))
            dom = target_domain(o, False)
            target_master.append({
                "id": o.get("uid"),
                "label": f"{o.get('name')}  ({o.get('nation')}) · {d / 1000:.0f} km",
                "domains": {dom} if dom else set(),
                "distance_m": d,
            })
        for b in enemy_bases:
            d = geo.haversine_m(float(u["lat"]), float(u["lon"]),
                                float(b["lat"]), float(b["lon"]))
            target_master.append({
                "id": b.get("id"),
                "label": (f"[基地] {b.get('name')}  ({b.get('nation')}) · "
                          f"{d / 1000:.0f} km"),
                "domains": {target_domain(b, True)},
                "distance_m": d,
            })
            for st in b.get("subtargets") or []:
                if st.get("state") in ("dead", "disabled"):
                    continue
                ds = geo.haversine_m(
                    float(u["lat"]), float(u["lon"]),
                    float(st.get("lat", 0.0)), float(st.get("lon", 0.0)))
                target_master.append({
                    "id": st.get("id"),
                    "label": (
                        f"[基地设施] {st.get('name')}  ({st.get('nation')}) · "
                        f"{ds / 1000:.0f} km · {infra.target_status_text(st)}"),
                    "domains": {target_domain(st, True)},
                    "distance_m": ds,
                })
        if is_base_attacker:
            base_range_max = 0.0
            for w in u.get("weapons", []):
                wd = self.weapons_by_id.get(w.get("weapon"))
                if wd and int(w.get("count", 0) or 0) > 0:
                    base_range_max = max(
                        base_range_max, float(wd.get("range_max_m", 0.0)))
            target_master = [
                row for row in target_master
                if self._weapon_target_distance(u, row["id"]) <= base_range_max
            ]
        target_master.sort(key=lambda row: (row.get("distance_m", float("inf")),
                                            row["label"]))
        w_by_id = {row["id"]: row for row in weapon_master}
        t_by_id = {row["id"]: row for row in target_master}
        # 每次打开攻击选项都从“无筛选”开始，不继承上一次选中的武器/目标。
        target_preset = None

        dlg = QDialog(self)
        dlg.setWindowTitle("武器分配 · Weapon Allocation")
        dlg.resize(920, 560)
        root = QVBoxLayout(dlg)
        cols = QHBoxLayout()
        root.addLayout(cols, 1)

        left = QVBoxLayout()
        left.addWidget(QLabel("攻击单位/基地 (Attacking unit/base)"))
        unit_list = QListWidget()
        unit_list.addItem(f"{u.get('name')}  ({u.get('category')})")
        unit_list.setMaximumHeight(140)
        left.addWidget(unit_list)
        left.addStretch(1)
        cols.addLayout(left, 1)

        mid = QVBoxLayout()
        mid.addWidget(QLabel("可用武器 (Suitable weapons)"))
        wlist = QListWidget()
        mid.addWidget(wlist, 1)
        wdetail = QLabel("—")
        wdetail.setWordWrap(True)
        wdetail.setMinimumHeight(42)
        mid.addWidget(wdetail)

        mid.addWidget(QLabel("可选目标 (Selectable targets · 按距离升序)"))
        tlist = QListWidget()
        mid.addWidget(tlist, 1)
        filter_label = QLabel("筛选：无（选择弹药或目标后自动筛选）")
        filter_label.setWordWrap(True)
        filter_label.setStyleSheet("color:#8fb3d9;")
        mid.addWidget(filter_label)

        def available_for(wid):
            return self._weapon_available_for(u, wid)

        cnt = QSpinBox()
        cnt.setRange(1, 1)
        cnt.setValue(1)
        cnt.setEnabled(False)
        row = QHBoxLayout()
        row.addWidget(QLabel("分配数量"))
        row.addWidget(cnt)
        b_clear = QPushButton("清除筛选")
        row.addWidget(b_clear)
        row.addStretch(1)
        mid.addLayout(row)
        cols.addLayout(mid, 2)

        right = QVBoxLayout()
        right.addWidget(QLabel("当前已分配 (Allocated)"))
        alloc = QListWidget()
        sc = u.get("script") or {}
        orders = sc.get("orders", [])
        idx = sc.get("index", 0)
        for o in orders[idx:]:
            if o.get("mode") == "attack":
                wd = self.weapons_by_id.get(o.get("weapon"), {})
                tgt = self._find_target(o.get("target"))
                alloc.addItem(f"{wd.get('name', o.get('weapon'))} → "
                              f"{tgt.get('name') if tgt else o.get('target')} "
                              f"×{o.get('count', 1)}")
        right.addWidget(alloc, 1)
        cols.addLayout(right, 1)

        sel = {"wid": None, "tid": None}

        def matches(dom, active):
            if not dom or not active:
                return True
            return bool(dom & active)

        def refresh_lists():
            w_scroll = wlist.verticalScrollBar().value()
            t_scroll = tlist.verticalScrollBar().value()
            wdom = w_by_id.get(sel["wid"], {}).get("domains", set())
            tdom = t_by_id.get(sel["tid"], {}).get("domains", set())
            wvis = [row for row in weapon_master
                    if sel["tid"] is None or matches(row["domains"], tdom)]
            tvis = [row for row in target_master
                    if sel["wid"] is None or matches(row["domains"], wdom)]
            if sel["wid"] is not None and not any(r["id"] == sel["wid"] for r in wvis):
                sel["wid"] = None
                wvis = [row for row in weapon_master
                        if sel["tid"] is None or matches(row["domains"], tdom)]
            if sel["tid"] is not None and not any(r["id"] == sel["tid"] for r in tvis):
                sel["tid"] = None
                tvis = [row for row in target_master
                        if sel["wid"] is None or matches(row["domains"], wdom)]

            wlist.blockSignals(True)
            wlist.clear()
            wrow = -1
            for i, r in enumerate(wvis):
                it = QListWidgetItem(r["label"])
                it.setData(Qt.UserRole, r["id"])
                wlist.addItem(it)
                if r["id"] == sel["wid"]:
                    wrow = i
            if not wvis:
                wlist.addItem("（没有匹配当前目标的弹药）")
                wlist.setCurrentRow(-1)
            else:
                wlist.setCurrentRow(wrow)
            wlist.blockSignals(False)

            tlist.blockSignals(True)
            tlist.clear()
            trow = -1
            for i, r in enumerate(tvis):
                it = QListWidgetItem(r["label"])
                it.setData(Qt.UserRole, r["id"])
                tlist.addItem(it)
                if r["id"] == sel["tid"]:
                    trow = i
            if not tvis:
                tlist.addItem("（没有匹配当前弹药的敌方目标）")
                tlist.setCurrentRow(-1)
            else:
                tlist.setCurrentRow(trow)
            tlist.blockSignals(False)
            # clear()/addItem() 会把滚动条重置到顶部；恢复用户当前的滚动位置。
            wlist.verticalScrollBar().setValue(w_scroll)
            tlist.verticalScrollBar().setValue(t_scroll)

            parts = []
            if sel["wid"]:
                row = w_by_id.get(sel["wid"], {})
                wd = self.weapons_by_id.get(sel["wid"], {})
                parts.append(f"弹药 {wd.get('name', sel['wid'])}"
                             f"（{domains_label(row.get('domains', set()))}）")
            if sel["tid"]:
                row = t_by_id.get(sel["tid"], {})
                parts.append(f"目标 {row.get('label', sel['tid'])}")
            filter_label.setText(
                "筛选：" + (" → ".join(parts) if parts
                          else "无（选择弹药或目标后自动筛选）"))
            show_wdetail()
            sync_count()

        def show_wdetail():
            cur = wlist.currentItem()
            if cur is None or cur.data(Qt.UserRole) is None:
                wdetail.setText("—")
                return
            wid = cur.data(Qt.UserRole)
            wd = self.weapons_by_id.get(wid, {})
            avail = available_for(wid)
            wdetail.setText(
                f"WCS: {u.get('wcs', {}).get('air', 'free')}    "
                f"kind: {wd.get('kind')}    guidance: "
                f"{', '.join(wd.get('guidance', []))}    warhead: "
                f"{wd.get('warhead_kg')} kg    {wd.get('notes', '')}"
                f"    | 可分配 {avail}")

        def sync_count():
            cur = wlist.currentItem()
            if cur is None or cur.data(Qt.UserRole) is None:
                cnt.setRange(1, 1)
                cnt.setValue(1)
                cnt.setEnabled(False)
                return
            wid = cur.data(Qt.UserRole)
            avail = available_for(wid)
            if avail <= 0:
                cnt.setRange(1, 1)
                cnt.setValue(1)
                cnt.setEnabled(False)
            else:
                old = int(cnt.value())
                cnt.setRange(1, avail)
                cnt.setValue(max(1, min(old, avail)))
                cnt.setEnabled(True)

        def on_weapon_changed(*_):
            cur = wlist.currentItem()
            wid = cur.data(Qt.UserRole) if cur is not None else None
            sel["wid"] = wid
            if wid is not None and sel["tid"] is not None:
                wdom = w_by_id.get(wid, {}).get("domains", set())
                tdom = t_by_id.get(sel["tid"], {}).get("domains", set())
                if not matches(wdom, tdom):
                    sel["tid"] = None
            refresh_lists()

        def on_target_changed(*_):
            cur = tlist.currentItem()
            tid = cur.data(Qt.UserRole) if cur is not None else None
            sel["tid"] = tid
            if tid is not None and sel["wid"] is not None:
                tdom = t_by_id.get(tid, {}).get("domains", set())
                wdom = w_by_id.get(sel["wid"], {}).get("domains", set())
                if not matches(wdom, tdom):
                    sel["wid"] = None
            refresh_lists()

        def clear_filter():
            sel["wid"] = None
            sel["tid"] = None
            refresh_lists()

        wlist.currentItemChanged.connect(on_weapon_changed)
        tlist.currentItemChanged.connect(on_target_changed)
        b_clear.clicked.connect(clear_filter)

        def on_accept():
            wi = wlist.currentItem()
            if wi is None or wi.data(Qt.UserRole) is None:
                QMessageBox.warning(dlg, "武器分配", "请选择武器。")
                return
            wid = wi.data(Qt.UserRole)
            avail = available_for(wid)
            if avail <= 0:
                QMessageBox.warning(dlg, "武器分配", "该武器没有可分配的剩余弹药。")
                return
            n = int(cnt.value())
            if n < 1 or n > avail:
                QMessageBox.warning(dlg, "武器分配",
                                    f"分配数量不能超过可分配数量（{avail}）。")
                return
            ti = tlist.currentItem()
            if ti is None or ti.data(Qt.UserRole) is None:
                QMessageBox.warning(dlg, "武器分配", "请选择攻击目标。")
                return
            tid = ti.data(Qt.UserRole)
            wdom = w_by_id.get(wid, {}).get("domains", set())
            tdom = t_by_id.get(tid, {}).get("domains", set())
            if not matches(wdom, tdom):
                QMessageBox.warning(dlg, "武器分配",
                                    "所选弹药与目标类型不匹配。")
                return
            if is_base_attacker:
                wd = self.weapons_by_id.get(wid, {})
                tgt = self._find_target(tid)
                if tgt is not None:
                    d0 = geo.haversine_m(
                        float(u.get("lat", 0.0)), float(u.get("lon", 0.0)),
                        float(tgt.get("lat", 0.0)), float(tgt.get("lon", 0.0)))
                    if d0 > float(wd.get("range_max_m", 0.0)):
                        QMessageBox.warning(
                            dlg, "武器分配",
                            "目标超出该武器射程；基地无法机动，请选择更远射程武器。")
                        return
            elif (u.get("category") not in (basemod.AIR_CATS
                                             | basemod.SHIP_CATS)):
                wd = self.weapons_by_id.get(wid, {})
                tgt = self._find_target(tid)
                if tgt is not None:
                    d0 = geo.haversine_m(
                        float(u.get("lat", 0.0)), float(u.get("lon", 0.0)),
                        float(tgt.get("lat", 0.0)), float(tgt.get("lon", 0.0)))
                    rmax = float(wd.get("range_max_m", 0.0))
                    if d0 > rmax:
                        QMessageBox.warning(
                            dlg, "武器分配",
                            f"目标距离 {d0 / 1000.0:.0f} km，超出 "
                            f"{wd.get('name', wid)} 射程 "
                            f"{rmax / 1000.0:.0f} km。\n"
                            "地面单位不会自动接近目标；请先用航线/机动"
                            "进入射程，或选择其他目标。")
                        return
            dlg.accept()

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("分配")
        buttons.accepted.connect(on_accept)
        buttons.rejected.connect(dlg.reject)
        root.addWidget(buttons)

        refresh_lists()
        if dlg.exec() != QDialog.Accepted:
            return
        wi = wlist.currentItem()
        ti = tlist.currentItem()
        if wi is None or wi.data(Qt.UserRole) is None:
            self._log("武器分配：未选择武器")
            return
        if ti is None or ti.data(Qt.UserRole) is None:
            self._log("武器分配：未选择目标（需要敌方单位/基地）")
            return
        wid = wi.data(Qt.UserRole)
        target_uid = ti.data(Qt.UserRole)
        avail = available_for(wid)
        n = min(int(cnt.value()), avail)
        if n < 1:
            self._log("武器分配：没有可分配的剩余弹药")
            return
        wd = self.weapons_by_id.get(wid, {})
        order = {"mode": "attack", "weapon": wid, "target": target_uid,
                 "count": int(n), "cooldown_s": 5.0,
                 "speed_mps": self._default_speed(u)}
        sc = u.get("script") or {"orders": [], "index": 0}
        orders = sc.get("orders", [])
        idx = sc.get("index", 0)
        orders.insert(idx, order)
        sc["orders"] = orders
        sc["index"] = idx
        u["script"] = sc
        if u.get("standby"):
            u["standby"] = False
            if hasattr(self, "_refresh_unit_list_marker"):
                self._refresh_unit_list_marker(u)
        u["state"] = "engage"
        tgt = self._find_target(target_uid)
        self._log(f"武器分配：{u.get('name')} 使用 {wd.get('name', wid)} ×{n} "
                  f"攻击 {tgt.get('name') if tgt else target_uid}",
                  units=[u, tgt] if tgt else [u])
        self._refresh_info()
        self._sync_route()
        self.map_view.update()

    # ---------------- CMO 风格二级窗口 ----------------
    def _window_target(self):
        return self.selected_unit or self.selected_base

    def _open_sensors_window(self):
        obj = self._window_target()
        if obj is None:
            self._log("传感器窗口：请先选中一个单位")
            return
        rings = obj.get("_sensor_rings")
        if rings is None:
            rings = []
            for s in obj.get("sensors", []):
                sd = self.sensors_by_id.get(s.get("sensor"))
                if sd:
                    rings.append({"name": sd.get("name", s.get("sensor")),
                                  "kind": sd.get("kind"),
                                  "range_m": float(sd.get("reference_range_m", 0.0))})
        emcon = obj.get("emcon") or {"radar": "active", "sonar": "active",
                                     "oecm": "active"}
        kind_cn = {"radar": "雷达", "sonar": "声呐", "esm": "ESM", "ecm": "ECM",
                   "ir": "红外/光电"}
        dlg = QDialog(self)
        dlg.setWindowTitle(f"传感器 · Sensors — {obj.get('name', '')}")
        dlg.resize(660, 420)
        lay = QVBoxLayout(dlg)
        head = QLabel(
            f"<b>{obj.get('name', '')}</b>　"
            f"EMCON 雷达 {'主动' if emcon.get('radar') == 'active' else '被动'} · "
            f"声呐 {'主动' if emcon.get('sonar') == 'active' else '被动'} · "
            f"OECM {'开机' if emcon.get('oecm') == 'active' else '关机'}")
        head.setWordWrap(True)
        lay.addWidget(head)
        lst = QListWidget()
        lst.setFont(QFont("Microsoft YaHei UI", 9))
        for r in rings:
            kind = r.get("kind")
            if kind == "radar":
                status = "被动" if emcon.get("radar") == "passive" else "主动"
            elif kind == "sonar":
                status = "被动" if emcon.get("sonar") == "passive" else "主动"
            elif kind == "ecm":
                status = "开机" if emcon.get("oecm") == "active" else "关机"
            elif kind == "esm":
                status = "被动监听"
            else:
                status = "—"
            extra = ""
            if r.get("horizon_m"):
                extra = f"　对海面地平线 {float(r['horizon_m']) / 1000:.0f} km"
            lst.addItem(f"{r.get('name', '')}　[{kind_cn.get(kind, kind)}]　"
                        f"标称 {float(r.get('range_m', 0.0)) / 1000:.0f} km{extra}"
                        f"　{status}")
        if not rings:
            lst.addItem("（无传感器）")
        lay.addWidget(lst, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(dlg.reject)
        lay.addWidget(buttons)
        dlg.exec()

    def _open_weapons_window(self):
        obj = self._window_target()
        if obj is None:
            self._log("武器窗口：请先选中一个单位")
            return
        dlg = QDialog(self)
        dlg.setWindowTitle(f"武器 / 弹药 · Weapons — {obj.get('name', '')}")
        dlg.resize(720, 440)
        lay = QVBoxLayout(dlg)
        top = QLabel(f"<b>{obj.get('name', '')}</b>　"
                     f"({obj.get('category', '')}, {obj.get('nation', '')})")
        lay.addWidget(top)
        lst = QListWidget()
        lst.setFont(QFont("Microsoft YaHei UI", 9))
        for w in obj.get("weapons", []):
            wd = self.weapons_by_id.get(w.get("weapon"))
            if wd is None:
                lst.addItem(f"{w.get('weapon')} ×{w.get('count', 1)}")
                continue
            lst.addItem(
                f"{wd.get('name', w.get('weapon'))} ×{w.get('count', 1)}　"
                f"[{wd.get('kind')}]　射程 {float(wd.get('range_max_m', 0)) / 1000:.0f} km　"
                f"PK {wd.get('pk')}　弹头 {wd.get('warhead_kg')} kg　"
                f"{wd.get('notes', '')}")
        if lst.count() == 0:
            lst.addItem("（无武器）")
        lay.addWidget(lst, 1)
        sc = obj.get("script") or {}
        orders = sc.get("orders", [])
        idx = sc.get("index", 0)
        alloc = []
        for o in orders[idx:]:
            if isinstance(o, dict) and o.get("mode") == "attack":
                wd = self.weapons_by_id.get(o.get("weapon"), {})
                tgt = self._find_target(o.get("target"))
                alloc.append(f"{wd.get('name', o.get('weapon'))} → "
                             f"{tgt.get('name') if tgt else o.get('target')} "
                             f"×{o.get('count', 1)}")
        if alloc:
            lab = QLabel("已分配：" + "；".join(alloc))
            lab.setWordWrap(True)
            lay.addWidget(lab)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(dlg.reject)
        lay.addWidget(buttons)
        dlg.exec()

    def _open_systems_window(self):
        u = self.selected_unit
        b = self.selected_base
        if u is None and b is None:
            self._log("系统/损伤窗口：请先选中一个单位")
            return
        rows = []
        if u is not None:
            dmg = float(u.get("damage", 0.0) or 0.0)
            sv = float(u.get("systems", 1.0) if u.get("systems") is not None else 1.0)
            sv = max(0.0, min(1.0, sv))
            blocks = int(round(sv * 10))
            bar = "█" * blocks + "░" * (10 - blocks)
            fuel = u.get("fuel")
            fuel_txt = f"{float(fuel) * 100:.0f}%" if fuel is not None else "—"
            rows.append(f"<b>{u.get('name')}</b>　({u.get('category')}, {u.get('nation')})")
            rows.append(f"<span style='color:#7d8894'>状态</span>　{u.get('state')}")
            rows.append(f"<span style='color:#7d8894'>损伤</span>　{dmg * 100:.1f}%")
            rows.append(f"<span style='color:#7d8894'>系统</span>　"
                        f"<span style='color:#4caf50'>{bar}</span> {sv * 100:.0f}%")
            rows.append(f"<span style='color:#7d8894'>燃油</span>　{fuel_txt}")
            rows.append(f"<span style='color:#7d8894'>速度</span>　"
                        f"{float(u.get('speed_mps', 0)):.1f} m/s　"
                        f"<span style='color:#7d8894'>航向</span>　"
                        f"{float(u.get('heading_deg', 0)):.0f}°")
            if u.get("alt_m") is not None:
                rows.append(f"<span style='color:#7d8894'>高度</span>　"
                            f"{float(u['alt_m']):.0f} m")
            rows.append(f"<span style='color:#7d8894'>位置</span>　"
                        f"{u.get('lat')}N  {u.get('lon')}E")
            rows.append(f"<span style='color:#7d8894'>母基地</span>　"
                        f"{u.get('home_base') or '—'}")
            rows.append(f"<span style='color:#7d8894'>传感器</span>　"
                        f"{len(u.get('_sensor_rings', []))} 个　"
                        f"<span style='color:#7d8894'>武器</span>　"
                        f"{len(u.get('weapons', []))} 种")
        else:
            rows = [f"<b>{b.get('name')}</b>　({b.get('category')}, {b.get('nation')})",
                    f"<span style='color:#7d8894'>位置</span>　{b.get('lat')}N  {b.get('lon')}E",
                    f"<span style='color:#7d8894'>状态</span>　{b.get('state')}"]
        dlg = QDialog(self)
        dlg.setWindowTitle("系统与损伤 · Systems & Damage")
        dlg.resize(470, 320)
        lay = QVBoxLayout(dlg)
        lab = QLabel("<div style='line-height:180%'>" + "<br>".join(rows) + "</div>")
        lab.setTextFormat(Qt.RichText)
        lab.setWordWrap(True)
        lay.addWidget(lab, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(dlg.reject)
        lay.addWidget(buttons)
        dlg.exec()

    def _open_emcon_window(self):
        u = self.selected_unit
        if u is None:
            self._log("EMCON 窗口：请先选中一个单位")
            return
        if not self._online_can_control(u):
            self._log("联机房间：只能操作己方单位")
            return
        em = u.get("emcon") or {"radar": "active", "sonar": "active",
                                "oecm": "active"}
        dlg = QDialog(self)
        dlg.setWindowTitle(f"EMCON · 电磁管控 — {u.get('name', '')}")
        form = QFormLayout(dlg)
        combos = {}
        for key, label, on_txt, off_txt in (
                ("radar", "雷达", "主动", "被动"),
                ("sonar", "声呐", "主动", "被动"),
                ("oecm", "OECM", "开机", "关机")):
            cb = QComboBox()
            cb.addItem(on_txt, "active")
            cb.addItem(off_txt, "passive")
            idx = cb.findData(em.get(key, "active"))
            if idx >= 0:
                cb.setCurrentIndex(idx)
            combos[key] = cb
            form.addRow(label, cb)
        inherit = QCheckBox("继承自上级")
        inherit.setChecked(bool(u.get("emcon_inherit", False)))
        form.addRow(inherit)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        form.addRow(buttons)
        if dlg.exec() != QDialog.Accepted:
            return
        u["emcon"] = {k: cb.currentData() for k, cb in combos.items()}
        u["emcon_inherit"] = inherit.isChecked()
        self._log(f"{u.get('name')}：EMCON 已更新（雷达 {combos['radar'].currentText()}，"
                  f"声呐 {combos['sonar'].currentText()}，OECM {combos['oecm'].currentText()}）",
                  units=[u])
        self._refresh_info()

    def _open_doctrine_window(self):
        u = self.selected_unit or self.selected_base
        if u is None:
            self._log("条令窗口：请先选中一个单位或基地")
            return
        if not self._online_can_control(u):
            self._log("联机房间：只能操作己方单位/基地")
            return
        wcs = u.get("wcs") or {"air": "free", "surface": "free",
                               "sub": "free", "land": "free"}
        dlg = QDialog(self)
        dlg.setWindowTitle(f"条令 · Doctrine — {u.get('name', '')}")
        form = QFormLayout(dlg)
        combos = {}
        for key, label in (("air", "对空 WCS"), ("surface", "对海 WCS"),
                           ("sub", "对潜 WCS"), ("land", "对陆 WCS")):
            cb = QComboBox()
            for text, val in (("自由", "free"), ("严格", "tight"), ("禁止", "hold")):
                cb.addItem(text, val)
            idx = cb.findData(wcs.get(key, "free"))
            if idx >= 0:
                cb.setCurrentIndex(idx)
            combos[key] = cb
            form.addRow(label, cb)
        roe_cb = QComboBox()
        for text, val in (("自由", "free"), ("严格", "tight"), ("禁止", "hold")):
            roe_cb.addItem(text, val)
        idx = roe_cb.findData(u.get("roe", "free"))
        if idx >= 0:
            roe_cb.setCurrentIndex(idx)
        form.addRow("开火规则 ROE", roe_cb)
        form.addRow(QLabel("<b>WRA · 自动交战</b>"))
        wra = u.get("wra") if isinstance(u.get("wra"), dict) else engagement.default_wra()
        wra_pcts = {}
        wra_salvos = {}
        for key, label in (("air", "对空"), ("surface", "对海"),
                           ("sub", "对潜"), ("land", "对陆")):
            cfg = wra.get(key) if isinstance(wra.get(key), dict) else {}
            pct = QSpinBox()
            pct.setRange(10, 100)
            pct.setSuffix("%")
            try:
                pct.setValue(int(round(float(cfg.get("max_range_pct", 1.0)) * 100)))
            except (TypeError, ValueError):
                pct.setValue(100)
            salvo = QSpinBox()
            salvo.setRange(1, engagement.DEFAULT_WRA_MAX_SALVO)
            salvo.setSuffix(" 发")
            try:
                salvo.setValue(int(cfg.get("salvo", 4)))
            except (TypeError, ValueError):
                salvo.setValue(4)
            wra_pcts[key] = pct
            wra_salvos[key] = salvo
            form.addRow(f"WRA {label} 最大射程", pct)
            form.addRow(f"WRA {label} 每目标自动发数", salvo)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        form.addRow(buttons)
        if dlg.exec() != QDialog.Accepted:
            return
        u["wcs"] = {k: cb.currentData() for k, cb in combos.items()}
        u["roe"] = roe_cb.currentData()
        u["wra"] = {
            key: {
                "max_range_pct": wra_pcts[key].value() / 100.0,
                "salvo": wra_salvos[key].value(),
            }
            for key in ("air", "surface", "sub", "land")
        }
        self._log(f"{u.get('name')}：条令与 WRA 已更新（ROE {roe_cb.currentText()}）",
                  units=[u])
        self._refresh_info()

    def _open_control_script_dialog(self):
        u = self.selected_unit
        if u is None:
            self._log("控制脚本：请先选中一个单位")
            return
        if not self._online_can_control(u):
            self._log("联机房间：只能操作己方单位")
            return
        rules = u.setdefault("script_rules", [])
        if not isinstance(rules, list):
            rules = []
            u["script_rules"] = rules
        dlg = QDialog(self)
        dlg.setWindowTitle(f"载具控制脚本 · Unit Control Scripts — {u.get('name', '')}")
        dlg.resize(820, 560)
        lay = QVBoxLayout(dlg)
        tip = QLabel(
            "条件全部满足时执行动作。每 tick 最多触发一条新规则；"
            "规则按列表从上到下检查；可设“只触发一次”或重复触发。")
        tip.setWordWrap(True)
        lay.addWidget(tip)
        lst = QListWidget()
        lst.setFont(QFont("Microsoft YaHei UI", 9))
        lay.addWidget(lst, 1)

        def refresh(select=None):
            lst.blockSignals(True)
            lst.clear()
            for rule in rules:
                it = QListWidgetItem(scripting.rule_summary(rule))
                state = ""
                if rule.get("once", True) and rule.get("fired"):
                    state = " [已触发]"
                elif rule.get("active"):
                    state = " [生效中]"
                it.setText(it.text() + state)
                lst.addItem(it)
            lst.blockSignals(False)
            if rules and select is not None:
                lst.setCurrentRow(max(0, min(select, len(rules) - 1)))

        def current_row():
            return lst.currentRow()

        def add_rule():
            rule = self._edit_control_script_rule(u)
            if rule is None:
                return
            rules.append(rule)
            refresh(len(rules) - 1)

        def edit_rule():
            row = current_row()
            if row < 0 or row >= len(rules):
                return
            rule = self._edit_control_script_rule(u, rules[row])
            if rule is None:
                return
            rules[row] = rule
            refresh(row)

        def delete_rule():
            row = current_row()
            if row < 0 or row >= len(rules):
                return
            if QMessageBox.question(
                    dlg, "删除控制规则",
                    f"删除规则「{rules[row].get('name') or '未命名'}」？") != QMessageBox.Yes:
                return
            rules.pop(row)
            refresh(min(row, len(rules) - 1))

        def move_rule(delta):
            row = current_row()
            other = row + delta
            if row < 0 or other < 0 or other >= len(rules):
                return
            rules[row], rules[other] = rules[other], rules[row]
            refresh(other)

        lst.itemDoubleClicked.connect(lambda _item: edit_rule())
        row = QHBoxLayout()
        for text, fn in (("新增", add_rule), ("编辑", edit_rule),
                         ("删除", delete_rule), ("上移", lambda: move_rule(-1)),
                         ("下移", lambda: move_rule(1))):
            b = QPushButton(text)
            b.clicked.connect(lambda checked=False, f=fn: f())
            row.addWidget(b)
        row.addStretch(1)
        b_close = QPushButton("关闭")
        b_close.clicked.connect(dlg.reject)
        row.addWidget(b_close)
        lay.addLayout(row)
        refresh()
        dlg.exec()
        self._refresh_info()

    def _edit_control_script_rule(self, u, rule=None):
        rule = rule if isinstance(rule, dict) else {}
        when = rule.get("when") if isinstance(rule.get("when"), dict) else {}
        action = rule.get("action") if isinstance(rule.get("action"), dict) else {}
        dlg = QDialog(self)
        dlg.setWindowTitle("编辑控制规则" if rule else "新增控制规则")
        dlg.resize(560, 680)
        outer = QVBoxLayout(dlg)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        form = QFormLayout(body)
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)

        def int_or(value, default):
            try:
                return int(float(value))
            except (TypeError, ValueError):
                return default

        name_edit = QLineEdit(str(rule.get("name") or ""))
        name_edit.setPlaceholderText("如：低油返航 / 发现敌机自动交战")
        form.addRow("名称", name_edit)
        enabled_cb = QCheckBox("启用")
        enabled_cb.setChecked(bool(rule.get("enabled", True)))
        once_cb = QCheckBox("只触发一次")
        once_cb.setChecked(bool(rule.get("once", True)))
        form.addRow(enabled_cb, once_cb)
        form.addRow(QLabel("<b>条件（全部满足）</b>"))

        fuel_cb = QCheckBox("燃油低于")
        fuel_spin = QSpinBox()
        fuel_spin.setRange(0, 100)
        fuel_spin.setSuffix("%")
        fuel_spin.setValue(int_or(when.get("fuel_below_pct"), 20))
        fuel_cb.setChecked("fuel_below_pct" in when)
        form.addRow(fuel_cb, fuel_spin)
        ammo_cb = QCheckBox("弹药低于")
        ammo_spin = QSpinBox()
        ammo_spin.setRange(0, 100)
        ammo_spin.setSuffix("%")
        ammo_spin.setValue(int_or(when.get("ammo_below_pct"), 20))
        ammo_cb.setChecked("ammo_below_pct" in when)
        form.addRow(ammo_cb, ammo_spin)
        dmg_cb = QCheckBox("损伤高于")
        dmg_spin = QSpinBox()
        dmg_spin.setRange(0, 100)
        dmg_spin.setSuffix("%")
        dmg_spin.setValue(int_or(when.get("damage_above_pct"), 75))
        dmg_cb.setChecked("damage_above_pct" in when)
        form.addRow(dmg_cb, dmg_spin)
        attack_cb = QCheckBox("正在受到攻击")
        attack_cb.setChecked(bool(when.get("under_attack", False)))
        form.addRow(attack_cb)
        contact_cb = QCheckBox("发现敌对接触且距离 ≤")
        contact_spin = QSpinBox()
        contact_spin.setRange(1, 2000)
        contact_spin.setSuffix(" km")
        contact_spin.setValue(int_or(when.get("contact_within_km"), 300))
        contact_cb.setChecked("contact_within_km" in when)
        form.addRow(contact_cb, contact_spin)
        time_cb = QCheckBox("想定时间 ≥")
        time_spin = QSpinBox()
        time_spin.setRange(1, 1440)
        time_spin.setSuffix(" 分钟")
        time_spin.setValue(int_or(when.get("time_after_min"), 30))
        time_cb.setChecked("time_after_min" in when)
        form.addRow(time_cb, time_spin)
        for cb, spin in ((fuel_cb, fuel_spin), (ammo_cb, ammo_spin),
                         (dmg_cb, dmg_spin), (contact_cb, contact_spin),
                         (time_cb, time_spin)):
            spin.setEnabled(cb.isChecked())
            cb.toggled.connect(spin.setEnabled)

        form.addRow(QLabel("<b>动作</b>"))
        action_combo = QComboBox()
        for label, typ in (("自动返航", "rtb"), ("原地待命", "hold"),
                           ("自动交战", "auto_engage"),
                           ("当前点巡逻", "patrol"),
                           ("设置 EMCON", "emcon")):
            action_combo.addItem(label, typ)
        idx = action_combo.findData(action.get("type") or "auto_engage")
        if idx >= 0:
            action_combo.setCurrentIndex(idx)
        form.addRow("动作", action_combo)
        patrol_spin = QSpinBox()
        patrol_spin.setRange(1, 1000)
        patrol_spin.setSuffix(" km")
        try:
            patrol_spin.setValue(int(action.get("radius_km", 30)))
        except (TypeError, ValueError):
            patrol_spin.setValue(30)
        form.addRow("巡逻半径", patrol_spin)
        emcon_controls = {}
        for key, label in (("radar", "雷达"), ("sonar", "声呐"),
                           ("oecm", "OECM")):
            cb = QComboBox()
            if key == "oecm":
                cb.addItem("开机", "active")
                cb.addItem("关机", "passive")
            else:
                cb.addItem("主动", "active")
                cb.addItem("被动", "passive")
            idx = cb.findData(action.get(key, "active"))
            if idx >= 0:
                cb.setCurrentIndex(idx)
            form.addRow(f"EMCON {label}", cb)
            emcon_controls[key] = cb

        def sync_action_fields():
            typ = action_combo.currentData()
            patrol_spin.setEnabled(typ == "patrol")
            for cb in emcon_controls.values():
                cb.setEnabled(typ == "emcon")

        action_combo.currentIndexChanged.connect(sync_action_fields)
        sync_action_fields()

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)

        def accept_rule():
            if not any(cb.isChecked() for cb in (
                    fuel_cb, ammo_cb, dmg_cb, attack_cb,
                    contact_cb, time_cb)):
                QMessageBox.warning(dlg, "控制规则", "至少选择一个触发条件。")
                return
            dlg.accept()

        buttons.accepted.connect(accept_rule)
        buttons.rejected.connect(dlg.reject)
        outer.addWidget(buttons)
        if dlg.exec() != QDialog.Accepted:
            return None
        when_out = {}
        if fuel_cb.isChecked():
            when_out["fuel_below_pct"] = int(fuel_spin.value())
        if ammo_cb.isChecked():
            when_out["ammo_below_pct"] = int(ammo_spin.value())
        if dmg_cb.isChecked():
            when_out["damage_above_pct"] = int(dmg_spin.value())
        if attack_cb.isChecked():
            when_out["under_attack"] = True
        if contact_cb.isChecked():
            when_out["contact_within_km"] = int(contact_spin.value())
        if time_cb.isChecked():
            when_out["time_after_min"] = int(time_spin.value())
        typ = action_combo.currentData()
        action_out = {"type": typ}
        if typ == "patrol":
            action_out["radius_km"] = float(patrol_spin.value())
        elif typ == "emcon":
            for key, cb in emcon_controls.items():
                action_out[key] = cb.currentData()
        return {
            "name": name_edit.text().strip() or "未命名规则",
            "enabled": enabled_cb.isChecked(),
            "once": once_cb.isChecked(),
            "when": when_out,
            "action": action_out,
            "fired": False,
            "active": False,
        }

    def _open_unit_log_window(self):
        obj = self._window_target()
        if obj is None:
            self._log("单位日志：请先选中一个单位")
            return
        name = obj.get("name", "")
        key = obj.get("uid") or obj.get("id")
        lines = list(self.unit_logs.get(key, []))
        if not lines:
            lines = [ln for ln in self.log_view.toPlainText().splitlines()
                     if name and name in ln]
        dlg = QDialog(self)
        dlg.setWindowTitle(f"单位日志 · Unit Message Log — {name}")
        dlg.resize(760, 420)
        lay = QVBoxLayout(dlg)
        edit = QTextEdit()
        edit.setReadOnly(True)
        edit.setFont(QFont("Consolas", 9))
        edit.setPlainText("\n".join(lines) if lines else "（暂无与该单位相关的记录）")
        lay.addWidget(edit, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(dlg.reject)
        lay.addWidget(buttons)
        dlg.exec()

    def _open_speed_alt_dialog(self):
        u = self.selected_unit
        if u is None:
            self._log("速度/高度：请先选中一个单位")
            return
        if not self._online_can_control(u):
            self._log("联机房间：只能操作己方单位")
            return
        g = self._group_of(u)
        targets = self._group_members(g) if g else [u]
        dlg = QDialog(self)
        dlg.setWindowTitle("速度/高度")
        form = QFormLayout(dlg)
        perf = u.get("performance", {})
        vmax = float(perf.get("max_speed_mps") or 0.0)
        speed_spin = QDoubleSpinBox()
        speed_spin.setDecimals(1)
        speed_spin.setRange(0.0, max(vmax * 1.2, 100.0))
        speed_spin.setValue(float(u.get("speed_mps", 0.0)))
        speed_spin.setSuffix(" m/s")
        form.addRow("速度", speed_spin)
        ceil = float(perf.get("ceiling_m") or 0.0)
        alt_spin = QSpinBox()
        alt_spin.setRange(0, int(ceil) if ceil > 0 else 0)
        alt_spin.setSingleStep(500)
        alt_spin.setValue(int(float(u.get("alt_m") or 0.0)))
        alt_spin.setSuffix(" m")
        alt_spin.setEnabled(ceil > 0)
        form.addRow("高度", alt_spin)
        if g is not None:
            form.addRow(QLabel(f"作用于整个编队（{len(targets)} 个单位）"))
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        form.addRow(buttons)
        if dlg.exec() != QDialog.Accepted:
            return
        spd = speed_spin.value()
        alt = float(alt_spin.value()) if ceil > 0 else None
        for m in targets:
            m["speed_mps"] = spd
            if (alt is not None
                    and float(m.get("performance", {}).get("ceiling_m") or 0.0) > 0):
                m["alt_m"] = alt
            sc = m.get("script")
            if sc:
                orders = sc.get("orders", [])
                idx = sc.get("index", 0)
                if idx < len(orders) and isinstance(orders[idx], dict):
                    orders[idx]["speed_mps"] = spd
        alt_txt = f" 高度 {alt:.0f} m" if alt is not None else ""
        self._log(f"速度/高度：{len(targets)} 个单位 → {spd:.1f} m/s{alt_txt}",
                  units=targets)
        self._refresh_info()

    def _cancel_modes(self):
        if self._op_area_draft is not None:
            self._op_area_draft = None
            self.map_view.waypoint_mode = False
            self.map_view.waypoints = []
            self.map_view.update()
            self.statusBar().showMessage("已取消作战区域绘制")
            self._log("已取消作战区域绘制")
            return
        if self._mission_draft is not None:
            self._mission_draft = None
            self.statusBar().showMessage("已退出任务选点")
            self._log("已退出任务选点")
            return
        if self.placing_base_spec is not None:
            self.placing_base_spec = None
            self.statusBar().showMessage("已退出新建基地")
            self._log("已退出新建基地")
            return
        if self._adding_ref_point is not None:
            self._adding_ref_point = None
            self.statusBar().showMessage("已退出参考点放置")
            self._log("已退出参考点放置")
            return
        if self.placing_unit_type is not None:
            self.placing_unit_type = None
            self.placing_nation = None
            self.statusBar().showMessage("已退出放置模式")
            self._log("已退出放置模式")
            return
        self._cancel_waypoints()

    def _make_unit_instance(self, tpl: dict, nation: str, lat: float,
                            lon: float, home_base=None):
        inst = json.loads(json.dumps(tpl, ensure_ascii=False))
        inst["nation"] = nation
        inst["lat"] = round(lat, 4)
        inst["lon"] = round(lon, 4)
        inst["pos"] = list(geo.to_xy(inst["lat"], inst["lon"],
                                     self.ref_lat, self.ref_lon))
        perf = inst.get("performance", {})
        spd = (perf.get("cruise_speed_mps") or perf.get("max_speed_mps")
               or (perf.get("max_speed_kmh", 20.0) / 3.6))
        try:
            inst["speed_mps"] = float(spd)
        except (TypeError, ValueError):
            inst["speed_mps"] = 20.0
        inst["heading_deg"] = 0.0
        inst["home_base"] = home_base
        inst["script"] = None
        inst["state"] = "idle"
        inst["silent"] = False
        inst["standby"] = False
        inst.pop("standby_on_arrival", None)
        inst.pop("rearm_on_arrival", None)
        cat = inst.get("category", "")
        ceil = inst.get("performance", {}).get("ceiling_m")
        if cat in ("fighter", "bomber", "aew", "ew", "transport",
                   "tanker", "trainer", "uav", "helicopter") and ceil:
            inst["alt_m"] = round(float(ceil) * 0.5 / 100.0) * 100.0
        radar = 0.0
        for s in inst.get("sensors", []):
            sd = self.sensors_by_id.get(s.get("sensor"))
            if sd and sd.get("kind") == "radar":
                radar = max(radar, float(sd.get("reference_range_m", 0.0)))
        inst["_radar_range_m"] = radar
        rings = []
        for s in inst.get("sensors", []):
            sd = self.sensors_by_id.get(s.get("sensor"))
            if sd:
                ring = {
                    "name": sd.get("name", s.get("sensor")),
                    "kind": sd.get("kind"),
                    "range_m": float(sd.get("reference_range_m", 0.0)),
                }
                if ring["kind"] == "radar":
                    ring["horizon_m"] = detect.effective_radar_range_m(
                        ring["range_m"], detect.antenna_height_m(inst), 0.0)
                rings.append(ring)
        inst["_sensor_rings"] = rings
        perf2 = inst.get("performance", {})
        inst["_range_m"] = float(perf2.get("range_m")
                                 or perf2.get("ferry_range_m") or 0.0)
        inst["fuel"] = 1.0
        wrange = 0.0
        for w in inst.get("weapons", []):
            wd = self.weapons_by_id.get(w.get("weapon"))
            if wd:
                wrange = max(wrange, float(wd.get("range_max_m", 0.0)))
        inst["_weapon_range_m"] = wrange
        inst.setdefault("damage", 0.0)
        inst.setdefault("systems", 1.0)
        inst.setdefault("emcon", {"radar": "active", "sonar": "active",
                                  "oecm": "active"})
        inst.setdefault("emcon_inherit", False)
        inst.setdefault("wcs", {"air": "free", "surface": "free",
                                "sub": "free", "land": "free"})
        inst.setdefault("roe", "free")
        inst.setdefault("wra", engagement.default_wra())
        inst.setdefault("script_rules", [])
        inst["uid"] = f"{inst.get('id')}#{len(self.deployed_units)}"
        return inst

    def _place_unit(self, lat: float, lon: float):
        if getattr(self, "online_room", None) is not None:
            self._log("联机房间中不能临时添加单位")
            return
        inst = self._make_unit_instance(self.placing_unit_type,
                                        self.placing_nation, lat, lon)
        self.deployed_units.append(inst)
        self._rebuild_unit_tree()
        self.map_view.update()
        self._log(f"放置 {inst.get('name')}（{self.placing_nation}）"
                  f"@ {lat:.2f}N {lon:.2f}E", units=[inst])

    def _on_map_clicked(self, lat: float, lon: float):
        if self._op_area_draft is not None:
            self._op_area_draft.setdefault("points", []).append(
                (round(lat, 4), round(lon, 4)))
            self.map_view.waypoints.append((lat, lon))
            n = len(self._op_area_draft["points"])
            self._log(f"作战区域顶点 {n}：{lat:.2f}N {lon:.2f}E")
            self.map_view.update()
            return
        if self._mission_draft is not None:
            self._finish_mission_draft(lat, lon)
            return
        if self._adding_ref_point is not None:
            rp = {"name": self._adding_ref_point,
                  "lat": round(lat, 4), "lon": round(lon, 4)}
            self.ref_points.append(rp)
            self._log(f"参考点 {rp['name']} @ {lat:.2f}N {lon:.2f}E")
            self._adding_ref_point = None
            self.map_view.update()
            self._refresh_ref_list()
            self.statusBar().showMessage("")
            return
        if self.placing_base_spec is not None:
            self._place_base(lat, lon)
            return
        if self.placing_unit_type is not None:
            self._place_unit(lat, lon)
            return
        if self._wp_unit is None:
            return
        self.map_view.waypoints.append((lat, lon))
        self._wp_xy.append(list(geo.to_xy(lat, lon, self.ref_lat, self.ref_lon)))
        self._log(f"航路点 {len(self._wp_xy)}：{lat:.2f}N {lon:.2f}E",
                  units=[self._wp_unit] if self._wp_unit else None)

    def _finish_waypoints(self):
        if self._op_area_draft is not None:
            self._finish_op_area_draw()
            return
        if self._wp_unit is None:
            return
        u = self._wp_unit
        pts = self._wp_xy
        self.map_view.waypoint_mode = False
        self._wp_unit = None
        if not pts:
            self.map_view.waypoints = []
            self._log("航线取消（未选点）", units=[u])
            return
        self._set_unit_script(u, [{"mode": "cruise", "waypoints": pts,
                                   "loop": False, "speed_mps": self._default_speed(u)}])
        self.map_view.waypoints = []
        self.statusBar().showMessage("")

    def _cancel_waypoints(self):
        u = self._wp_unit
        self._wp_unit = None
        self.map_view.waypoint_mode = False
        self.map_view.waypoints = []
        self._log("已取消航线", units=[u] if u else None)

    def closeEvent(self, event):
        if hasattr(self, "_autosave"):
            self._autosave(silent=True)
        super().closeEvent(event)
