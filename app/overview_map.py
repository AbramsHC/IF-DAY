# -*- coding: utf-8 -*-
"""全景小地图：整片战区 + 基地/单位 + 当前主视图范围框。

点击小地图 → 主地图居中到该处（手机地图风格的 overview）。
"""

from __future__ import annotations

import math

from PySide6.QtCore import Qt, QPointF, QRectF, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from app.map_view import SEA, LAND, COAST, NATION_COLOR
from sim import geo


class OverviewMap(QWidget):
    clicked = Signal(float, float)

    def __init__(self, map_data: dict, bases: list, units: list, parent=None):
        super().__init__(parent)
        self.map_data = map_data
        self.bases = bases
        self.units = units
        self.view_bounds = None
        b = map_data.get("bounds", {})
        self.west = float(b.get("west", -180.0))
        self.east = float(b.get("east", 180.0))
        self.south = float(b.get("south", -60.0))
        self.north = float(b.get("north", 80.0))
        self.ref_lat = (self.south + self.north) * 0.5
        self.ref_lon = (self.west + self.east) * 0.5
        self.scale = 1.0
        self.ox = 0.0
        self.oy = 0.0
        self.setMinimumHeight(100)
        self.setMaximumHeight(180)
        self.setToolTip("点击全景图：让主地图居中到该处")
        self.setCursor(Qt.PointingHandCursor)
        self._fit()

    def _xy(self, lat: float, lon: float):
        # 全景图需要把 -180 和 +180 放在两侧，不能使用会折返的全球
        # 平面坐标（geo.to_xy），因此这里用等距圆柱直接展开。
        cos0 = math.cos(math.radians(self.ref_lat))
        x = math.radians(lon - self.ref_lon) * cos0 * geo.EARTH_R
        y = math.radians(lat - self.ref_lat) * geo.EARTH_R
        return x, y

    def _latlon(self, x: float, y: float):
        lat = self.ref_lat + math.degrees(y / geo.EARTH_R)
        lon = self.ref_lon + math.degrees(
            x / (geo.EARTH_R * math.cos(math.radians(self.ref_lat))))
        return lat, lon

    def _fit(self):
        w, h = max(self.width(), 1), max(self.height(), 1)
        x0, y0 = self._xy(self.south, self.west)
        x1, y1 = self._xy(self.north, self.east)
        self.scale = min((w - 10) / max(abs(x1 - x0), 1.0),
                         (h - 10) / max(abs(y1 - y0), 1.0))
        self.ox = w * 0.5 - (x0 + x1) * 0.5 * self.scale
        self.oy = h * 0.5 + (y0 + y1) * 0.5 * self.scale

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit()

    def _screen(self, lat: float, lon: float) -> QPointF:
        x, y = self._xy(lat, lon)
        return QPointF(x * self.scale + self.ox, -y * self.scale + self.oy)

    def _latlon_at(self, pos: QPointF):
        x = (pos.x() - self.ox) / self.scale
        y = -(pos.y() - self.oy) / self.scale
        return self._latlon(x, y)

    def set_view_bounds(self, bounds):
        self.view_bounds = bounds
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            lat, lon = self._latlon_at(event.position())
            self.clicked.emit(lat, lon)

    def paintEvent(self, event):
        qp = QPainter(self)
        qp.setRenderHint(QPainter.Antialiasing, True)
        qp.fillRect(self.rect(), SEA)

        # 陆地
        path = QPainterPath()
        path.setFillRule(Qt.OddEvenFill)
        for poly in self.map_data.get("land", []):
            for ring in poly:
                if len(ring) < 3:
                    continue
                path.addPolygon(QPolygonF([self._screen(p[1], p[0]) for p in ring]))
        qp.fillPath(path, LAND)
        qp.setPen(QPen(COAST, 0.6))
        qp.drawPath(path)

        # 基地
        qp.setPen(Qt.NoPen)
        qp.setBrush(QColor("#7ec8e3"))
        for b in self.bases:
            p = self._screen(float(b["lat"]), float(b["lon"]))
            qp.drawEllipse(p, 1.4, 1.4)

        # 单位（颜色按国别）
        for u in self.units:
            if u.get("standby"):
                continue
            p = self._screen(float(u["lat"]), float(u["lon"]))
            color = QColor(NATION_COLOR.get(u.get("nation", ""), "#c7d0da"))
            qp.setBrush(color)
            qp.drawEllipse(p, 1.8, 1.8)

        # 主视图范围框
        if self.view_bounds:
            west, east, south, north = self.view_bounds
            p0 = self._screen(north, west)
            p1 = self._screen(south, east)
            rect = QRectF(p0, p1).normalized()
            qp.setBrush(Qt.NoBrush)
            qp.setPen(QPen(QColor("#e8c547"), 1.4))
            qp.drawRect(rect)

        # 标题
        qp.setPen(QPen(QColor("#8b97a5"), 1))
        qp.setFont(QFont("Microsoft YaHei UI", 8))
        qp.drawText(QPointF(6, 14), "全景")
