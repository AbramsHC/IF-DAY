#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""指挥界面与数据（Stage 4）。

- 右侧栏：单位武器、单位燃油、接触态势
- 接触态势窗口 + 接触标记 + 接触过滤
- 损失与消耗
- 想定简报
- 数据库浏览器
"""
from __future__ import annotations

import html
import json
from collections import Counter

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox,
                               QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QPushButton, QTextEdit,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout)

from sim import geo, detect, engagement

CONTACT_LABEL = {"friendly": "友方", "hostile": "敌方", "unknown": "不明"}
CONTACT_COLOR = {"friendly": "#8fc76b", "hostile": "#d17e7e",
                 "unknown": "#b0b8c2"}
DOCTRINE_LABEL = {"free": "自由", "tight": "严格", "hold": "禁止"}


class DataUIMixin:
    # ---------------- 接触 ----------------
    def _contact_class(self, target, viewer=None):
        uid = target.get("uid")
        mark = getattr(self, "contact_marks", {}).get(uid)
        if mark in ("friendly", "hostile", "unknown"):
            return mark
        if viewer is None:
            viewer = self.selected_unit
        if viewer is not None and target.get("nation") == viewer.get("nation"):
            return "friendly"
        return "hostile"

    def _contact_rows_for(self, viewer):
        if viewer is None:
            return []
        flt = getattr(self, "contact_filter", {}) or {}
        by_uid = {x.get("uid"): x for x in self.deployed_units}
        rows = []
        for c in self._contacts_for(viewer):
            if c.get("dead") or not c.get("detected"):
                continue
            target = by_uid.get(c.get("id"))
            if target is None:
                continue
            cls = self._contact_class(target, viewer)
            if not flt.get(cls, True):
                continue
            d = geo.haversine_m(float(viewer["lat"]), float(viewer["lon"]),
                                float(target["lat"]), float(target["lon"]))
            brg = geo.bearing_deg(float(viewer["lat"]), float(viewer["lon"]),
                                  float(target["lat"]), float(target["lon"]))
            sensor_names = []
            for ring in viewer.get("_sensor_rings", []):
                if detect.sensor_detects(viewer, target, ring, d):
                    sensor_names.append(ring.get("name") or ring.get("kind") or "?")
            rows.append({
                "uid": target.get("uid"), "target": target, "cls": cls,
                "name": target.get("name") or target.get("uid"),
                "category": target.get("category", ""),
                "nation": target.get("nation", ""),
                "distance_m": d, "bearing": brg,
                "sensors": sensor_names,
            })
        rows.sort(key=lambda r: r["distance_m"])
        return rows

    def _refresh_sidebar_extras(self, u):
        if not hasattr(self, "weapons_status_label"):
            return
        if u is None:
            self.weapons_status_label.setText("—")
            self.fuel_label.setText("—")
            self.contact_label.setText("—")
            return
        # 武器
        max_by_id = {}
        if hasattr(self, "_max_weapon_counts"):
            max_by_id = self._max_weapon_counts(u)
        parts = []
        for w in u.get("weapons", []):
            wid = w.get("weapon")
            wd = self.weapons_by_id.get(wid, {})
            cnt = int(w.get("count", 0))
            mx = max_by_id.get(wid, "?")
            parts.append(
                f"{wd.get('name', wid)}  <span style='color:#7d8894'>"
                f"{cnt}/{mx} · {float(wd.get('range_max_m', 0)) / 1000:.0f} km"
                f" · {wd.get('kind', '')}</span>")
        self.weapons_status_label.setText(
            "<div style='line-height:140%'>"
            + ("<br>".join(parts) if parts else "无武器") + "</div>")
        # 燃油
        fuel = float(u.get("fuel", 0.0) or 0.0)
        rng = float(u.get("_range_m", 0.0) or 0.0)
        base = self._base_by_id(u.get("home_base")) if hasattr(self, "_base_by_id") else None
        txt = f"燃油 {fuel * 100:.0f}%"
        if rng > 0.0:
            txt += f" · 剩余航程 {rng * fuel / 1000.0:.0f} km"
        else:
            txt += " · 剩余航程 —"
        if base is not None:
            d = geo.haversine_m(float(u["lat"]), float(u["lon"]),
                                float(base["lat"]), float(base["lon"]))
            txt += f" · 距 {base.get('name')} {d / 1000.0:.0f} km"
            if rng > 0.0:
                need = d / rng * 100.0
                txt += f" · 返航约需 {need:.1f}%"
            else:
                txt += " · 返航约需 —"
        if fuel <= 0.0:
            txt += " <span style='color:#d17e7e'>（燃油耗尽）</span>"
        self.fuel_label.setText(txt)
        # 接触
        rows = self._contact_rows_for(u)
        counts = {"friendly": 0, "hostile": 0, "unknown": 0}
        for r in rows:
            counts[r["cls"]] = counts.get(r["cls"], 0) + 1
        if not rows:
            self.contact_label.setText("无探测接触")
            return
        lines = [
            f"探测到 {len(rows)} 个接触"
            f"（敌 {counts['hostile']} / 友 {counts['friendly']} / 不明 {counts['unknown']}）"
        ]
        for r in rows[:3]:
            color = CONTACT_COLOR.get(r["cls"], "#b0b8c2")
            lines.append(
                f"<span style='color:{color}'>[{CONTACT_LABEL.get(r['cls'], r['cls'])}]</span> "
                f"{html.escape(str(r['name']))} · {r['distance_m'] / 1000.0:.0f} km · "
                f"{r['bearing']:.0f}°")
        self.contact_label.setText("<div style='line-height:140%'>"
                                   + "<br>".join(lines) + "</div>")

    def _open_contact_status_window(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("接触态势 · Contact Status")
        dlg.resize(1000, 620)
        lay = QVBoxLayout(dlg)
        info = QLabel("—")
        info.setTextFormat(Qt.RichText)
        info.setWordWrap(True)
        lay.addWidget(info)
        tree = QTreeWidget()
        tree.setRootIsDecorated(False)
        tree.setAlternatingRowColors(True)
        tree.setFont(QFont("Microsoft YaHei UI", 9))
        tree.setHeaderLabels(["分类", "名称", "类型", "距离 km", "方位", "BDI",
                              "探测传感器"])
        for i, w in enumerate((70, 180, 100, 80, 70, 190, 220)):
            tree.setColumnWidth(i, w)
        lay.addWidget(tree, 1)

        def refresh():
            viewer = self.selected_unit
            tree.clear()
            if viewer is None:
                info.setText("请先选中一个单位。")
                return
            rows = self._contact_rows_for(viewer)
            counts = {"friendly": 0, "hostile": 0, "unknown": 0}
            for r in rows:
                counts[r["cls"]] = counts.get(r["cls"], 0) + 1
                it = QTreeWidgetItem([
                    CONTACT_LABEL.get(r["cls"], r["cls"]),
                    str(r["name"]),
                    r["category"],
                    f"{r['distance_m'] / 1000.0:.0f}",
                    f"{r['bearing']:.0f}°",
                    f"{r['bearing']:.0f}° / {r['distance_m'] / 1000.0:.0f} km / {r['category']}",
                    "、".join(r["sensors"]) or "—",
                ])
                it.setData(0, Qt.UserRole, r["uid"])
                color = QColor(CONTACT_COLOR.get(r["cls"], "#b0b8c2"))
                for ci in range(7):
                    it.setForeground(ci, color)
                tree.addTopLevelItem(it)
            viewer_wcs = (viewer or {}).get("wcs") or {}
            roe = (viewer or {}).get("roe")
            flt = getattr(self, "contact_filter", {}) or {}
            flt_txt = "/".join(
                f"{CONTACT_LABEL[k]}{'✓' if flt.get(k, True) else '✗'}"
                for k in ("friendly", "hostile", "unknown"))
            info.setText(
                f"<b>{html.escape(str(viewer.get('name', '?')))}</b>　"
                f"WCS 对空 {DOCTRINE_LABEL.get(viewer_wcs.get('air'), viewer_wcs.get('air', '—'))} · "
                f"对海 {DOCTRINE_LABEL.get(viewer_wcs.get('surface'), viewer_wcs.get('surface', '—'))} · "
                f"对潜 {DOCTRINE_LABEL.get(viewer_wcs.get('sub'), viewer_wcs.get('sub', '—'))} · "
                f"对陆 {DOCTRINE_LABEL.get(viewer_wcs.get('land'), viewer_wcs.get('land', '—'))}　"
                f"ROE {DOCTRINE_LABEL.get(roe, roe or '—')}　"
                f"WRA {engagement.wra_summary(viewer)}<br>"
                f"接触 {len(rows)} 个（敌 {counts['hostile']} / 友 {counts['friendly']} / 不明 {counts['unknown']}）"
                f"　过滤：{flt_txt}　（BDI = 方位/距离/识别）"
                f"　双击敌方接触：全部武器打击")

        def strike_contact(item, *_):
            uid = item.data(0, Qt.UserRole)
            target = next((x for x in self.deployed_units
                           if x.get("uid") == uid), None)
            viewer = self.selected_unit
            if viewer is None or target is None:
                return
            if not self._target_is_hostile(viewer, target):
                self._log("全部武器打击：只能打击敌方接触")
                return
            if self._quick_strike(viewer, target):
                refresh()
                self._refresh_info()
                self.map_view.update()

        tree.itemDoubleClicked.connect(strike_contact)

        def apply_mark(mark):
            items = tree.selectedItems()
            if not items:
                self._log("接触标记：请先在列表中选择一行")
                return
            for it in items:
                uid = it.data(0, Qt.UserRole)
                if uid:
                    self.contact_marks[uid] = mark
            self._log(f"接触标记：{len(items)} 个接触 → "
                      f"{CONTACT_LABEL.get(mark, mark)}",
                      units=[self.selected_unit] if self.selected_unit else None)
            refresh()
            self._refresh_info()
            self.map_view.update()

        row = QHBoxLayout()
        b_strike = QPushButton("全部武器打击")
        b_strike.clicked.connect(
            lambda checked=False: strike_contact(tree.selectedItems()[0])
            if tree.selectedItems() else self._log("全部武器打击：请先选择一个接触"))
        row.addWidget(b_strike)
        for text, mark in (("标记敌方", "hostile"), ("标记友方", "friendly"),
                           ("标记不明", "unknown")):
            b = QPushButton(text)
            b.clicked.connect(lambda checked=False, m=mark: apply_mark(m))
            row.addWidget(b)
        b_refresh = QPushButton("刷新")
        b_refresh.clicked.connect(refresh)
        row.addWidget(b_refresh)
        row.addStretch(1)
        b_close = QPushButton("关闭")
        b_close.clicked.connect(dlg.reject)
        row.addWidget(b_close)
        lay.addLayout(row)
        refresh()
        dlg.exec()

    def _mark_contact(self, mark):
        viewer = self.selected_unit
        if viewer is None:
            self._log("接触标记：请先选中一个单位")
            return
        rows = self._contact_rows_for(viewer)
        if not rows:
            self._log(f"{viewer.get('name')} 当前没有可标记的探测接触")
            return
        dlg = QDialog(self)
        dlg.setWindowTitle(f"标记接触为{CONTACT_LABEL.get(mark, mark)}")
        dlg.resize(620, 420)
        lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel(
            f"单位：{viewer.get('name')}　选择要标记的接触："))
        lst = QListWidget()
        for r in rows:
            it = QListWidgetItem(
                f"[{CONTACT_LABEL.get(r['cls'], r['cls'])}] {r['name']} · "
                f"{r['category']} · {r['distance_m'] / 1000.0:.0f} km · "
                f"{r['bearing']:.0f}°")
            it.setData(Qt.UserRole, r["uid"])
            lst.addItem(it)
        lst.setCurrentRow(0)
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
        uid = it.data(Qt.UserRole)
        self.contact_marks[uid] = mark
        self._log(f"接触标记：{it.text()} → {CONTACT_LABEL.get(mark, mark)}",
                  units=[viewer])
        self._refresh_info()
        self.map_view.update()

    def _open_contact_filter_dialog(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("接触过滤")
        lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel("在接触态势窗口中显示哪些分类："))
        boxes = {}
        flt = getattr(self, "contact_filter", {}) or {}
        for key in ("friendly", "hostile", "unknown"):
            cb = QCheckBox(CONTACT_LABEL[key])
            cb.setChecked(bool(flt.get(key, True)))
            boxes[key] = cb
            lay.addWidget(cb)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        lay.addWidget(buttons)
        if dlg.exec() != QDialog.Accepted:
            return
        self.contact_filter = {k: cb.isChecked() for k, cb in boxes.items()}
        self._log("接触过滤已更新：" + "、".join(
            f"{CONTACT_LABEL[k]}={'显示' if v else '隐藏'}"
            for k, v in self.contact_filter.items()))
        self._refresh_info()

    # ---------------- 损失与消耗 ----------------
    def _format_losses_html(self):
        esc = html.escape
        stats = getattr(self, "stats", {}) or {}
        shots = stats.get("shots") or {}
        dmg = stats.get("damage") or {}
        misses = stats.get("misses") or {}
        intercepts = stats.get("intercepts") or {}
        losses = stats.get("losses") or []
        alive = Counter()
        dead = Counter()
        for u in self.deployed_units:
            if u.get("state") == "dead":
                dead[u.get("nation", "?")] += 1
            else:
                alive[u.get("nation", "?")] += 1
        total_shots = sum(int(v) for v in shots.values())
        total_misses = sum(int(v) for v in misses.values())
        total_damage = sum(float(v) for v in dmg.values())
        parts = [
            "<div style='line-height:145%'>",
            "<div style='color:#8fb3d9;font-size:12px'>LOSSES &amp; EXPENDITURES</div>",
            "<div style='font-size:20px;font-weight:bold'>损失与消耗</div>",
            f"<p>累计射击 <b>{total_shots}</b> 发　未命中 "
            f"<b>{total_misses}</b> 发　累计伤害 "
            f"<b>{total_damage * 100:.1f}%</b>　战损 <b>{len(losses)}</b> 个单位</p>",
            f"<p>导弹拦截　发射 <b>{int(intercepts.get('launched', 0))}</b> 枚　"
            f"成功 <b>{int(intercepts.get('success', 0))}</b>　"
            f"失败 <b>{int(intercepts.get('failure', 0))}</b></p>",
            "<p><span style='color:#7d8894'>当前兵力</span>　"
            + "　".join(f"{esc(nat)}：{alive.get(nat, 0)} 存活"
                        f"（{dead.get(nat, 0)} 战损）"
                        for nat in sorted(set(alive) | set(dead))) + "</p>",
        ]
        if losses:
            parts.append("<h3>战损记录</h3>")
            parts.append("<table cellspacing='0' cellpadding='4' "
                         "style='border-collapse:collapse'>")
            parts.append("<tr style='color:#8fb3d9'>"
                         "<th align='left'>时间</th><th align='left'>单位</th>"
                         "<th align='left'>阵营</th><th align='left'>类别</th>"
                         "<th align='left'>击毁者</th><th align='left'>武器</th></tr>")
            for loss in reversed(losses[-100:]):
                parts.append(
                    "<tr>"
                    f"<td>{esc(str(loss.get('time', '')))}</td>"
                    f"<td>{esc(str(loss.get('name', '?')))}</td>"
                    f"<td>{esc(str(loss.get('nation', '')))}</td>"
                    f"<td>{esc(str(loss.get('category', '')))}</td>"
                    f"<td>{esc(str(loss.get('by', '?')))}</td>"
                    f"<td>{esc(str(loss.get('weapon', '')))}</td>"
                    "</tr>")
            parts.append("</table>")
        else:
            parts.append("<p style='color:#7d8894'>尚无战损记录。</p>")
        if shots:
            parts.append("<h3>弹药消耗</h3>")
            parts.append("<table cellspacing='0' cellpadding='4' "
                         "style='border-collapse:collapse'>")
            parts.append("<tr style='color:#8fb3d9'>"
                         "<th align='left'>武器</th><th align='left'>类型</th>"
                         "<th align='right'>发射</th><th align='right'>未命中</th>"
                         "<th align='right'>累计伤害</th></tr>")
            for wid, cnt in sorted(shots.items(), key=lambda kv: -int(kv[1])):
                wd = self.weapons_by_id.get(wid, {})
                parts.append(
                    "<tr>"
                    f"<td>{esc(str(wd.get('name', wid)))}</td>"
                    f"<td>{esc(str(wd.get('kind', '')))}</td>"
                    f"<td align='right'>{int(cnt)}</td>"
                    f"<td align='right'>{int(misses.get(wid, 0))}</td>"
                    f"<td align='right'>{float(dmg.get(wid, 0.0)) * 100:.1f}%</td>"
                    "</tr>")
            parts.append("</table>")
        else:
            parts.append("<p style='color:#7d8894'>尚无射击记录。</p>")
        parts.append("<p style='color:#7d8894'>统计自本次想定/快速战斗开始累计；"
                     "只统计开火与击毁，装填/加油的基地物资消耗不在本窗口。</p>")
        parts.append("</div>")
        return "".join(parts)

    def _open_losses_window(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("损失与消耗 · Losses & Expenditures")
        dlg.resize(880, 620)
        lay = QVBoxLayout(dlg)
        view = QTextEdit()
        view.setReadOnly(True)
        view.setFont(QFont("Microsoft YaHei UI", 9))
        view.setHtml(self._format_losses_html())
        lay.addWidget(view, 1)
        row = QHBoxLayout()
        b_refresh = QPushButton("刷新")
        b_refresh.clicked.connect(lambda: view.setHtml(self._format_losses_html()))
        b_close = QPushButton("关闭")
        b_close.clicked.connect(dlg.reject)
        row.addWidget(b_refresh)
        row.addStretch(1)
        row.addWidget(b_close)
        lay.addLayout(row)
        timer = QTimer(dlg)
        timer.timeout.connect(lambda: view.setHtml(self._format_losses_html()))
        timer.start(1000)
        dlg.exec()
        timer.stop()

    # ---------------- 想定简报 ----------------
    def _format_briefing_html(self):
        esc = html.escape
        scen = self.scenario or {}
        dt = self.base_time.addSecs(int(self.sim_seconds))
        active_units = [u for u in self.deployed_units
                        if u.get("state") not in ("dead", "dead")]
        unit_counts = Counter(u.get("nation", "?") for u in self.deployed_units)
        alive_counts = Counter(u.get("nation", "?") for u in active_units)
        base_counts = Counter(b.get("nation", "?") for b in self.bases)
        missions = getattr(self, "missions", [])
        features_on = []
        if hasattr(self, "FEATURE_INFO") and hasattr(self, "_feature_on"):
            features_on = [label for key, label, _ in self.FEATURE_INFO
                           if self._feature_on(key)]
        parts = [
            "<div style='line-height:145%'>",
            "<div style='color:#8fb3d9;font-size:12px'>SCENARIO BRIEFING</div>",
            f"<div style='font-size:20px;font-weight:bold'>{esc(str(scen.get('name', '?')))}</div>",
            f"<p>想定时间：{dt.toString('yyyy-MM-dd HH:mm:ss')}　"
            f"玩家阵营：{esc(getattr(self, 'player_nation', 'CN'))}"
            "（可在 模式 → 玩家阵营 切换）</p>",
            f"<h3>想定说明</h3><p>{esc(str(scen.get('notes', '') or '（无说明）'))}</p>",
            "<h3>当前态势</h3><p>"
            + "　".join(f"{esc(nat)}：{unit_counts.get(nat, 0)} 个单位"
                        f"（存活 {alive_counts.get(nat, 0)}）"
                        for nat in sorted(unit_counts)) + "</p>",
            "<p>基地：" + "　".join(
                f"{esc(nat)} {n} 个" for nat, n in sorted(base_counts.items()))
            + f"　参考点：{len(getattr(self, 'ref_points', []))} 个"
            + f"　当前任务：{len(missions)} 个</p>",
            "<h3>任务简报</h3>",
        ]
        if missions:
            parts.append("<table cellspacing='0' cellpadding='4' "
                         "style='border-collapse:collapse'>"
                         "<tr style='color:#8fb3d9'>"
                         "<th align='left'>任务</th><th align='left'>类型</th>"
                         "<th align='left'>状态</th><th align='left'>单位</th></tr>")
            for m in missions:
                parts.append(
                    "<tr>"
                    f"<td>{esc(str(m.get('name', '?')))}</td>"
                    f"<td>{esc(str(m.get('type', '')))}</td>"
                    f"<td>{esc(str(m.get('state', '')))}</td>"
                    f"<td>{len(m.get('units', []))}</td>"
                    "</tr>")
            parts.append("</table>")
        else:
            parts.append("<p style='color:#7d8894'>当前没有活动任务。</p>")
        parts.append(
            "<p>可使用「任务」菜单建立巡逻/打击/护航/反潜等任务；使用「单位」菜单"
            "下达航线、攻击、出动/待命与补给；使用「接触」菜单查看/标记接触；"
            "使用「工具 → 数据库浏览器」查询单位、武器、传感器与基地参数。</p>")
        parts.append("<h3>想定特性</h3><p>"
                     + (esc("、".join(features_on)) if features_on else "（全部关闭）")
                     + "</p>")
        parts.append("</div>")
        return "".join(parts)

    def _open_briefing(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("想定简报 · Scenario Briefing")
        dlg.resize(820, 640)
        lay = QVBoxLayout(dlg)
        view = QTextEdit()
        view.setReadOnly(True)
        view.setFont(QFont("Microsoft YaHei UI", 9))
        view.setHtml(self._format_briefing_html())
        lay.addWidget(view, 1)
        row = QHBoxLayout()
        row.addStretch(1)
        b_close = QPushButton("关闭")
        b_close.clicked.connect(dlg.reject)
        row.addWidget(b_close)
        lay.addLayout(row)
        dlg.exec()

    # ---------------- 数据库浏览器 ----------------
    def _db_list_label(self, kind, obj):
        name = obj.get("name") or obj.get("id") or "?"
        if kind == "units":
            return f"{name}  ·  {obj.get('category', '')}  ·  {obj.get('nation', '')}"
        if kind == "weapons":
            return f"{name}  ·  {obj.get('kind', '')}"
        if kind == "sensors":
            return f"{name}  ·  {obj.get('kind', '')}"
        if kind == "bases":
            return f"{name}  ·  {obj.get('category', '')}  ·  {obj.get('nation', '')}"
        return str(name)

    def _format_db_detail(self, kind, obj):
        esc = html.escape
        labels = {
            "id": "ID", "name": "名称", "nation": "阵营", "service": "军种",
            "category": "类别", "kind": "类型", "type_hint": "类型提示",
            "datalink": "数据链", "performance": "性能", "sensors": "传感器",
            "weapons": "武器", "capacity": "容量", "lat": "纬度", "lon": "经度",
            "confidence": "置信度", "source": "来源", "notes": "备注",
            "roles": "角色", "band": "波段", "range_min_m": "最小射程 m",
            "range_max_m": "最大射程 m", "range_m": "距离 m",
            "speed_mps": "速度 m/s", "warhead_kg": "弹头 kg", "pk": "PK",
            "guidance": "制导", "warhead": "战斗部",
            "reference_rcs_m2": "参考 RCS m²", "reference_acoustic_db": "参考声学 dB",
            "reference_range_m": "参考距离 m", "scan_period_s": "扫描周期 s",
            "track_capacity": "跟踪数量", "min_range_m": "最小距离",
            "latency_ms": "延迟 ms", "share_ratio": "共享比例",
            "oob_count": "编制数量",
        }
        kind_label = {"units": "单位", "weapons": "武器", "sensors": "传感器",
                      "bases": "基地", "datalinks": "数据链"}.get(kind, kind)
        name = obj.get("name") or obj.get("id") or "?"
        rows = []
        for key, value in obj.items():
            if key == "name":
                continue
            if value is None or value == "":
                continue
            label = labels.get(key, key)
            if key in ("sensors", "weapons"):
                parts = []
                for entry in value:
                    if not isinstance(entry, dict):
                        parts.append(str(entry))
                        continue
                    if key == "sensors":
                        sid = entry.get("sensor")
                        sd = self.sensors_by_id.get(sid, {})
                        parts.append(str(sd.get("name") or sid))
                    else:
                        wid = entry.get("weapon")
                        wd = self.weapons_by_id.get(wid, {})
                        parts.append(f"{wd.get('name') or wid} ×{entry.get('count', '?')}")
                text = "、".join(parts) or "—"
            elif key in ("performance", "capacity") and isinstance(value, dict):
                text = "；".join(f"{k}={v}" for k, v in value.items())
            elif key in ("roles", "guidance") and isinstance(value, list):
                text = "、".join(str(x) for x in value)
            elif key == "datalink":
                dl = getattr(self, "datalinks_by_id", {}).get(value, {})
                text = f"{dl.get('name', value)} ({value})" if dl else str(value)
            elif isinstance(value, (dict, list)):
                text = json.dumps(value, ensure_ascii=False)
                if len(text) > 600:
                    text = text[:600] + "…"
            else:
                text = str(value)
            rows.append(
                "<tr>"
                f"<td style='color:#7d8894;padding:2px 12px 2px 0;"
                f"vertical-align:top'>{esc(label)}</td>"
                f"<td style='color:#dbe4ee'>{esc(text)}</td></tr>")
        return ("<div style='line-height:140%'>"
                f"<div style='color:#8fb3d9;font-size:12px'>{esc(kind_label)}</div>"
                f"<div style='font-size:19px;font-weight:bold'>{esc(str(name))}</div>"
                "<table cellspacing='0' cellpadding='2'>" + "".join(rows)
                + "</table></div>")

    def _open_database_viewer(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("数据库浏览器 · Database Viewer")
        dlg.resize(1000, 660)
        lay = QVBoxLayout(dlg)
        top = QHBoxLayout()
        cat_combo = QComboBox()
        for label, key in (("单位", "units"), ("武器", "weapons"),
                           ("传感器", "sensors"), ("基地", "bases"),
                           ("数据链", "datalinks")):
            cat_combo.addItem(label, key)
        top.addWidget(QLabel("类别"))
        top.addWidget(cat_combo)
        nat_combo = QComboBox()
        nat_combo.addItem("全部", "ALL")
        nat_combo.addItem("CN", "CN")
        nat_combo.addItem("US", "US")
        nat_combo.addItem("RU", "RU")
        top.addWidget(QLabel("阵营"))
        top.addWidget(nat_combo)
        search = QLineEdit()
        search.setPlaceholderText("搜索名称 / id / 类型 / 备注 ...")
        top.addWidget(search, 1)
        count_label = QLabel("")
        count_label.setStyleSheet("color:#8b96a3;")
        top.addWidget(count_label)
        lay.addLayout(top)
        body = QHBoxLayout()
        lst = QListWidget()
        lst.setFont(QFont("Microsoft YaHei UI", 9))
        lst.setMinimumWidth(320)
        lst.setMaximumWidth(400)
        detail = QTextEdit()
        detail.setReadOnly(True)
        detail.setFont(QFont("Microsoft YaHei UI", 9))
        body.addWidget(lst)
        body.addWidget(detail, 1)
        lay.addLayout(body, 1)

        def refresh_list():
            kind = cat_combo.currentData()
            nat = nat_combo.currentData()
            term = search.text().strip().lower()
            if kind == "units":
                source = self.units
            elif kind == "weapons":
                source = list(self.weapons_by_id.values())
            elif kind == "sensors":
                source = list(self.sensors_by_id.values())
            elif kind == "bases":
                source = self.bases
            else:
                source = getattr(self, "datalinks", [])
            items = []
            for obj in source:
                if kind in ("units", "bases") and nat != "ALL" and obj.get("nation") != nat:
                    continue
                if term:
                    hay = json.dumps(obj, ensure_ascii=False).lower()
                    if term not in hay:
                        continue
                items.append(obj)
            items.sort(key=lambda o: (str(o.get("nation", "")),
                                      str(o.get("category", "")),
                                      str(o.get("name") or o.get("id") or "")))
            lst.blockSignals(True)
            lst.clear()
            for obj in items:
                it = QListWidgetItem(self._db_list_label(kind, obj))
                it.setData(Qt.UserRole, obj)
                lst.addItem(it)
            lst.blockSignals(False)
            count_label.setText(f"{len(items)} 条")
            detail.clear()
            if items:
                lst.setCurrentRow(0)
                detail.setHtml(self._format_db_detail(kind, items[0]))

        def on_select():
            it = lst.currentItem()
            if it is None:
                detail.clear()
                return
            obj = it.data(Qt.UserRole)
            if isinstance(obj, dict):
                detail.setHtml(self._format_db_detail(
                    cat_combo.currentData(), obj))

        def on_category():
            kind = cat_combo.currentData()
            nat_combo.setEnabled(kind in ("units", "bases"))
            if kind not in ("units", "bases"):
                nat_combo.setCurrentIndex(0)
            refresh_list()

        cat_combo.currentIndexChanged.connect(on_category)
        nat_combo.currentIndexChanged.connect(refresh_list)
        search.textChanged.connect(refresh_list)
        lst.currentRowChanged.connect(lambda _row: on_select())
        refresh_list()
        on_category()

        row = QHBoxLayout()
        row.addStretch(1)
        b_close = QPushButton("关闭")
        b_close.clicked.connect(dlg.reject)
        row.addWidget(b_close)
        lay.addLayout(row)
        dlg.exec()
