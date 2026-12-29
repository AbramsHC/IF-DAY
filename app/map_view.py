# -*- coding: utf-8 -*-
"""主地图视图：2D 海陆轮廓 + 基地符号 + 缩放/平移/选点。"""

from __future__ import annotations

import math

from PySide6.QtCore import Qt, QPointF, Signal
from PySide6.QtGui import (QColor, QFont, QPainter, QPainterPath, QPen,
                           QPolygonF)
from PySide6.QtWidgets import QWidget

from sim import geo

SEA = QColor("#0d1a24")
LAND = QColor("#202b23")
COAST = QColor("#41594a")
GRID = QColor(255, 255, 255, 16)
TEXT = QColor("#9aa7b4")
ACCENT = QColor("#5b9dd9")

CAT_STYLE = {
    "airbase": ("#6ab7e8", "air"),
    "naval_base": ("#4fa3d1", "naval"),
    "radar_site": ("#8fc76b", "radar"),
    "sam_site": ("#d1a34f", "sam"),
    "command_post": ("#d17e7e", "cmd"),
    "missile_site": ("#d17e7e", "missile"),
    "depot": ("#9aa7b4", "depot"),
    "ground_base": ("#c9a86b", "cmd"),
}

NATION_COLOR = {"CN": "#ff0000", "US": "#5b9dd9", "RU": "#58b36b",
                "TW": "#c7d0da", "JP": "#c7d0da"}

SHIP_CATEGORIES = {
    "carrier", "cruiser", "destroyer", "frigate", "corvette", "missile_boat",
    "amphibious", "auxiliary_supply", "hospital", "salvage",
    "submarine_support", "minesweeper", "training",
}
AIR_CATEGORIES = {"fighter", "bomber", "aew", "ew", "transport", "tanker", "trainer", "uav"}


def unit_shape(cat: str) -> str:
    if cat == "submarine":
        return "sub"
    if cat in SHIP_CATEGORIES:
        return "ship"
    if cat == "helicopter":
        return "heli"
    if cat in AIR_CATEGORIES:
        return "air"
    if cat in ("sam", "ground_vehicle", "coastal_battery"):
        return "ground"
    return "other"


