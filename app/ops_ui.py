#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""单位战术操作：出动/待命、弹仓装填、加油、快速转向、选择新基地、坚守位置。

简化说明：
- 待命 = 单位在母基地（80 km 内立即待命；更远则返航，到达后自动待命并隐藏）
- 快速转向 = 航空单位返航后重新挂载/加油并待命（到达即完成，不建模准备时间）
- 装填/加油要求单位在母基地 80 km 内；不消耗基地油弹库存
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QLabel, QListWidget,
                               QListWidgetItem, QPushButton, QVBoxLayout,
                               QHBoxLayout)

from sim import base as basemod
from sim import geo

HOME_RADIUS_M = 80000.0
RELOAD_AMMO_COST_KG = 10000.0
REFUEL_FUEL_COST_KG = 20000.0
BASE_CAT_LABEL = {
    "airbase": "机场", "naval_base": "海军基地", "ground_base": "地面部队基地",
    "radar_site": "雷达站", "sam_site": "防空阵地", "command_post": "指挥所",
    "missile_site": "导弹阵地", "depot": "仓库",
}


class OpsUIMixin:
    # ---------------- 基础辅助 ----------------
    def _unit_template(self, u):
        return next((t for t in self.units if t.get("id") == u.get("id")), None)

    def _unit_near_base(self, u, tol_m=HOME_RADIUS_M):
        base = self._base_by_id(u.get("home_base"))
        if base is None:
            return False, None, None
        d = geo.haversine_m(float(u.get("lat", 0.0)), float(u.get("lon", 0.0)),
                            float(base.get("lat", 0.0)), float(base.get("lon", 0.0)))
        return d <= tol_m, base, d

    def _max_weapon_counts(self, u):
        tpl = self._unit_template(u)
        out = {}
        if tpl is None:
            return out
        for w in tpl.get("weapons", []):
            wid = w.get("weapon")
            out[wid] = max(out.get(wid, 0), int(w.get("count", 0)))
        return out

    def _reload_unit(self, u, quiet=False):
        base = self._base_by_id(u.get("home_base"))
        if base is not None and self._base_facility_dead(base, "ammo_kg"):
            return 0
        max_by_id = self._max_weapon_counts(u)
        if not max_by_id:
            return 0
        changed = 0
        for w in u.get("weapons", []):
            wid = w.get("weapon")
            if wid in max_by_id and int(w.get("count", 0)) != max_by_id[wid]:
                w["count"] = max_by_id[wid]
                changed += 1
        if changed and not quiet:
            self._log(f"{u.get('name')}：弹药装填完成", units=[u])
        return changed

    def _reload_needed(self, u):
        max_by_id = self._max_weapon_counts(u)
        if not max_by_id:
            return False
        for w in u.get("weapons", []):
            wid = w.get("weapon")
            if wid in max_by_id and int(w.get("count", 0)) != max_by_id[wid]:
                return True
        return False

    def _consume_base_supplies(self, u, ammo_kg=0.0, fuel_kg=0.0):
        base = self._base_by_id(u.get("home_base"))
        if base is None:
            self._log(f"{u.get('name')}：没有母基地", units=[u])
            return False
        if ammo_kg and self._base_facility_dead(base, "ammo_kg"):
            self._log(f"{base.get('name')}：弹药库已毁，无法补给", units=[u])
            return False
        if fuel_kg and self._base_facility_dead(base, "fuel_kg"):
            self._log(f"{base.get('name')}：油库已毁，无法补给", units=[u])
            return False
        unlimited = True
        if hasattr(self, "_feature_on"):
            unlimited = self._feature_on("unlimited_base_magazines")
        if unlimited:
            return True
        cap = base.get("capacity")
        if not isinstance(cap, dict):
            self._log(f"{base.get('name')}：没有弹药/燃油库存，无法补给", units=[u])
            return False
        need = []
        for key, cost, label in (("ammo_kg", ammo_kg, "弹药"),
                                 ("fuel_kg", fuel_kg, "燃油")):
            if cost and cost > 0:
                have = float(cap.get(key, 0.0) or 0.0)
                if have < cost:
                    self._log(f"{base.get('name')}：{label}不足"
                              f"（剩余 {have:.0f} kg，需要 {cost:.0f} kg）", units=[u])
                    return False
                need.append((key, cost))
        for key, cost in need:
            cap[key] = float(cap.get(key, 0.0) or 0.0) - cost
        return True

    def _refuel_unit(self, u, quiet=False):
        base = self._base_by_id(u.get("home_base"))
        if base is not None and self._base_facility_dead(base, "fuel_kg"):
            return False
        if float(u.get("fuel", 0.0) or 0.0) >= 0.999:
            return False
        u["fuel"] = 1.0
        if not quiet:
            self._log(f"{u.get('name')}：燃油已加满", units=[u])
        return True

    def _refresh_unit_list_marker(self, u):
        if hasattr(self, "_rebuild_unit_tree"):
            self._rebuild_unit_tree()

    def _park_unit(self, u, rearm=False):
        base = self._base_by_id(u.get("home_base"))
        if base is None:
            self._log(f"{u.get('name')}：没有母基地，无法待命", units=[u])
            return
        u["standby"] = True
        u["state"] = "standby"
        u["script"] = None
        u["mission"] = None
        u.pop("standby_on_arrival", None)
        u.pop("rearm_on_arrival", None)
        if hasattr(self, "_detach_unit_from_missions"):
            self._detach_unit_from_missions(u)
        rearmed = bool(rearm)
        if rearm:
            unlimited = True
            if hasattr(self, "_feature_on"):
                unlimited = self._feature_on("unlimited_base_magazines")
            if unlimited:
                need_ammo = self._reload_needed(u)
                need_fuel = float(u.get("fuel", 1.0) or 0.0) < 0.999
                reloaded = (self._reload_unit(u, quiet=True)
                            if need_ammo else 0)
                refueled = (self._refuel_unit(u, quiet=True)
                            if need_fuel else False)
                if not need_ammo and not need_fuel:
                    rearmed = True
                else:
                    rearmed = bool(reloaded or refueled)
            else:
                ammo_cost = (RELOAD_AMMO_COST_KG if self._reload_needed(u)
                             else 0.0)
                fuel_cost = (REFUEL_FUEL_COST_KG
                             if float(u.get("fuel", 1.0) or 0.0) < 0.999
                             else 0.0)
                if ammo_cost or fuel_cost:
                    rearmed = self._consume_base_supplies(
                        u, ammo_kg=ammo_cost, fuel_kg=fuel_cost)
                    if rearmed:
                        self._reload_unit(u, quiet=True)
                        self._refuel_unit(u, quiet=True)
                else:
                    rearmed = True
        self._relayout_base(base, only_standby=True)
        self._refresh_unit_list_marker(u)
        self.map_view.update()
        self._log(f"{u.get('name')} 在 {base.get('name')} 待命"
                  + ("（已装填/加油）" if rearmed else "（补给不足，未重新挂载）"),
                  units=[u])

    # ---------------- 起飞 / 出港 ----------------
    def _launch_air_unit(self, u, auto_patrol=True):
        if u is None or u.get("category") not in basemod.AIR_CATS:
            self._log("起飞：请选择空中载具")
            return False
        if not u.get("standby"):
            self._log(f"{u.get('name')} 已在空中", units=[u])
            return False
        base = self._base_by_id(u.get("home_base"))
        if (base is not None
                and not self._base_air_ops_available(base)):
            self._log(f"{u.get('name')}：{base.get('name')} 跑道已毁，无法起飞",
                      units=[u])
            return False
        if auto_patrol:
            u["standby"] = False
            if hasattr(self, "_refresh_unit_list_marker"):
                self._refresh_unit_list_marker(u)
            orders = [{
                "mode": "patrol", "center": list(u["pos"]),
                "radius_m": 30000.0, "direction": 1.0,
                "speed_mps": self._default_speed(u),
                "max_range_m": self._best_weapon_range(u),
                "cooldown_s": 5.0,
            }]
            self._set_unit_script(u, orders)
            self._log(f"{u.get('name')} 起飞并自动巡逻（半径 30 km）",
                      units=[u])
        else:
            u["standby"] = False
            u["state"] = "idle"
            if hasattr(self, "_refresh_unit_list_marker"):
                self._refresh_unit_list_marker(u)
            self._log(f"{u.get('name')} 起飞", units=[u])
        self.map_view.update()
        self._refresh_info()
        if hasattr(self, "_update_status_strip"):
            self._update_status_strip()
        return True

    def _sail_unit(self, u):
        if u is None or u.get("category") not in basemod.SHIP_CATS:
            self._log("出港：请选择舰艇")
            return False
        if not u.get("standby"):
            self._log(f"{u.get('name')} 已出港", units=[u])
            return False
        base = self._base_by_id(u.get("home_base"))
        if base is not None and not self._base_port_available(base):
            self._log(f"{u.get('name')}：{base.get('name')} 港口已毁，无法出港",
                      units=[u])
            return False
        lat0 = float(base["lat"]) if base else float(u.get("lat", 0.0))
        lon0 = float(base["lon"]) if base else float(u.get("lon", 0.0))
        land = (getattr(self, "map_data", {}) or {}).get("land", [])
        avoid = [(float(x["lat"]), float(x["lon"]))
                 for x in self.deployed_units
                 if x is not u and not x.get("standby")
                 and x.get("category") in basemod.SHIP_CATS]
        lat, lon = geo.nearest_sea_point(lat0, lon0, land, avoid=avoid)
        if geo.point_in_land(lat, lon, land):
            self._log(f"{u.get('name')} 出港失败：附近没有可用海域", units=[u])
            return False
        u["lat"] = round(lat, 4)
        u["lon"] = round(lon, 4)
        u["pos"] = list(geo.to_xy(u["lat"], u["lon"], self.ref_lat, self.ref_lon))
        if base is not None:
            u["heading_deg"] = geo.bearing_deg(lat0, lon0, lat, lon)
        u["standby"] = False
        u["state"] = "idle"
        u["script"] = None
        u["mission"] = None
        u.pop("standby_on_arrival", None)
        u.pop("rearm_on_arrival", None)
        if hasattr(self, "_detach_unit_from_missions"):
            self._detach_unit_from_missions(u)
        if hasattr(self, "_refresh_unit_list_marker"):
            self._refresh_unit_list_marker(u)
        self.map_view.update()
        self._refresh_info()
        if hasattr(self, "_update_status_strip"):
            self._update_status_strip()
        dist = geo.haversine_m(lat0, lon0, lat, lon) / 1000.0
        self._log(
            f"出港：{u.get('name')} 前往最近海域"
            f"（距母基地约 {dist:.0f} km）", units=[u])
        return True

    def _launch_selected_unit(self):
        u = self.selected_unit
        if u is None:
            self._log("起飞/出港：请先选中一个单位")
            return
        if u.get("category") in basemod.AIR_CATS:
            self._launch_air_unit(u, auto_patrol=True)
        elif u.get("category") in basemod.SHIP_CATS:
            self._sail_unit(u)
        else:
            self._log("起飞/出港：仅支持空中载具和舰艇", units=[u])

    def _open_launch_dialog(self, mode="air", base_id=None, preselected=None,
                            parent=None):
        """勾选起飞/出港单位。

        mode="air"：只选空中载具；"ship"：只选舰艇；"both"：两类混选。
        返回成功起飞/出港的数量。可传入 parent，供基地窗口嵌套打开。
        """
        is_air = mode == "air"
        is_ship = mode == "ship"
        if is_air:
            cats = basemod.AIR_CATS
        elif is_ship:
            cats = basemod.SHIP_CATS
        else:
            cats = set(basemod.AIR_CATS) | set(basemod.SHIP_CATS)
        filter_base = self._base_by_id(base_id) if base_id else None
        cands = [u for u in self.deployed_units
                 if u.get("standby")
                 and u.get("category") in cats
                 and u.get("state") not in ("dead", "disabled")
                 and (not base_id or u.get("home_base") == base_id)]
        if is_air:
            action, title = "起飞", "选择起飞的空中载具"
        elif is_ship:
            action, title = "出港", "选择出港的舰艇"
        else:
            action, title = "起飞/出港", "选择起飞/出港的单位"
        if not cands:
            if filter_base is not None:
                self._log(f"{filter_base.get('name')}：没有可{action}的单位")
            else:
                self._log("没有可作为起飞/出港对象的单位")
            return 0
        def sort_key(u):
            b = self._base_by_id(u.get("home_base"))
            return (b.get("name") if b else "", u.get("name") or "")
        cands.sort(key=sort_key)
        dlg = QDialog(parent or self)
        if filter_base is not None:
            title += f" — {filter_base.get('name', '')}"
        dlg.setWindowTitle(title)
        dlg.resize(620, 500)
        lay = QVBoxLayout(dlg)
        if is_air:
            hint = "勾选要起飞的空中载具；起飞后自动巡逻。"
        elif is_ship:
            hint = "勾选要出港的舰艇；出港后位于母基地最近的海域。"
        else:
            hint = ("勾选要起飞的空中载具或要出港的舰艇；"
                    "飞机起飞后自动巡逻，舰艇出港到最近海域。")
        if filter_base is not None:
            hint = (f"仅显示当前基地 {filter_base.get('name', '')} 的单位：" +
                    hint)
        lay.addWidget(QLabel(hint))
        lst = QListWidget()
        checked_uids = {uid for uid in (preselected or ()) if uid}
        for u in cands:
            base = self._base_by_id(u.get("home_base"))
            it = QListWidgetItem(
                f"{u.get('name')}  ·  {basemod.standby_label(u)}  ·  "
                f"{base.get('name') if base else '无母基地'}")
            it.setData(Qt.UserRole, u.get("uid"))
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(
                Qt.Checked if u.get("uid") in checked_uids else Qt.Unchecked)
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
        buttons.button(QDialogButtonBox.Ok).setText(action)
        buttons.button(QDialogButtonBox.Cancel).setText("取消")
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        lay.addWidget(buttons)
        if dlg.exec() != QDialog.Accepted:
            return 0
        checked = set()
        for i in range(lst.count()):
            it = lst.item(i)
            if it.checkState() == Qt.Checked:
                checked.add(it.data(Qt.UserRole))
        launched = 0
        for u in cands:
            if u.get("uid") not in checked:
                continue
            if u.get("category") in basemod.AIR_CATS:
                if self._launch_air_unit(u, auto_patrol=True):
                    launched += 1
            elif u.get("category") in basemod.SHIP_CATS:
                if self._sail_unit(u):
                    launched += 1
        if launched:
            self._log(f"{action}：已处理 {launched} 个单位")
        return launched

    def _order_sortie(self):
        u = self.selected_unit
        if u is None:
            self._log("出动：请先选中一个单位")
            return
        if u.get("category") in basemod.AIR_CATS:
            self._launch_air_unit(u, auto_patrol=True)
            return
        if u.get("category") in basemod.SHIP_CATS:
            self._sail_unit(u)
            return
        if not u.get("standby"):
            self._log(f"{u.get('name')} 已处于出动状态", units=[u])
            return
        u["standby"] = False
        u["state"] = "idle"
        self._refresh_unit_list_marker(u)
        self.map_view.update()
        self._log(f"{u.get('name')} 出动", units=[u])
        self._refresh_info()

    def _order_standby(self):
        u = self.selected_unit
        if u is None:
            self._log("待命：请先选中一个单位")
            return
        if u.get("standby"):
            self._log(f"{u.get('name')} 已在母基地待命", units=[u])
            return
        base = self._base_by_id(u.get("home_base"))
        if base is None:
            self._log(f"{u.get('name')}：没有母基地，无法待命", units=[u])
            return
        near, _, d = self._unit_near_base(u)
        if near:
            self._park_unit(u)
            return
        home = list(geo.to_xy(float(base["lat"]), float(base["lon"]),
                              self.ref_lat, self.ref_lon))
        self._set_unit_script(
            u, [{"mode": "rtb", "home": home,
                 "speed_mps": self._default_speed(u)}])
        u["standby_on_arrival"] = True
        u["rearm_on_arrival"] = False
        self._log(f"{u.get('name')} 返航 {base.get('name')} 后待命"
                  f"（约 {d / 1000:.0f} km）", units=[u])

    # ---------------- 弹仓 / 加油 / 快速转向 ----------------
    def _order_reload(self):
        u = self.selected_unit
        if u is None:
            self._log("装填：请先选中一个单位")
            return
        near, base, d = self._unit_near_base(u)
        if base is None:
            self._log(f"{u.get('name')}：没有母基地，无法装填", units=[u])
            return
        if not near:
            self._log(f"{u.get('name')} 距 {base.get('name')} "
                      f"{d / 1000:.0f} km，需在 80 km 内才能装填", units=[u])
            return
        if not self._reload_needed(u):
            self._log(f"{u.get('name')} 弹药已满或无武器", units=[u])
            return
        if not self._consume_base_supplies(u, ammo_kg=RELOAD_AMMO_COST_KG):
            return
        changed = self._reload_unit(u)
        if changed == 0:
            self._log(f"{u.get('name')} 弹药已满或无武器", units=[u])
            return
        self._log(f"{u.get('name')} 在 {base.get('name')} 装填完成"
                  f"（{changed} 种武器）", units=[u])
        self._refresh_info()
        self.map_view.update()

    def _order_refuel(self):
        u = self.selected_unit
        if u is None:
            self._log("加油：请先选中一个单位")
            return
        near, base, d = self._unit_near_base(u)
        if base is None:
            self._log(f"{u.get('name')}：没有母基地，无法加油", units=[u])
            return
        if not near:
            self._log(f"{u.get('name')} 距 {base.get('name')} "
                      f"{d / 1000:.0f} km，需在 80 km 内才能加油", units=[u])
            return
        if float(u.get("fuel", 1.0) or 0.0) >= 0.999:
            self._log(f"{u.get('name')} 燃油已满", units=[u])
            return
        if not self._consume_base_supplies(u, fuel_kg=REFUEL_FUEL_COST_KG):
            return
        self._refuel_unit(u)
        self._log(f"{u.get('name')} 在 {base.get('name')} 加满燃油", units=[u])
        self._refresh_info()
        self.map_view.update()

    def _order_quick_turnaround(self):
        u = self.selected_unit
        if u is None:
            self._log("快速转向：请先选中一个单位")
            return
        if u.get("category") not in basemod.AIR_CATS:
            self._log(f"{u.get('name')} 不是航空单位，不能快速转向", units=[u])
            return
        base = self._base_by_id(u.get("home_base"))
        if base is None:
            self._log(f"{u.get('name')}：没有母基地，无法快速转向", units=[u])
            return
        near, _, d = self._unit_near_base(u)
        if near:
            self._park_unit(u, rearm=True)
            self._log(f"{u.get('name')} 快速转向：重新挂载/加油，待命", units=[u])
            return
        home = list(geo.to_xy(float(base["lat"]), float(base["lon"]),
                              self.ref_lat, self.ref_lon))
        self._set_unit_script(
            u, [{"mode": "rtb", "home": home,
                 "speed_mps": self._default_speed(u)}])
        u["standby_on_arrival"] = True
        u["rearm_on_arrival"] = True
        self._log(f"{u.get('name')} 快速转向：返航 {base.get('name')} 后重新挂载/加油"
                  f"（约 {d / 1000:.0f} km）", units=[u])

    def _on_unit_order_complete(self, u, ev):
        """处理返航到达事件：待命 / 快速转向；航空单位返航即落地待命。"""
        if ev.get("mode") == "rtb":
            if u.get("standby_on_arrival") or u.get("category") in basemod.AIR_CATS:
                rearm = bool(u.get("rearm_on_arrival"))
                self._park_unit(u, rearm=rearm)
                return True
        return False

    # ---------------- 坚守位置 ----------------
    def _order_hold_position(self):
        u = self.selected_unit
        if u is None:
            self._log("坚守位置：请先选中一个单位")
            return
        self._set_unit_script(u, [{"mode": "hold"}])
        self._log(f"{u.get('name')} 坚守位置", units=[u])

    # ---------------- 选择新基地（不改单位位置） ----------------
    def _open_select_home_base_dialog(self):
        u = self.selected_unit
        if u is None:
            self._log("选择新基地：请先选中一个单位")
            return
        bases = [b for b in self.bases
                 if b.get("nation") == u.get("nation")
                 and basemod.compatible_unit(u, b)]
        if not bases:
            self._log("选择新基地：没有可用的兼容基地")
            return
        dlg = QDialog(self)
        dlg.setWindowTitle(f"选择新基地 — {u.get('name', '')}")
        dlg.resize(540, 440)
        lay = QVBoxLayout(dlg)
        cur = self._base_by_id(u.get("home_base"))
        lay.addWidget(QLabel(
            f"单位：{u.get('name')}（{u.get('category')}）　"
            f"当前母基地：{cur.get('name') if cur else '无'}"))
        lst = QListWidget()
        lst.setFont(QFont("Microsoft YaHei UI", 9))
        for b in bases:
            n = len(basemod.stationed_units(self.deployed_units, b.get("id")))
            it = QListWidgetItem(
                f"{b.get('name')}  ·  "
                f"{BASE_CAT_LABEL.get(b.get('category'), b.get('category'))}  ·  驻 {n}")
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
        self._set_unit_home_base(u, base)

    def _set_unit_home_base(self, u, base):
        if u is None or base is None:
            return
        old = u.get("home_base")
        if old == base.get("id"):
            return
        u["home_base"] = base.get("id")
        if u.get("standby"):
            self._relayout_base(base, only_standby=True)
        self._refresh_base_list()
        self._refresh_info()
        self._log(f"{u.get('name')} 选择新基地：{base.get('name')}", units=[u])

    # ---------------- 弹仓窗口 ----------------
    def _open_magazine_dialog(self):
        u = self.selected_unit
        if u is None:
            self._log("弹仓：请先选中一个单位")
            return
        dlg = QDialog(self)
        dlg.setWindowTitle(f"弹仓 · Magazines — {u.get('name', '')}")
        dlg.resize(640, 480)
        lay = QVBoxLayout(dlg)
        info = QLabel("")
        info.setWordWrap(True)
        lay.addWidget(info)
        lst = QListWidget()
        lst.setFont(QFont("Microsoft YaHei UI", 9))
        lay.addWidget(lst, 1)

        def refresh():
            base = self._base_by_id(u.get("home_base"))
            near, _, d = self._unit_near_base(u)
            if base is not None and d is not None:
                where = (f"{base.get('name')}（{d / 1000:.0f} km）"
                         + ("，在基地补给范围内" if near else "，超出 80 km"))
            else:
                where = "无母基地"
            fuel = float(u.get("fuel", 0.0) or 0.0)
            stock = ""
            if base is not None:
                cap = base.get("capacity") or {}
                if "ammo_kg" in cap or "fuel_kg" in cap:
                    stock = (f"<br><span style='color:#7d8894'>基地库存</span>　"
                             f"弹药 {float(cap.get('ammo_kg', 0.0)):.0f} kg · "
                             f"燃油 {float(cap.get('fuel_kg', 0.0)):.0f} kg")
            info.setText(
                f"<b>{u.get('name')}</b>　{u.get('state')}"
                + ("（待命）" if u.get("standby") else "")
                + f"　燃油 {fuel * 100:.0f}%<br>"
                f"<span style='color:#7d8894'>母基地</span>　{where}"
                + stock)
            lst.clear()
            max_by_id = self._max_weapon_counts(u)
            for w in u.get("weapons", []):
                wid = w.get("weapon")
                wd = self.weapons_by_id.get(wid, {})
                mx = max_by_id.get(wid, "?")
                lst.addItem(
                    f"{wd.get('name', wid)}  ·  "
                    f"{w.get('count', 0)}/{mx}  ·  "
                    f"{wd.get('kind', '')}  ·  "
                    f"射程 {float(wd.get('range_max_m', 0)) / 1000:.0f} km  ·  "
                    f"PK {wd.get('pk', '—')}")
            if lst.count() == 0:
                lst.addItem("（无武器）")

        refresh()
        row = QHBoxLayout()
        b_reload = QPushButton("装填")
        b_refuel = QPushButton("加满燃油")
        b_close = QPushButton("关闭")
        b_reload.clicked.connect(lambda: (self._order_reload(), refresh()))
        b_refuel.clicked.connect(lambda: (self._order_refuel(), refresh()))
        b_close.clicked.connect(dlg.reject)
        row.addWidget(b_reload)
        row.addWidget(b_refuel)
        row.addStretch(1)
        row.addWidget(b_close)
        lay.addLayout(row)
        dlg.exec()