class MapView(QWidget):
    base_selected = Signal(dict)
    unit_selected = Signal(dict)

    def __init__(self, map_data: dict, bases: list, units: list | None = None, parent=None):
        super().__init__(parent)
        self.map_data = map_data
        self.bases = bases
        self.units = units or []
        self.ref_lat = float(map_data.get("ref", {}).get("lat", 25.0))
        self.ref_lon = float(map_data.get("ref", {}).get("lon", 130.0))
        self.scale = 2.9e-4
        self.offset = QPointF(0.0, 0.0)
        self.selected = None
        self._drag_from = None
        self._drag_origin = None
        self._user_moved = False
        self.setMouseTracking(True)
        self.setMinimumSize(480, 360)
        self.setFocusPolicy(Qt.StrongFocus)
        self._fit()

    # ---------- 坐标变换 ----------
    def _xy(self, lat: float, lon: float):
        return geo.to_xy(lat, lon, self.ref_lat, self.ref_lon)

    def _screen(self, lat: float, lon: float) -> QPointF:
        x, y = self._xy(lat, lon)
        return QPointF(x * self.scale + self.offset.x(), -y * self.scale + self.offset.y())

    def _fit(self):
        b = self.map_data.get("bounds", {})
        west, east = b.get("west", 105.0), b.get("east", 150.0)
        south, north = b.get("south", 5.0), b.get("north", 45.0)
        x0, y0 = self._xy(south, west)
        x1, y1 = self._xy(north, east)
        w, h = max(self.width(), 1), max(self.height(), 1)
        sx = w * 0.96 / max(x1 - x0, 1.0)
        sy = h * 0.96 / max(y1 - y0, 1.0)
        self.scale = min(sx, sy)
        cx, cy = (x0 + x1) * 0.5, (y0 + y1) * 0.5
        self.offset = QPointF(w * 0.5 - cx * self.scale, h * 0.5 + cy * self.scale)
        self._user_moved = False

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not self._user_moved:
            self._fit()

    def center_on(self, base: dict):
        p = self._screen(float(base["lat"]), float(base["lon"]))
        center = QPointF(self.width() * 0.5, self.height() * 0.5)
        self.offset += center - p
        self._user_moved = True
        self.update()

    def select_base(self, base: dict):
        self.selected = base
        self.update()

    def select_unit(self, unit: dict):
        self.selected = unit
        self.update()

    # ---------- 交互 ----------
    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        if delta == 0:
            return
        factor = 1.15 if delta > 0 else 1.0 / 1.15
        pos = event.position()
        wx = (pos.x() - self.offset.x()) / self.scale
        wy = -(pos.y() - self.offset.y()) / self.scale
        new_scale = self.scale * factor
        if not (1.0e-5 < new_scale < 2.0e-2):
            return
        self.scale = new_scale
        self.offset = QPointF(pos.x() - wx * new_scale, pos.y() + wy * new_scale)
        self._user_moved = True
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_from = event.position()
            self._drag_origin = QPointF(self.offset)
        elif event.button() == Qt.RightButton:
            self._pick(event.position())

    def mouseMoveEvent(self, event):
        if self._drag_from is not None:
            d = event.position() - self._drag_from
            if abs(d.x()) + abs(d.y()) > 3:
                self._user_moved = True
            self.offset = self._drag_origin + d
            self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self._drag_from is not None:
            d = event.position() - self._drag_from
            if abs(d.x()) + abs(d.y()) <= 3:
                self._pick(event.position())
        self._drag_from = None
        self._drag_origin = None

    def _pick(self, pos: QPointF):
        best, best_d, kind = None, 1e9, None
        for u in self.units:
            p = self._screen(float(u["lat"]), float(u["lon"]))
            d = math.hypot(p.x() - pos.x(), p.y() - pos.y())
            if d < best_d:
                best, best_d, kind = u, d, "unit"
        for b in self.bases:
            p = self._screen(float(b["lat"]), float(b["lon"]))
            d = math.hypot(p.x() - pos.x(), p.y() - pos.y()) - 2.0
            if d < best_d:
                best, best_d, kind = b, d, "base"
        if best is not None and best_d <= 12.0:
            self.selected = best
            if kind == "unit":
                self.unit_selected.emit(best)
            else:
                self.base_selected.emit(best)
            self.update()

    # ---------- 绘制 ----------
    def paintEvent(self, event):
        qp = QPainter(self)
        qp.setRenderHint(QPainter.Antialiasing, True)
        qp.fillRect(self.rect(), SEA)

        self._draw_grid(qp)
        self._draw_land(qp)
        self._draw_bases(qp)
        self._draw_units(qp)
        self._draw_scale(qp)
        self._draw_title(qp)

    def _draw_grid(self, qp: QPainter):
        qp.setPen(QPen(GRID, 1))
        font = QFont("Consolas", 8)
        qp.setFont(font)
        b = self.map_data.get("bounds", {})
        for lon in range(105, 151, 5):
            pts = [self._screen(b.get("south", 5.0), lon), self._screen(b.get("north", 45.0), lon)]
            qp.drawLine(pts[0], pts[1])
            if lon % 10 == 0:
                qp.setPen(QPen(TEXT, 1))
                qp.drawText(pts[1] + QPointF(2, 12), f"{lon}E")
                qp.setPen(QPen(GRID, 1))
        for lat in range(5, 46, 5):
            pts = [self._screen(lat, b.get("west", 105.0)), self._screen(lat, b.get("east", 150.0))]
            qp.drawLine(pts[0], pts[1])
            if lat % 10 == 0:
                qp.setPen(QPen(TEXT, 1))
                qp.drawText(pts[0] + QPointF(4, -4), f"{lat}N")
                qp.setPen(QPen(GRID, 1))

    def _draw_land(self, qp: QPainter):
        path = QPainterPath()
        path.setFillRule(Qt.OddEvenFill)
        for poly in self.map_data.get("land", []):
            for ring in poly:
                if len(ring) < 3:
                    continue
                pg = QPolygonF([self._screen(p[1], p[0]) for p in ring])
                path.addPolygon(pg)
        qp.fillPath(path, LAND)
        qp.setPen(QPen(COAST, 1))
        qp.drawPath(path)

    def _draw_bases(self, qp: QPainter):
        show_labels = self.scale > 3.0e-4
        for b in self.bases:
            p = self._screen(float(b["lat"]), float(b["lon"]))
            if not (-20 < p.x() < self.width() + 20 and -20 < p.y() < self.height() + 20):
                continue
            cat = b.get("category", "depot")
            color, shape = CAT_STYLE.get(cat, ("#9aa7b4", "depot"))
            self._draw_symbol(qp, p, shape, QColor(color))
            if self.selected is b:
                qp.setPen(QPen(ACCENT, 1))
                qp.setBrush(Qt.NoBrush)
                qp.drawEllipse(p, 9, 9)
            if show_labels or self.selected is b:
                qp.setPen(QPen(QColor("#cfd8e3"), 1))
                qp.setFont(QFont("Microsoft YaHei UI", 8))
                qp.drawText(p + QPointF(8, -6), b.get("name", ""))

    @staticmethod
    def _draw_symbol(qp: QPainter, p: QPointF, shape: str, color: QColor):
        qp.setPen(QPen(color, 1.2))
        qp.setBrush(Qt.NoBrush)
        if shape == "air":
            pg = QPolygonF([p + QPointF(0, -5), p + QPointF(-5, 4), p + QPointF(5, 4)])
            qp.drawPolygon(pg)
        elif shape == "naval":
            qp.drawRect(p.x() - 4, p.y() - 4, 8, 8)
        elif shape == "radar":
            qp.drawEllipse(p, 4, 4)
            qp.drawLine(p + QPointF(-6, 0), p + QPointF(6, 0))
        elif shape == "sam":
            pg = QPolygonF([p + QPointF(0, -5), p + QPointF(5, 0), p + QPointF(0, 5), p + QPointF(-5, 0)])
            qp.drawPolygon(pg)
        elif shape == "cmd":
            qp.drawRect(p.x() - 4, p.y() - 4, 8, 8)
            qp.drawLine(p + QPointF(-4, -4), p + QPointF(4, 4))
        else:
            qp.drawEllipse(p, 3, 3)

    def _draw_units(self, qp: QPainter):
        show_labels = self.scale > 6.0e-4
        for u in self.units:
            p = self._screen(float(u["lat"]), float(u["lon"]))
            if not (-30 < p.x() < self.width() + 30 and -30 < p.y() < self.height() + 30):
                continue
            color = QColor(NATION_COLOR.get(u.get("nation", ""), "#c7d0da"))
            self._draw_unit_symbol(qp, p, unit_shape(u.get("category", "")), color)
            if self.selected is u:
                qp.setPen(QPen(ACCENT, 1))
                qp.setBrush(Qt.NoBrush)
                qp.drawEllipse(p, 8, 8)
            if show_labels or self.selected is u:
                qp.setPen(QPen(QColor("#cfd8e3"), 1))
                qp.setFont(QFont("Microsoft YaHei UI", 8))
                qp.drawText(p + QPointF(7, -5), u.get("name", ""))

    @staticmethod
    def _draw_unit_symbol(qp: QPainter, p: QPointF, shape: str, color: QColor):
        qp.setPen(QPen(color, 1.2))
        qp.setBrush(QColor(color.red(), color.green(), color.blue(), 60))
        if shape == "ship":
            pg = QPolygonF([p + QPointF(-5, 0), p + QPointF(-2, -2.5), p + QPointF(3, -2.5),
                            p + QPointF(5, 0), p + QPointF(2, 2.5), p + QPointF(-3, 2.5)])
            qp.drawPolygon(pg)
        elif shape == "sub":
            qp.drawEllipse(p, 4.5, 2.0)
        elif shape == "air":
            pg = QPolygonF([p + QPointF(0, -4), p + QPointF(-4, 3), p + QPointF(0, 1.5), p + QPointF(4, 3)])
            qp.drawPolygon(pg)
        elif shape == "heli":
            pg = QPolygonF([p + QPointF(0, -4), p + QPointF(3, 0), p + QPointF(0, 4), p + QPointF(-3, 0)])
            qp.drawPolygon(pg)
        elif shape == "ground":
            qp.drawRect(p.x() - 2.5, p.y() - 2.5, 5, 5)
        else:
            qp.drawEllipse(p, 3, 3)

    def _draw_scale(self, qp: QPainter):
        # 选一个整数公里，让比例尺在 80~160 px
        km_per_px = 1.0 / self.scale / 1000.0
        want = 110.0 * km_per_px
        for km in (20, 50, 100, 200, 500, 1000, 2000, 5000):
            if km >= want:
                break
        px = km / km_per_px
        x0, y0 = 16, self.height() - 22
        qp.setPen(QPen(TEXT, 1))
        qp.drawLine(QPointF(x0, y0), QPointF(x0 + px, y0))
        qp.drawLine(QPointF(x0, y0 - 4), QPointF(x0, y0 + 4))
        qp.drawLine(QPointF(x0 + px, y0 - 4), QPointF(x0 + px, y0 + 4))
        qp.setFont(QFont("Consolas", 8))
        qp.drawText(QPointF(x0, y0 - 6), f"{km} km")

    def _draw_title(self, qp: QPainter):
        qp.setPen(QPen(TEXT, 1))
        qp.setFont(QFont("Microsoft YaHei UI", 10, QFont.Bold))
        qp.drawText(QPointF(14, 20), self.map_data.get("name", ""))
        qp.setFont(QFont("Consolas", 8))
        qp.setPen(QPen(QColor("#6b7785"), 1))
        qp.drawText(QPointF(14, 36), "NATURAL EARTH 1:110M  ·  2D VIEW")
