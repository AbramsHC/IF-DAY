# -*- coding: utf-8 -*-
"""瓦片地图：卫星影像 + 分级缩放 + 本地缓存 + 低级别回退。

- Web Mercator（EPSG:3857），256px 瓦片
- 按需下载（QNetworkAccessManager），磁盘缓存到 cache/tiles/<source>/
- 高 zoom 的瓦片没加载出来时，先用祖先瓦片放大顶上（手机导航的做法）
- 离线时自动回退到 Natural Earth 海陆轮廓
- 底部叠加基地/单位符号（和原来的 MapView 一样的接口）
"""

from __future__ import annotations

import math
import sys

from PySide6.QtCore import Qt, QEvent, QPointF, QRectF, QUrl, Signal
from PySide6.QtGui import (QColor, QFont, QPainter, QPainterPath, QPen,
                           QPixmap, QPolygonF)
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PySide6.QtWidgets import QPinchGesture, QWidget

from app.map_view import (CAT_STYLE, NATION_COLOR, SEA, LAND, COAST, GRID,
                          TEXT, ACCENT, unit_shape)
from app.runtime_paths import CACHE_DIR
from app.version import VERSION
from sim import geo, infra

CACHE = CACHE_DIR / "tiles"

TILE = 256

SOURCES = {
    "esri": {
        "name": "卫星影像 (Esri)",
        "url": "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        "max_zoom": 17, "ext": ".jpg", "kind": "base",
        "attribution": "Esri / Maxar / Earthstar Geographics",
    },
    "eox": {
        "name": "Sentinel-2 cloudless (EOX)",
        "url": "https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-2020_3857/default/g/{z}/{y}/{x}.jpg",
        "max_zoom": 14, "ext": ".jpg", "kind": "base",
        "attribution": "EOX Sentinel-2 cloudless (CC BY 4.0)",
    },
    "relief": {
        "name": "地形起伏 (Esri Shaded Relief)",
        "url": "https://server.arcgisonline.com/ArcGIS/rest/services/World_Shaded_Relief/MapServer/tile/{z}/{y}/{x}",
        "max_zoom": 13, "ext": ".jpg", "kind": "overlay", "opacity": 0.55, "dim": 0.35,
        "attribution": "Esri / USGS",
    },
    "ocean": {
        "name": "水深 (Esri Ocean Base)",
        "url": "https://server.arcgisonline.com/ArcGIS/rest/services/Ocean/World_Ocean_Base/MapServer/tile/{z}/{y}/{x}",
        "max_zoom": 13, "ext": ".jpg", "kind": "overlay", "opacity": 0.55,
        "attribution": "Esri / GEBCO / NOAA",
    },
    "roads": {
        "name": "路网 (Esri Transportation)",
        "url": "https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Transportation/MapServer/tile/{z}/{y}/{x}",
        "max_zoom": 17, "ext": ".png", "kind": "overlay",
        "attribution": "Esri",
    },
    "labels": {
        "name": "地名 (Esri Boundaries & Places)",
        "url": "https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}",
        "max_zoom": 17, "ext": ".png", "kind": "overlay",
        "attribution": "Esri",
    },
}


# ---------- Web Mercator ----------
def lon_to_wx(lon: float, z: int) -> float:
    return (lon + 180.0) / 360.0 * (TILE << z)


def lat_to_wy(lat: float, z: int) -> float:
    lat = max(min(lat, 85.05112878), -85.05112878)
    s = math.sin(math.radians(lat))
    return (0.5 - math.log((1.0 + s) / (1.0 - s)) / (4.0 * math.pi)) * (TILE << z)


def wx_to_lon(x: float, z: int) -> float:
    return x / (TILE << z) * 360.0 - 180.0


def wy_to_lat(y: float, z: int) -> float:
    n = math.pi - 2.0 * math.pi * y / (TILE << z)
    return math.degrees(math.atan(math.sinh(n)))


def wrap_lon(lon: float) -> float:
    """把经度归一化到 [-180, 180)，供全球地图的环绕绘制使用。"""
    return ((float(lon) + 180.0) % 360.0) - 180.0


class TileMapView(QWidget):
    base_selected = Signal(object)
    base_activated = Signal(object)
    unit_selected = Signal(object)
    map_clicked = Signal(float, float)
    view_changed = Signal()

    MIN_Z, MAX_Z = 1, 17

    def __init__(self, map_data: dict, bases: list, units: list | None = None,
                 source: str = "esri", parent=None):
        super().__init__(parent)
        self.map_data = map_data
        self.bases = bases
        self.units = units or []
        self.missions = []
        self.op_areas = []
        self.source_key = source
        self.source = SOURCES[source]
        self.overlay_keys: set = set()
        self.layer_opacity = {"relief": 0.55, "ocean": 0.55}
        self.layer_dim = {"relief": 0.35, "ocean": 0.10}
        self.show_grid = True
        self.show_bases = True
        self.show_units = True
        self.show_radar = True

        self.center_lat = 25.0
        self.center_lon = 127.5
        self.zoom = 5
        self._user_moved = False
        self.selected = None
        self.waypoint_mode = False
        self.waypoints = []
        self.route = []
        self.route_closed = False
        self.ref_points = []
        self.projectiles = []
        self._drag_from = None
        self._drag_center = None
        self._pinch_base_zoom = None
        self._pinch_scale = 1.0
        self._pinch_active = False
        self.hover_pos = None
        self.hover_latlon = None
        self.hover_unit = None
        self.time_line = ""

        self._tiles: dict = {}          # (z, x, y) -> QPixmap
        self._pending: set = set()
        self._failed: set = set()
        self._checked_disk: set = set()
        self._nav = QNetworkAccessManager(self)

        self.setMouseTracking(True)
        self.setMinimumSize(220, 140)
        self.setFocusPolicy(Qt.StrongFocus)
        self.grabGesture(Qt.PinchGesture)

        self._fit_zoom()

    # ---------- 缩放/投影 ----------
    def _fit_zoom(self):
        b = self.map_data.get("bounds", {})
        west, east = b.get("west", 105.0), b.get("east", 150.0)
        south, north = b.get("south", 5.0), b.get("north", 45.0)
        self.center_lat = (south + north) * 0.5
        self.center_lon = (west + east) * 0.5
        w, h = max(self.width(), 1), max(self.height(), 1)
        best = self.MIN_Z
        global_scope = self.map_data.get("id") == "global"
        for z in range(self.MIN_Z, self.source["max_zoom"] + 1):
            rw = lon_to_wx(east, z) - lon_to_wx(west, z)
            rh = lat_to_wy(south, z) - lat_to_wy(north, z)
            if global_scope:
                # 全球视图宁可略微裁掉两侧 10–20° 经度，也不要把整个世界
                # 缩成半屏并让世界副本在屏幕里重复出现。
                fits = rw <= w * 1.35 and rh <= h * 1.15
            else:
                fits = rw <= w * 0.96 and rh <= h * 0.96
            if fits:
                best = z
        self.zoom = best

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not self._user_moved:
            self._fit_zoom()
            self.update()
        self.view_changed.emit()

    def _center_world(self):
        return (lon_to_wx(self.center_lon, self.zoom),
                lat_to_wy(self.center_lat, self.zoom))

    def _screen(self, lat: float, lon: float) -> QPointF:
        cx, cy = self._center_world()
        wx = lon_to_wx(lon, self.zoom)
        wy = lat_to_wy(lat, self.zoom)
        world = TILE << self.zoom
        dx = (wx - cx + world / 2.0) % world - world / 2.0
        return QPointF(dx + self.width() / 2.0, wy - cy + self.height() / 2.0)

    def _latlon_at(self, pos: QPointF):
        cx, cy = self._center_world()
        wx = pos.x() - self.width() / 2.0 + cx
        wy = pos.y() - self.height() / 2.0 + cy
        return wy_to_lat(wy, self.zoom), wrap_lon(wx_to_lon(wx, self.zoom))

    def visible_bounds(self):
        lat_top, lon_left = self._latlon_at(QPointF(0.0, 0.0))
        lat_bot, lon_right = self._latlon_at(QPointF(self.width(), self.height()))
        return (min(lon_left, lon_right), max(lon_left, lon_right),
                min(lat_top, lat_bot), max(lat_top, lat_bot))

    def set_source(self, key: str):
        if key not in SOURCES or SOURCES[key].get("kind") != "base":
            return
        self.source_key = key
        self.source = SOURCES[key]
        self.zoom = min(self.zoom, max(self.source["max_zoom"], self.MIN_Z))
        self.update()
        self.view_changed.emit()

    def set_overlays(self, keys):
        self.overlay_keys = {k for k in keys
                             if k in SOURCES and SOURCES[k].get("kind") == "overlay"}
        self.update()

    def set_opacity(self, key: str, value: float):
        self.layer_opacity[key] = max(0.0, min(1.0, float(value)))
        self.update()

    def set_dim(self, key: str, value: float):
        self.layer_dim[key] = max(0.0, min(1.0, float(value)))
        self.update()

    # ---------- 瓦片 ----------
    def _tile_url(self, src_key, z, x, y):
        return SOURCES[src_key]["url"].format(z=z, x=x, y=y)

    def _tile_path(self, src_key, z, x, y):
        return CACHE / src_key / str(z) / str(x) / f"{y}{SOURCES[src_key]['ext']}"

    def _ensure_tile(self, src_key, z, x, y):
        key = (src_key, z, x, y)
        if key in self._tiles or key in self._pending or key in self._failed:
            return
        if key not in self._checked_disk:
            self._checked_disk.add(key)
            p = self._tile_path(src_key, z, x, y)
            if p.exists():
                pm = QPixmap(str(p))
                if not pm.isNull():
                    self._tiles[key] = pm
                    return
        self._pending.add(key)
        req = QNetworkRequest(QUrl(self._tile_url(src_key, z, x, y)))
        ua = getattr(QNetworkRequest, "UserAgentHeader", None)
        if ua is None:
            ua = QNetworkRequest.KnownHeaders.UserAgentHeader
        req.setHeader(ua, f"IFDAY/{VERSION}")
        reply = self._nav.get(req)
        reply.finished.connect(lambda r=reply, k=key: self._on_tile(r, k))

    def _on_tile(self, reply, key):
        self._pending.discard(key)
        src_key, z, x, y = key
        if reply.error() == QNetworkReply.NetworkError.NoError:
            data = bytes(reply.readAll())
            pm = QPixmap()
            if pm.loadFromData(data) and not pm.isNull():
                self._tiles[key] = pm
                try:
                    p = self._tile_path(src_key, z, x, y)
                    p.parent.mkdir(parents=True, exist_ok=True)
                    p.write_bytes(data)
                except Exception:
                    pass
            else:
                self._failed.add(key)
        else:
            self._failed.add(key)
        reply.deleteLater()
        self.update()

    def _fallback_pixmap(self, src_key, z, x, y):
        """找同一图层的祖先瓦片，返回 (pixmap, 在祖先里的子区域)。"""
        for dz in range(1, 6):
            pz = z - dz
            if pz < self.MIN_Z:
                break
            px, py = x >> dz, y >> dz
            pm = self._tiles.get((src_key, pz, px, py))
            if pm is not None:
                sub = TILE >> dz
                sx = (x - (px << dz)) * sub
                sy = (y - (py << dz)) * sub
                return pm, QRectF(sx, sy, sub, sub)
        return None, None

    # ---------- 交互 ----------
    def _zoom_at(self, nz, anchor):
        """缩放到 nz，并让 anchor（控件坐标）下的地理位置尽量保持不动。"""
        nz = max(self.MIN_Z, min(self.source["max_zoom"], nz))
        if nz == self.zoom:
            return
        lat0, lon0 = self._latlon_at(anchor)
        self.zoom = nz
        wx = lon_to_wx(lon0, nz)
        wy = lat_to_wy(lat0, nz)
        cx = wx - (anchor.x() - self.width() / 2.0)
        cy = wy - (anchor.y() - self.height() / 2.0)
        self.center_lat = wy_to_lat(cy, nz)
        self.center_lon = wrap_lon(wx_to_lon(cx, nz))
        self._user_moved = True
        self.update()
        self.view_changed.emit()

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        if delta == 0:
            return
        step = 1 if delta > 0 else -1
        nz = max(self.MIN_Z, min(self.source["max_zoom"], self.zoom + step))
        self._zoom_at(nz, event.position())

    def event(self, event):
        if event.type() == QEvent.Type.Gesture:
            if self._handle_gesture(event):
                return True
        return super().event(event)

    def _handle_gesture(self, event) -> bool:
        for gesture in event.gestures():
            if not isinstance(gesture, QPinchGesture):
                continue
            state = gesture.state()
            if state == Qt.GestureState.GestureStarted:
                # 双指按下前，Qt 可能已把第一根手指的移动合成为鼠标拖拽；
                # 恢复按下第一指时的视图，避免缩放时地图被带着平移。
                if self._drag_center is not None:
                    self.center_lat, self.center_lon = self._drag_center
                    self.update()
                self._drag_center = None
                self._drag_from = None
                self._pinch_base_zoom = self.zoom
                self._pinch_scale = 1.0
                self._pinch_active = True
            elif state == Qt.GestureState.GestureUpdated:
                scale = float(gesture.scaleFactor())
                if scale > 0.0:
                    self._pinch_scale *= scale
                base = self._pinch_base_zoom
                if base is not None:
                    nz = base + int(round(math.log2(max(0.01, self._pinch_scale))))
                    nz = max(self.MIN_Z, min(self.source["max_zoom"], nz))
                    if nz != self.zoom:
                        # Qt 6 在 Windows/Android 上给出的是屏幕坐标，
                        # 需要转换到地图控件坐标；macOS 本身是控件坐标。
                        anchor = gesture.centerPoint()
                        if sys.platform != "darwin":
                            anchor = self.mapFromGlobal(anchor)
                        anchor.setX(max(0.0, min(self.width() - 1.0, anchor.x())))
                        anchor.setY(max(0.0, min(self.height() - 1.0, anchor.y())))
                        self._zoom_at(nz, anchor)
            if state in (Qt.GestureState.GestureFinished,
                         Qt.GestureState.GestureCanceled):
                self._pinch_base_zoom = None
                self._pinch_scale = 1.0
                self._pinch_active = False
            event.accept(gesture)
            return True
        return False

    def mousePressEvent(self, event):
        if self._pinch_active:
            return
        if event.button() == Qt.LeftButton:
            self._drag_from = event.position()
            self._drag_center = (self.center_lat, self.center_lon)
        elif event.button() == Qt.RightButton:
            self._pick(event.position())

    def mouseMoveEvent(self, event):
        if self._pinch_active:
            return
        if self._drag_from is not None:
            d = event.position() - self._drag_from
            lat0, lon0 = self._drag_center
            cx = lon_to_wx(lon0, self.zoom)
            cy = lat_to_wy(lat0, self.zoom)
            self.center_lon = wrap_lon(wx_to_lon(cx - d.x(), self.zoom))
            self.center_lat = wy_to_lat(cy - d.y(), self.zoom)
            self._user_moved = True
            self.update()
            self.view_changed.emit()
        else:
            self.hover_pos = event.position()
            self.hover_latlon = self._latlon_at(event.position())
            self.hover_unit = self._unit_at(event.position())
            self.update()

    def _unit_at(self, pos: QPointF):
        best, best_d = None, 20.0
        for u in self.units:
            if u.get("state") == "dead" or u.get("standby"):
                continue
            p = self._screen(float(u["lat"]), float(u["lon"]))
            d = math.hypot(p.x() - pos.x(), p.y() - pos.y())
            if d < best_d:
                best, best_d = u, d
        return best

    def leaveEvent(self, event):
        self.hover_pos = None
        self.hover_latlon = None
        self.hover_unit = None
        self.update()

    def _base_at(self, pos: QPointF):
        best, best_d = None, 1e9
        for b in self.bases:
            p = self._screen(float(b["lat"]), float(b["lon"]))
            d = math.hypot(p.x() - pos.x(), p.y() - pos.y()) - 2.0
            if d < best_d:
                best, best_d = b, d
        return best if best is not None and best_d <= 22.0 else None

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            b = self._base_at(event.position())
            if b is not None:
                self.selected = b
                self.base_activated.emit(b)
                self.update()
                return
        super().mouseDoubleClickEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self._drag_from is not None:
            d = event.position() - self._drag_from
            if abs(d.x()) + abs(d.y()) <= 3:
                lat, lon = self._latlon_at(event.position())
                self.map_clicked.emit(lat, lon)
                if not self.waypoint_mode:
                    self._pick(event.position())
        self._drag_from = None

    def _pick(self, pos: QPointF):
        best, best_d, kind = None, 1e9, None
        for u in self.units:
            if u.get("standby") or u.get("state") == "dead":
                continue
            p = self._screen(float(u["lat"]), float(u["lon"]))
            d = math.hypot(p.x() - pos.x(), p.y() - pos.y())
            if d < best_d:
                best, best_d, kind = u, d, "unit"
        parent_base = None
        for b in self.bases:
            p = self._screen(float(b["lat"]), float(b["lon"]))
            d = math.hypot(p.x() - pos.x(), p.y() - pos.y()) - 2.0
            if d < best_d:
                best, best_d, kind = b, d, "base"
            if not (self.zoom >= 7 or self.selected is b):
                continue
            for st in b.get("subtargets") or []:
                sp = self._screen(float(st.get("lat", b.get("lat", 0.0))),
                                  float(st.get("lon", b.get("lon", 0.0))))
                sd = math.hypot(sp.x() - pos.x(), sp.y() - pos.y()) - 1.0
                if sd < best_d:
                    best, best_d, kind, parent_base = st, sd, "subtarget", b
        if best is not None and best_d <= 22.0:
            self.selected = best
            if kind == "unit":
                self.unit_selected.emit(best)
            elif kind == "subtarget" and parent_base is not None:
                self.base_activated.emit(parent_base)
            else:
                self.base_selected.emit(best)
            self.update()

    def select_base(self, base: dict):
        self.selected = base
        self.update()

    def select_unit(self, unit: dict):
        self.selected = unit
        self.update()

    def center_on(self, obj: dict):
        self.center_lat = float(obj["lat"])
        self.center_lon = wrap_lon(float(obj["lon"]))
        self._user_moved = True
        self.update()
        self.view_changed.emit()

    def set_route(self, points, closed: bool = False):
        """显示当前选中单位的航线（经纬度点列）。"""
        self.route = list(points or [])
        self.route_closed = bool(closed)
        self.update()

    # ---------- 绘制 ----------
    def paintEvent(self, event):
        qp = QPainter(self)
        qp.setRenderHint(QPainter.SmoothPixmapTransform, True)
        qp.fillRect(self.rect(), SEA)

        self._draw_land(qp)
        self._draw_tiles(qp)
        if self.show_grid:
            self._draw_grid(qp)
        if self.show_radar:
            self._draw_radar_overlay(qp)
        self._draw_op_areas(qp)
        if self.show_bases:
            self._draw_bases(qp)
        self._draw_missions(qp)
        self._draw_attack_lines(qp)
        if self.show_units:
            self._draw_units(qp)
        self._draw_waypoints(qp)
        self._draw_projectiles(qp)
        self._draw_ref_points(qp)
        self._draw_scale(qp)
        self._draw_title(qp)
        self._draw_selected(qp)
        self._draw_base_infra_legend(qp)
        self._draw_attribution(qp)
        self._draw_hover(qp)
        self._draw_hover_unit(qp)

    def _draw_land(self, qp: QPainter):
        """离线的海陆轮廓：在瓦片加载出来之前顶上。"""
        if not self.map_data.get("land"):
            return
        path = QPainterPath()
        path.setFillRule(Qt.OddEvenFill)
        for poly in self.map_data["land"]:
            for ring in poly:
                if len(ring) < 3:
                    continue
                path.addPolygon(QPolygonF([self._screen(p[1], p[0]) for p in ring]))
        qp.fillPath(path, LAND)
        qp.setPen(QPen(COAST, 1))
        qp.drawPath(path)

    def _draw_tiles(self, qp: QPainter):
        self._draw_source(qp, self.source_key)
        for key in sorted(self.overlay_keys):
            self._draw_source(qp, key)

    def _draw_source(self, qp: QPainter, src_key: str):
        src = SOURCES.get(src_key)
        if src is None:
            return
        is_overlay = (src_key != self.source_key)
        if is_overlay:
            op = float(self.layer_opacity.get(src_key, src.get("opacity", 0.6)))
            qp.save()
            qp.setOpacity(op)
        dim = float(self.layer_dim.get(src_key, src.get("dim", 0.0))) if is_overlay else 0.0
        z = min(self.zoom, int(src["max_zoom"]))
        scale = 2.0 ** (self.zoom - z)
        tile_px = TILE * scale

        cx = lon_to_wx(self.center_lon, z)
        cy = lat_to_wy(self.center_lat, z)
        left = cx - (self.width() / 2.0) / scale
        top = cy - (self.height() / 2.0) / scale
        right = left + self.width() / scale
        bottom = top + self.height() / scale

        n = 1 << z
        tx0 = int(math.floor(left / TILE))
        ty0 = int(math.floor(top / TILE))
        tx1 = int(math.floor(right / TILE))
        ty1 = int(math.floor(bottom / TILE))

        for ty in range(ty0, ty1 + 1):
            for tx in range(tx0, tx1 + 1):
                if ty < 0 or ty >= n:
                    continue
                # 东西方向按世界副本循环，宽屏/手机短屏时不会出现 180° 以外的黑边。
                wtx = tx % n
                sx = (tx * TILE - left) * scale
                sy = (ty * TILE - top) * scale
                target = QRectF(sx, sy, tile_px, tile_px)
                pm = self._tiles.get((src_key, z, wtx, ty))
                drawn = False
                if pm is not None:
                    qp.drawPixmap(target, pm, QRectF(0, 0, TILE, TILE))
                    drawn = True
                else:
                    fpm, src_rect = self._fallback_pixmap(src_key, z, wtx, ty)
                    if fpm is not None:
                        qp.drawPixmap(target, fpm, src_rect)
                        drawn = True
                    elif src_key == self.source_key:
                        qp.fillRect(target, QColor("#0b1219"))
                        drawn = True
                    self._ensure_tile(src_key, z, wtx, ty)
                if drawn and dim > 0.0:
                    qp.fillRect(target, QColor(0, 0, 0, int(255 * dim)))

        if is_overlay:
            qp.restore()

    @staticmethod
    def _lon_label(lon: float) -> str:
        lon = wrap_lon(lon)
        if abs(lon) < 0.01:
            return "0°"
        return f"{abs(lon):g}°{'E' if lon > 0 else 'W'}"

    @staticmethod
    def _lat_label(lat: float) -> str:
        if abs(lat) < 0.01:
            return "0°"
        return f"{abs(lat):g}°{'N' if lat > 0 else 'S'}"

    def _draw_grid(self, qp: QPainter):
        qp.setPen(QPen(GRID, 1))
        qp.setFont(QFont("Consolas", 8))
        b = self.map_data.get("bounds", {})
        west = float(b.get("west", -180.0))
        east = float(b.get("east", 180.0))
        south = float(b.get("south", -60.0))
        north = float(b.get("north", 80.0))
        step = 30 if self.zoom <= 2 else 15 if self.zoom <= 4 else 5
        lon0 = int(math.ceil(west / step) * step)
        lon1 = int(math.floor(east / step) * step)
        world = TILE << self.zoom
        for lon in range(lon0, lon1 + 1, step):
            x0 = self._screen(0.0, lon).x()
            for shift in (-world, 0.0, world):
                x = x0 + shift
                if not (-1.0 <= x <= self.width() + 1.0):
                    continue
                qp.drawLine(QPointF(x, 0.0), QPointF(x, self.height()))
                if self.zoom <= 4 or lon % 20 == 0:
                    qp.setPen(QPen(TEXT, 1))
                    qp.drawText(QPointF(x + 2, 14), self._lon_label(lon))
                    qp.setPen(QPen(GRID, 1))
        lat0 = int(math.ceil(south / step) * step)
        lat1 = int(math.floor(north / step) * step)
        for lat in range(lat0, lat1 + 1, step):
            y = self._screen(lat, self.center_lon).y()
            if not (-1.0 <= y <= self.height() + 1.0):
                continue
            qp.drawLine(QPointF(0.0, y), QPointF(self.width(), y))
            if self.zoom <= 4 or lat % 20 == 0:
                qp.setPen(QPen(TEXT, 1))
                qp.drawText(QPointF(4, y - 4), self._lat_label(lat))
                qp.setPen(QPen(GRID, 1))

    def _draw_bases(self, qp: QPainter):
        show_labels = self.zoom >= 7
        for b in self.bases:
            p = self._screen(float(b["lat"]), float(b["lon"]))
            if not (-20 < p.x() < self.width() + 20 and -20 < p.y() < self.height() + 20):
                continue
            cat = b.get("category", "depot")
            color, shape = CAT_STYLE.get(cat, ("#9aa7b4", "depot"))
            self._draw_symbol(qp, p, shape, QColor(color))
            ncolor = QColor(NATION_COLOR.get(b.get("nation", ""), "#c7d0da"))
            ncolor.setAlpha(210)
            qp.setPen(QPen(ncolor, 0.9))
            qp.setBrush(Qt.NoBrush)
            qp.drawEllipse(p, 6.5, 6.5)
            if self.selected is b:
                qp.setPen(QPen(ACCENT, 1))
                qp.setBrush(Qt.NoBrush)
                qp.drawEllipse(p, 9, 9)
            if self.zoom >= 7 or self.selected is b:
                self._draw_base_infra(qp, b, p)
            if show_labels or self.selected is b:
                qp.setPen(QPen(QColor("#e8eef5"), 1))
                qp.setFont(QFont("Microsoft YaHei UI", 8))
                qp.drawText(p + QPointF(8, -6), b.get("name", ""))

    def _draw_base_infra(self, qp: QPainter, b: dict, p: QPointF):
        targets = b.get("subtargets") or []
        if not targets:
            return
        selected_base = self.selected is b
        selected_target = self.selected
        if (isinstance(selected_target, dict)
                and selected_target.get("base_id") == b.get("id")):
            selected_base = True
        nation = NATION_COLOR.get(b.get("nation", ""), "#c7d0da")
        halo = QColor(8, 12, 18, 220)
        for t in targets:
            tp = self._screen(float(t.get("lat", b.get("lat", 0.0))),
                              float(t.get("lon", b.get("lon", 0.0))))
            if not (-30 < tp.x() < self.width() + 30
                    and -30 < tp.y() < self.height() + 30):
                continue
            dead = t.get("state") in ("dead", "disabled")
            dmg = max(0.0, min(1.0, float(t.get("damage", 0.0) or 0.0)))
            if dead:
                color = QColor("#7c8794")
            elif dmg > 0.0:
                color = QColor("#ffac42")
            else:
                color = QColor(nation)
            if not dead:
                color = color.lighter(150)
            color.setAlpha(245)
            kind = t.get("kind", "facility")
            data = [{"heading_deg": float(t.get("heading_deg", 0.0) or 0.0)}]
            self._draw_infra_icon(qp, tp, kind, data, halo, color)
            if t is self.selected:
                qp.setPen(QPen(ACCENT, 1.2))
                qp.setBrush(Qt.NoBrush)
                qp.drawEllipse(tp, 8.0, 8.0)
            if dead:
                qp.setPen(QPen(QColor("#ff6b6b"), 1.6))
                qp.drawLine(QPointF(tp.x() - 5, tp.y() - 5),
                            QPointF(tp.x() + 5, tp.y() + 5))
                qp.drawLine(QPointF(tp.x() - 5, tp.y() + 5),
                            QPointF(tp.x() + 5, tp.y() - 5))
            elif dmg > 0.0:
                bw = 14.0
                bx = tp.x() - bw / 2.0
                by = tp.y() - 9.0
                qp.fillRect(QRectF(bx, by, bw, 2.5), QColor(20, 26, 32, 220))
                qp.fillRect(QRectF(bx, by, bw * (1.0 - dmg), 2.5),
                            QColor("#ff6b6b"))
            if dead:
                label = f"{t.get('short_name', '')} 已毁"
            elif dmg > 0.0:
                label = f"{t.get('short_name', '')} {dmg * 100:.0f}%"
            else:
                label = t.get("short_name", "")
            if dead or dmg > 0.0 or selected_base:
                qp.setFont(QFont("Microsoft YaHei UI", 7))
                qp.setPen(QColor("#e8eef5") if not dead else QColor("#ff9a9a"))
                qp.drawText(tp + QPointF(7.0, -5.0), label)
        # 保留基地中心位置参数，便于后续选中/高亮扩展。

    def _draw_base_infra_legend(self, qp: QPainter):
        if not (self.show_bases and (self.zoom >= 7 or self.selected is not None)):
            return
        w, h = 118.0, 140.0
        x, y = self.width() - w - 12.0, 12.0
        qp.fillRect(QRectF(x, y, w, h), QColor(8, 12, 16, 180))
        qp.setPen(QPen(QColor("#2a313b"), 1))
        qp.drawRect(QRectF(x, y, w, h))
        qp.setFont(QFont("Microsoft YaHei UI", 8))
        qp.setPen(QPen(QColor("#dbe4ee"), 1))
        qp.drawText(QPointF(x + 10, y + 16), "基地设施")
        color = QColor("#c7d0da")
        halo = QColor(8, 12, 18, 220)
        rows = (
            ("runway", "跑道", [{"heading_deg": 0}]),
            ("port", "港口", [{}]),
            ("facility", "配套设施", [{}]),
            ("radar", "雷达", [{}]),
        )
        for i, (kind, label, data) in enumerate(rows):
            cy = y + 31.0 + i * 17.0
            self._draw_infra_icon(qp, QPointF(x + 17.0, cy),
                                  kind, data, halo, color)
            qp.setFont(QFont("Microsoft YaHei UI", 8))
            qp.setPen(QPen(QColor("#dbe4ee"), 1))
            qp.drawText(QPointF(x + 30.0, cy + 3.0), label)
        qp.setFont(QFont("Microsoft YaHei UI", 7))
        qp.setPen(QPen(QColor("#8b97a5"), 1))
        qp.drawText(QPointF(x + 10.0, y + 100.0), "图标色=阵营")
        qp.drawText(QPointF(x + 10.0, y + 114.0), "橙=受损 · 灰X=已毁")
        qp.drawText(QPointF(x + 10.0, y + 128.0), "绿=拦截弹")

    @staticmethod
    def _draw_infra_icon(qp: QPainter, c: QPointF, kind: str, data,
                         halo: QColor, color: QColor):
        for pen_color, width in ((halo, 2.7), (color, 1.2)):
            qp.setPen(QPen(pen_color, width))
            qp.setBrush(Qt.NoBrush)
            if kind == "runway":
                for r in data[:2]:
                    ang = math.radians(float(r.get("heading_deg", 0) or 0))
                    dx, dy = math.sin(ang) * 4.0, -math.cos(ang) * 4.0
                    qp.drawLine(QPointF(c.x() - dx, c.y() - dy),
                                QPointF(c.x() + dx, c.y() + dy))
            elif kind == "port":
                qp.drawEllipse(QPointF(c.x(), c.y() - 3.4), 1.2, 1.2)
                qp.drawLine(QPointF(c.x(), c.y() - 2.2),
                            QPointF(c.x(), c.y() + 3.4))
                qp.drawLine(QPointF(c.x() - 2.4, c.y() - 0.6),
                            QPointF(c.x() + 2.4, c.y() - 0.6))
                path = QPainterPath()
                path.moveTo(c.x() - 3.6, c.y() + 1.0)
                path.quadTo(c.x() - 3.6, c.y() + 4.0, c.x(), c.y() + 4.0)
                path.quadTo(c.x() + 3.6, c.y() + 4.0, c.x() + 3.6, c.y() + 1.0)
                qp.drawPath(path)
            elif kind == "radar":
                qp.drawEllipse(QPointF(c.x(), c.y() - 2.2), 2.6, 2.6)
                qp.drawLine(QPointF(c.x(), c.y() + 0.4),
                            QPointF(c.x(), c.y() + 4.2))
                qp.drawLine(QPointF(c.x() - 2.8, c.y() + 4.2),
                            QPointF(c.x() + 2.8, c.y() + 4.2))
                qp.drawArc(QRectF(c.x() - 5.2, c.y() - 6.2, 10.4, 8.8),
                           25 * 16, 130 * 16)
            else:
                qp.drawLine(QPointF(c.x() - 3.4, c.y() - 1.0),
                            QPointF(c.x(), c.y() - 4.0))
                qp.drawLine(QPointF(c.x(), c.y() - 4.0),
                            QPointF(c.x() + 3.4, c.y() - 1.0))
                qp.drawRect(QRectF(c.x() - 2.8, c.y() - 1.0, 5.6, 5.2))

    @staticmethod
    def _draw_symbol(qp: QPainter, p: QPointF, shape: str, color: QColor):
        qp.setPen(QPen(color, 0.9))
        qp.setBrush(Qt.NoBrush)
        if shape == "air":
            qp.drawPolygon(QPolygonF([p + QPointF(0, -5), p + QPointF(-5, 4), p + QPointF(5, 4)]))
        elif shape == "naval":
            qp.drawRect(p.x() - 4, p.y() - 4, 8, 8)
        elif shape == "radar":
            qp.drawEllipse(p, 4, 4)
            qp.drawLine(p + QPointF(-6, 0), p + QPointF(6, 0))
        elif shape == "sam":
            qp.drawPolygon(QPolygonF([p + QPointF(0, -5), p + QPointF(5, 0),
                                      p + QPointF(0, 5), p + QPointF(-5, 0)]))
        elif shape == "cmd":
            qp.drawRect(p.x() - 4, p.y() - 4, 8, 8)
            qp.drawLine(p + QPointF(-4, -4), p + QPointF(4, 4))
        else:
            qp.drawEllipse(p, 3, 3)

    def _draw_units(self, qp: QPainter):
        show_labels = self.zoom >= 8
        for u in self.units:
            if u.get("state") == "dead" or u.get("standby"):
                continue
            p = self._screen(float(u["lat"]), float(u["lon"]))
            if not (-30 < p.x() < self.width() + 30 and -30 < p.y() < self.height() + 30):
                continue
            color = QColor(NATION_COLOR.get(u.get("nation", ""), "#c7d0da"))
            if self.selected is u:
                self._draw_weapon_ring(qp, u, p)
                self._draw_sensor_rings(qp, u, p)
            shape = unit_shape(u.get("category", ""))
            self._draw_unit_symbol(qp, p, shape, color)
            self._draw_heading_line(qp, u, p, color)
            if show_labels and self.selected is not u:
                qp.setPen(QPen(QColor("#e8eef5"), 1))
                qp.setFont(QFont("Microsoft YaHei UI", 8))
                qp.drawText(p + QPointF(7, -5), u.get("name", ""))

        # 选中单位最后画，保证白边不被别的单位盖住
        for u in self.units:
            if self.selected is not u:
                continue
            if u.get("state") == "dead" or u.get("standby"):
                break
            p = self._screen(float(u["lat"]), float(u["lon"]))
            color = QColor(NATION_COLOR.get(u.get("nation", ""), "#c7d0da"))
            shape = unit_shape(u.get("category", ""))
            self._draw_unit_symbol(qp, p, shape, QColor("#ffffff"),
                                   fill=False, pen_width=2.2, scale=1.6)
            self._draw_unit_symbol(qp, p, shape, color)
            self._draw_heading_line(qp, u, p, color)
            qp.setPen(QPen(QColor("#e8eef5"), 1))
            qp.setFont(QFont("Microsoft YaHei UI", 8))
            qp.drawText(p + QPointF(7, -5), u.get("name", ""))
            break

    def _draw_weapon_ring(self, qp: QPainter, u: dict, p: QPointF):
        """选中单位的武器射程圈（红圈）。"""
        rng = float(u.get("_weapon_range_m", 0.0))
        if rng <= 0.0:
            return
        m_per_px = 40075016.686 * math.cos(math.radians(self.center_lat)) / (TILE << self.zoom)
        r_px = rng / m_per_px
        if r_px < 4.0:
            return
        qp.setPen(QPen(QColor(255, 90, 90, 170), 1.0, Qt.DashLine))
        qp.setBrush(Qt.NoBrush)
        qp.drawEllipse(p, r_px, r_px)
        qp.setPen(QPen(QColor("#ff9a9a"), 1))
        qp.setFont(QFont("Consolas", 8))
        qp.drawText(p + QPointF(r_px * 0.72, -r_px * 0.72), f"{rng / 1000.0:.0f} km")

    @staticmethod
    def _draw_heading_line(qp: QPainter, u: dict, p: QPointF, color: QColor):
        """方向线：从图标指向航向（0°=北，顺时针）。"""
        hdg = math.radians(float(u.get("heading_deg", 0.0)))
        dx, dy = math.sin(hdg), -math.cos(hdg)
        qp.setPen(QPen(QColor(color.red(), color.green(), color.blue(), 230), 1.0))
        qp.drawLine(p, p + QPointF(dx * 12.0, dy * 12.0))

    def _draw_op_areas(self, qp: QPainter):
        areas = getattr(self, "op_areas", None)
        if not areas:
            return
        qp.setFont(QFont("Microsoft YaHei UI", 8))
        for area in areas:
            pts = [self._screen(float(p[0]), float(p[1]))
                   for p in area.get("points") or []]
            if len(pts) < 3:
                continue
            qp.setPen(QPen(QColor(0x7d, 0xd3, 0xa7, 210), 1.4, Qt.DashLine))
            qp.setBrush(QColor(0x7d, 0xd3, 0xa7, 32))
            qp.drawPolygon(QPolygonF(pts))
            cx = sum(p.x() for p in pts) / len(pts)
            cy = sum(p.y() for p in pts) / len(pts)
            qp.setPen(QColor("#a7e7c2"))
            qp.drawText(QPointF(cx + 6.0, cy - 6.0),
                        f"作战区域：{area.get('name', '')}")
            qp.setBrush(Qt.NoBrush)
        qp.setPen(QPen(QColor(0x7d, 0xd3, 0xa7, 210), 1.4, Qt.DashLine))
        qp.setBrush(Qt.NoBrush)

    def _draw_missions(self, qp: QPainter):
        missions = getattr(self, "missions", None)
        if not missions:
            return
        m_per_px = (40075016.686 * math.cos(math.radians(self.center_lat))
                    / (TILE << self.zoom))
        colors = {"patrol": (0x59, 0xc2, 0xe8), "recon": (0x8f, 0xc7, 0x6b),
                  "strike": (0xd1, 0x7e, 0x7e), "sead": (0xd1, 0x7e, 0x7e),
                  "escort": (0xd1, 0xa3, 0x4f), "asw": (0x6b, 0xc7, 0xb0),
                  "transport": (0x9a, 0xb4, 0xd1)}
        names = {"patrol": "巡逻", "recon": "侦察", "strike": "打击",
                 "sead": "压制防空", "escort": "护航", "asw": "反潜",
                 "transport": "运输"}
        qp.setFont(QFont("Microsoft YaHei UI", 8))
        units_by_uid = {u.get("uid"): u for u in (self.units or [])}
        for b in (self.bases or []):
            units_by_uid[b.get("id")] = b
        for m in missions:
            kind = m.get("type")
            rgb = colors.get(kind, (160, 170, 180))
            label = f"任务：{m.get('name', '')}（{names.get(kind, kind)}）"
            area = m.get("area")
            if area:
                pts = [self._screen(float(p[0]), float(p[1])) for p in area]
                if len(pts) >= 2:
                    qp.setPen(QPen(QColor(rgb[0], rgb[1], rgb[2], 160), 1.0,
                                   Qt.DashLine))
                    qp.setBrush(Qt.NoBrush)
                    qp.drawPolygon(QPolygonF(pts))
                    cx = sum(p.x() for p in pts) / len(pts)
                    cy = sum(p.y() for p in pts) / len(pts)
                    qp.setPen(QPen(QColor(rgb[0], rgb[1], rgb[2]), 1))
                    qp.drawText(QPointF(cx + 6, cy - 6), label)
                continue
            center = m.get("center")
            if center:
                p = self._screen(float(center[0]), float(center[1]))
                r_px = float(m.get("radius_m", 0.0)) / m_per_px
                if r_px >= 3.0:
                    qp.setPen(QPen(QColor(rgb[0], rgb[1], rgb[2], 150), 1.0,
                                   Qt.DashLine))
                    qp.setBrush(Qt.NoBrush)
                    qp.drawEllipse(p, r_px, r_px)
                qp.setPen(QPen(QColor(rgb[0], rgb[1], rgb[2]), 1))
                qp.drawText(QPointF(p.x() + 6, p.y() - 6), label)
                continue
            if kind in ("strike", "sead"):
                tgt = units_by_uid.get(m.get("target"))
                if tgt is not None:
                    p = self._screen(float(tgt["lat"]), float(tgt["lon"]))
                    qp.setPen(QPen(QColor(rgb[0], rgb[1], rgb[2], 180), 1.0,
                                   Qt.DashLine))
                    qp.setBrush(Qt.NoBrush)
                    qp.drawEllipse(p, 8, 8)
                    qp.setPen(QPen(QColor(rgb[0], rgb[1], rgb[2]), 1))
                    qp.drawText(QPointF(p.x() + 10, p.y() - 8), label)
            elif kind == "escort":
                lead = units_by_uid.get(m.get("leader"))
                if lead is not None:
                    p = self._screen(float(lead["lat"]), float(lead["lon"]))
                    qp.setPen(QPen(QColor(rgb[0], rgb[1], rgb[2]), 1))
                    qp.drawText(QPointF(p.x() + 8, p.y() - 6), label)

    def _draw_radar_overlay(self, qp: QPainter):
        """叠加所有已启用雷达的范围圈（跳过未起飞/待命、被动 EMCON 与选中单位）。"""
        items = []
        if self.show_units:
            for u in self.units:
                if u is self.selected:
                    continue
                if u.get("standby") or u.get("state") in ("dead", "disabled"):
                    continue
                em = u.get("emcon") or {}
                if em.get("radar", "active") != "active":
                    continue
                for ring in u.get("_sensor_rings") or []:
                    if ring.get("kind") != "radar":
                        continue
                    rng = float(ring.get("range_m", 0.0) or 0.0)
                    if rng > 0.0:
                        items.append((u, rng))
        if self.show_bases:
            by_id = getattr(self, "sensors_by_id", {}) or {}
            for b in self.bases:
                if b.get("silent") or b.get("state") in ("dead", "disabled"):
                    continue
                for idx, s in enumerate(b.get("sensors") or []):
                    sd = by_id.get(s.get("sensor"))
                    if not sd or sd.get("kind") != "radar":
                        continue
                    dead = False
                    for t in b.get("subtargets") or []:
                        if (t.get("kind") == "radar"
                                and t.get("sensor_id") == s.get("sensor")
                                and int(t.get("sensor_index", 0) or 0) == idx
                                and t.get("state") in ("dead", "disabled")):
                            dead = True
                            break
                    if dead:
                        continue
                    rng = float(sd.get("reference_range_m", 0.0) or 0.0)
                    if rng > 0.0:
                        items.append((b, rng))
        if not items:
            return
        m_per_px = (40075016.686 * math.cos(math.radians(self.center_lat))
                    / (TILE << self.zoom))
        qp.save()
        for obj, rng in items:
            p = self._screen(float(obj["lat"]), float(obj["lon"]))
            r_px = rng / m_per_px
            if r_px < 3.0:
                continue
            if (p.x() + r_px < 0 or p.x() - r_px > self.width()
                    or p.y() + r_px < 0 or p.y() - r_px > self.height()):
                continue
            color = QColor(0x59, 0xc2, 0xe8)
            color.setAlpha(85)
            fill = QColor(color)
            fill.setAlpha(6)
            qp.setPen(QPen(color, 0.8, Qt.DotLine))
            qp.setBrush(fill)
            qp.drawEllipse(p, r_px, r_px)
        qp.restore()

    def _draw_sensor_rings(self, qp: QPainter, u: dict, p: QPointF):
        """选中单位的各传感器范围圈（虚线圆 + 名称）。"""
        rings = u.get("_sensor_rings") or []
        if not rings:
            return
        m_per_px = 40075016.686 * math.cos(math.radians(self.center_lat)) / (TILE << self.zoom)
        colors = {
            "radar": (0x59, 0xc2, 0xe8),
            "sonar": (0x8f, 0xc7, 0x6b),
            "esm": (0xd1, 0xa3, 0x4f),
            "ecm": (0xd1, 0x7e, 0x7e),
            "ir": (0xff, 0xa8, 0x5a),
        }
        kind_cn = {"radar": "雷达", "sonar": "声呐", "esm": "ESM", "ecm": "ECM",
                   "ir": "红外"}
        qp.setFont(QFont("Microsoft YaHei UI", 7))
        used = 0
        em = u.get("emcon") or {}
        for ring in rings:
            kind = ring.get("kind")
            if kind == "radar" and em.get("radar", "active") != "active":
                continue
            if not getattr(self, "show_radar", True) and kind == "radar":
                continue
            if kind == "sonar" and em.get("sonar", "active") != "active":
                continue
            if kind == "ecm" and em.get("oecm", "active") != "active":
                continue
            rng = float(ring.get("range_m", 0.0))
            if rng <= 0.0:
                continue
            r_px = rng / m_per_px
            if r_px < 3.0:
                continue
            rgb = colors.get(ring.get("kind"), (160, 170, 180))
            qp.setPen(QPen(QColor(rgb[0], rgb[1], rgb[2], 170), 0.9, Qt.DashLine))
            qp.setBrush(Qt.NoBrush)
            qp.drawEllipse(p, r_px, r_px)
            ang = math.radians(35.0)
            lx = p.x() + r_px * math.cos(ang)
            ly = p.y() - r_px * math.sin(ang)
            text = (f"{ring.get('name', '')}  "
                    f"({kind_cn.get(ring.get('kind'), ring.get('kind'))}, "
                    f"{rng / 1000:.0f} km)")
            qp.setPen(QPen(QColor(rgb[0], rgb[1], rgb[2]), 1))
            qp.drawText(QPointF(lx + 4, ly - 4), text)
            horizon = ring.get("horizon_m")
            if horizon is not None and float(horizon) < rng * 0.999:
                h_px = float(horizon) / m_per_px
                if h_px >= 3.0:
                    qp.setPen(QPen(QColor(rgb[0], rgb[1], rgb[2], 140),
                                   0.8, Qt.DotLine))
                    qp.setBrush(Qt.NoBrush)
                    qp.drawEllipse(p, h_px, h_px)
                    hx = p.x() + h_px * math.cos(math.radians(145.0))
                    hy = p.y() - h_px * math.sin(math.radians(145.0))
                    qp.setPen(QPen(QColor(rgb[0], rgb[1], rgb[2]), 1))
                    qp.drawText(QPointF(hx, hy),
                                f"地平线 {float(horizon) / 1000:.0f} km@海面")
            used += 1
            if used >= 6:
                break

    def _draw_radar_cone(self, qp: QPainter, u: dict, p: QPointF):
        """选中单位的雷达探测扇面（亮范围）。"""
        rng = float(u.get("_radar_range_m", 0.0))
        if rng <= 0.0:
            return
        m_per_px = 40075016.686 * math.cos(math.radians(self.center_lat)) / (TILE << self.zoom)
        r_px = rng / m_per_px
        if r_px < 4.0:
            return
        hdg = float(u.get("heading_deg", 0.0))
        half = 60.0
        steps = 24
        cone = QPainterPath()
        cone.moveTo(p)
        for i in range(steps + 1):
            a = math.radians(hdg - half + (2.0 * half) * i / steps)
            cone.lineTo(p + QPointF(math.sin(a) * r_px, -math.cos(a) * r_px))
        cone.closeSubpath()

        fill = QColor(0x59, 0xc2, 0xe8, 46)
        qp.fillPath(cone, fill)
        qp.setPen(QPen(QColor(0x59, 0xc2, 0xe8, 190), 0.8, Qt.DashLine))
        qp.setBrush(Qt.NoBrush)
        qp.drawPath(cone)

        # 50% / 100% 范围弧
        for frac in (0.5, 1.0):
            rr = r_px * frac
            arc = QPainterPath()
            for i in range(steps + 1):
                a = math.radians(hdg - half + (2.0 * half) * i / steps)
                pt = p + QPointF(math.sin(a) * rr, -math.cos(a) * rr)
                if i == 0:
                    arc.moveTo(pt)
                else:
                    arc.lineTo(pt)
            qp.setPen(QPen(QColor(0x59, 0xc2, 0xe8, 120), 0.7, Qt.DotLine))
            qp.drawPath(arc)

        # 距离标注
        a = math.radians(hdg)
        tip = p + QPointF(math.sin(a) * r_px, -math.cos(a) * r_px)
        qp.setPen(QPen(QColor("#9fdcf0"), 1))
        qp.setFont(QFont("Consolas", 8))
        qp.drawText(tip + QPointF(4, -4), f"{rng / 1000.0:.0f} km")

    @staticmethod
    def _draw_unit_symbol(qp: QPainter, p: QPointF, shape: str, color: QColor,
                          fill: bool = True, pen_width: float = 0.9, scale: float = 1.0):
        qp.setPen(QPen(color, pen_width))
        if fill:
            qp.setBrush(QColor(color.red(), color.green(), color.blue(), 70))
        else:
            qp.setBrush(Qt.NoBrush)
        s = scale
        if shape == "ship":
            qp.drawPolygon(QPolygonF([
                p + QPointF(-5 * s, 0), p + QPointF(-2 * s, -2.5 * s),
                p + QPointF(3 * s, -2.5 * s), p + QPointF(5 * s, 0),
                p + QPointF(2 * s, 2.5 * s), p + QPointF(-3 * s, 2.5 * s)]))
        elif shape == "sub":
            qp.drawEllipse(p, 4.5 * s, 2.0 * s)
        elif shape == "air":
            qp.drawPolygon(QPolygonF([p + QPointF(0, -4 * s), p + QPointF(-4 * s, 3 * s),
                                      p + QPointF(0, 1.5 * s), p + QPointF(4 * s, 3 * s)]))
        elif shape == "heli":
            qp.drawPolygon(QPolygonF([p + QPointF(0, -4 * s), p + QPointF(3 * s, 0),
                                      p + QPointF(0, 4 * s), p + QPointF(-3 * s, 0)]))
        elif shape == "ground":
            qp.drawRect(p.x() - 2.5 * s, p.y() - 2.5 * s, 5 * s, 5 * s)
        else:
            qp.drawEllipse(p, 3 * s, 3 * s)

    def _attack_target(self, obj, by_id):
        sc = obj.get("script") or {}
        orders = sc.get("orders") or []
        idx = int(sc.get("index", 0) or 0)
        if not (0 <= idx < len(orders)):
            return None, None
        order = orders[idx] or {}
        mode = order.get("mode")
        if mode == "attack":
            return by_id.get(order.get("target")), order
        if order.get("auto_engage") or mode in ("auto_engage", "patrol"):
            tid = obj.get("target")
            if tid:
                return by_id.get(tid), order
        return None, None

    def _draw_attack_lines(self, qp: QPainter):
        units = getattr(self, "units", None) or []
        bases = getattr(self, "bases", None) or []
        by_id = {u.get("uid"): u for u in units}
        for b in bases:
            by_id[b.get("id")] = b
            for st in b.get("subtargets") or []:
                by_id[st.get("id")] = st
        for obj in list(units) + list(bases):
            if obj.get("state") in ("dead", "disabled") or obj.get("standby"):
                continue
            target, order = self._attack_target(obj, by_id)
            if target is None or target is obj:
                continue
            if target.get("state") in ("dead", "disabled"):
                continue
            if target.get("standby"):
                continue
            p = self._screen(float(obj.get("lat", 0.0)),
                             float(obj.get("lon", 0.0)))
            t = self._screen(float(target.get("lat", 0.0)),
                             float(target.get("lon", 0.0)))
            strong = (obj is self.selected or target is self.selected)
            alpha = 205 if strong else 145
            width = 1.5 if strong else 1.0
            qp.setPen(QPen(QColor(255, 92, 92, alpha), width, Qt.DashLine))
            qp.drawLine(p, t)
            dx = t.x() - p.x()
            dy = t.y() - p.y()
            dist = math.hypot(dx, dy)
            if dist >= 10.0:
                ux, uy = dx / dist, dy / dist
                px, py = -uy, ux
                base = QPointF(t.x() - ux * 9.0, t.y() - uy * 9.0)
                qp.setPen(Qt.NoPen)
                qp.setBrush(QColor(255, 92, 92, alpha))
                qp.drawPolygon(QPolygonF([
                    t,
                    QPointF(base.x() + px * 3.5, base.y() + py * 3.5),
                    QPointF(base.x() - px * 3.5, base.y() - py * 3.5),
                ]))
            if strong and order and order.get("weapon"):
                wd = None
                try:
                    wd = self._weapon_name(order.get("weapon"))
                except Exception:
                    pass
                if wd:
                    mx, my = (p.x() + t.x()) / 2.0, (p.y() + t.y()) / 2.0
                    qp.setFont(QFont("Microsoft YaHei UI", 7))
                    qp.setPen(QColor(255, 150, 150, 220))
                    qp.drawText(QPointF(mx + 6.0, my - 5.0), str(wd))

    def _weapon_name(self, wid):
        w = getattr(self, "weapons_by_id", None)
        if w:
            return (w.get(wid) or {}).get("name") or wid
        return wid

    def _draw_projectiles(self, qp: QPainter):
        projs = getattr(self, "projectiles", None)
        if not projs:
            return
        qp.setFont(QFont("Microsoft YaHei UI", 7))
        ballistic = {"icbm", "irbm", "mrbm", "srbm", "slbm"}
        for p in projs:
            lat = p.get("lat")
            lon = p.get("lon")
            if lat is None or lon is None:
                continue
            pos = self._screen(float(lat), float(lon))
            kind = p.get("kind", "")
            if p.get("intercept"):
                color = QColor("#7dffb2")
            elif kind == "torpedo":
                color = QColor("#5be7ff")
            elif kind == "asroc":
                color = QColor("#ffb74d")
            elif kind in ballistic:
                color = QColor("#ff795c")
            elif kind == "cruise_missile":
                color = QColor("#ffb74d")
            else:
                color = QColor("#ffd166")
            tlat = p.get("target_lat")
            tlon = p.get("target_lon")
            tpos = None
            if tlat is not None and tlon is not None:
                tpos = self._screen(float(tlat), float(tlon))
            launch_lat = p.get("launch_lat")
            launch_lon = p.get("launch_lon")
            if launch_lat is not None and launch_lon is not None:
                lpos = self._screen(float(launch_lat), float(launch_lon))
                if tpos is not None:
                    qp.setPen(QPen(QColor(color.red(), color.green(),
                                          color.blue(), 55),
                                   1.0, Qt.DotLine))
                    qp.drawLine(lpos, tpos)
                qp.setPen(QPen(QColor(color.red(), color.green(),
                                      color.blue(), 165), 1.6))
                qp.drawLine(lpos, pos)
                qp.setPen(QPen(QColor(color.red(), color.green(),
                                      color.blue(), 190), 1.2))
                qp.setBrush(Qt.NoBrush)
                qp.drawEllipse(lpos, 3.5, 3.5)
            if tpos is not None:
                qp.setPen(QPen(QColor(color.red(), color.green(),
                                      color.blue(), 105), 1.0, Qt.DotLine))
                qp.drawLine(pos, tpos)
                ang = math.atan2(tpos.y() - pos.y(), tpos.x() - pos.x())
            else:
                ang = 0.0
            qp.setPen(Qt.NoPen)
            qp.setBrush(QColor(color.red(), color.green(), color.blue(), 55))
            qp.drawEllipse(pos, 9, 9)
            qp.save()
            qp.translate(pos)
            qp.rotate(math.degrees(ang))
            qp.setPen(QPen(QColor("#ffffff"), 1))
            qp.setBrush(color)
            qp.drawPolygon(QPolygonF([QPointF(9, 0), QPointF(-5, -4),
                                      QPointF(-5, 4)]))
            qp.restore()
            show_label = self.zoom >= 7 or kind in ballistic or kind == "cruise_missile"
            if show_label:
                label = str(p.get("weapon_name", p.get("weapon", "")))
                if p.get("intercept"):
                    label = "拦截 · " + label
                if tlat is not None and tlon is not None:
                    try:
                        remain = geo.haversine_m(
                            float(lat), float(lon),
                            float(tlat), float(tlon)) / 1000.0
                        label += f" · {remain:.0f} km"
                    except (TypeError, ValueError):
                        pass
                qp.setPen(QPen(QColor("#e8eef5"), 1))
                qp.drawText(pos + QPointF(8, -6), label)

    def _draw_waypoints(self, qp: QPainter):
        if self.waypoints:
            self._draw_route(qp, self.waypoints, numbered=True)
        elif self.route:
            self._draw_route(qp, self.route, numbered=not self.route_closed,
                             closed=self.route_closed)

    def _draw_route(self, qp: QPainter, points, numbered: bool = True,
                    closed: bool = False):
        pts = [self._screen(lat, lon) for (lat, lon) in points]
        if len(pts) < 2:
            return
        qp.setPen(QPen(QColor("#5b9dd9"), 2, Qt.DashLine))
        for i in range(1, len(pts)):
            qp.drawLine(pts[i - 1], pts[i])
        if closed:
            qp.drawLine(pts[-1], pts[0])
        qp.setPen(QPen(QColor("#5b9dd9"), 2))
        qp.setBrush(Qt.NoBrush)
        for i, p in enumerate(pts):
            qp.drawEllipse(p, 5, 5)
            if numbered:
                qp.setFont(QFont("Consolas", 8))
                qp.drawText(p + QPointF(7, 14), str(i + 1))

    def _draw_ref_points(self, qp: QPainter):
        if not self.ref_points:
            return
        qp.setFont(QFont("Microsoft YaHei UI", 8))
        for rp in self.ref_points:
            p = self._screen(float(rp["lat"]), float(rp["lon"]))
            if not (-40 < p.x() < self.width() + 40 and -40 < p.y() < self.height() + 40):
                continue
            qp.setPen(QPen(QColor("#e8c547"), 1.1))
            qp.setBrush(Qt.NoBrush)
            qp.drawRect(p.x() - 4, p.y() - 4, 8, 8)
            qp.drawLine(p.x() - 4, p.y(), p.x() + 4, p.y())
            qp.drawLine(p.x(), p.y() - 4, p.x(), p.y() + 4)
            qp.setPen(QPen(QColor("#ffe58a"), 1))
            qp.drawText(p + QPointF(8, -6), str(rp.get("name", "")))

    def _draw_scale(self, qp: QPainter):
        m_per_px = 40075016.686 * math.cos(math.radians(self.center_lat)) / (TILE << self.zoom)
        km_per_px = m_per_px / 1000.0
        want = 110.0 * km_per_px
        km = 1
        for cand in (0.5, 1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000):
            km = cand
            if cand >= want:
                break
        px = km / km_per_px
        x0, y0 = 16, self.height() - 22
        qp.setPen(QPen(QColor("#e8eef5"), 1))
        qp.drawLine(QPointF(x0, y0), QPointF(x0 + px, y0))
        qp.drawLine(QPointF(x0, y0 - 4), QPointF(x0, y0 + 4))
        qp.drawLine(QPointF(x0 + px, y0 - 4), QPointF(x0 + px, y0 + 4))
        qp.setFont(QFont("Consolas", 8))
        qp.drawText(QPointF(x0, y0 - 6), f"{km:g} km")

    def _draw_title(self, qp: QPainter):
        qp.setPen(QPen(TEXT, 1))
        qp.setFont(QFont("Microsoft YaHei UI", 10, QFont.Bold))
        qp.drawText(QPointF(14, 20), self.map_data.get("name", ""))
        qp.setFont(QFont("Consolas", 8))
        qp.setPen(QPen(QColor("#8b97a5"), 1))
        qp.drawText(QPointF(14, 36), f"{self.source['name']}  ·  Z{self.zoom}")

    def _draw_selected(self, qp: QPainter):
        sel = self.selected
        if not sel or "name" not in sel:
            return
        text = (f"Selected: {sel.get('name', '')}  "
                f"({sel.get('category', '')}, {sel.get('nation', '')})")
        qp.setFont(QFont("Microsoft YaHei UI", 9))
        w = qp.fontMetrics().horizontalAdvance(text)
        qp.fillRect(QRectF(8, 44, w + 14, 20), QColor(8, 12, 16, 160))
        qp.setPen(QPen(QColor("#e8eef5"), 1))
        qp.drawText(QPointF(15, 58), text)

    @staticmethod
    def _fmt_dms(v: float, pos: str, neg: str) -> str:
        hemi = pos if v >= 0 else neg
        v = abs(v)
        d = int(v)
        m = int((v - d) * 60)
        s = (v - d - m / 60.0) * 3600
        return f"{hemi}{d}°{m:02d}'{s:04.1f}\""

    def _draw_hover(self, qp: QPainter):
        if self.hover_pos is None or self.hover_latlon is None:
            return
        if self.hover_unit is not None:
            return
        lat, lon = self.hover_latlon
        lines = [f"{self._fmt_dms(lat, 'N', 'S')}, {self._fmt_dms(lon, 'E', 'W')}"]
        sel = self.selected
        if sel and "lat" in sel:
            d = geo.haversine_m(lat, lon, float(sel["lat"]), float(sel["lon"]))
            lines.append(f"距选中 {d / 1852.0:.0f} 海里 · {d / 1000.0:.0f} km")
        land = geo.point_in_land(lat, lon, self.map_data.get("land", []))
        lines.append(f"地表 {'陆地' if land else '海域'}")
        if self.time_line:
            lines.append(self.time_line)
        lines.append("天气 暂无数据")

        qp.setFont(QFont("Microsoft YaHei UI", 8))
        fm = qp.fontMetrics()
        w = max(fm.horizontalAdvance(t) for t in lines) + 12
        h = fm.height() * len(lines) + 8
        x = self.hover_pos.x() + 14
        y = self.hover_pos.y() + 14
        if x + w > self.width() - 4:
            x = self.hover_pos.x() - w - 14
        if y + h > self.height() - 4:
            y = self.hover_pos.y() - h - 14
        qp.fillRect(QRectF(x, y, w, h), QColor(8, 12, 16, 195))
        qp.setPen(QPen(QColor("#dbe4ee"), 1))
        for i, t in enumerate(lines):
            qp.drawText(QPointF(x + 6, y + fm.ascent() + 4 + i * fm.height()), t)

    def _draw_hover_unit(self, qp: QPainter):
        u = self.hover_unit
        if u is None or u.get("state") == "dead" or u.get("standby"):
            return
        p = self._screen(float(u["lat"]), float(u["lon"]))
        uid_tail = str(u.get("uid", "")).split("#")[-1]
        lines = [f"{u.get('name', '')}  #{uid_tail}"]
        lines.append(f"航向 {float(u.get('heading_deg', 0.0)):.0f}°")
        lines.append(f"速度 {float(u.get('speed_mps', 0.0)):.0f} m/s")
        alt = u.get("alt_m")
        if alt is not None:
            lines.append(f"高度 {float(alt):.0f} m")
        fuel = u.get("fuel")
        if fuel is not None:
            lines.append(f"燃油 {float(fuel) * 100:.0f}%")
        qp.setFont(QFont("Microsoft YaHei UI", 8))
        fm = qp.fontMetrics()
        w = max(fm.horizontalAdvance(t) for t in lines) + 12
        h = fm.height() * len(lines) + 8
        x = p.x() + 12
        y = p.y() - h - 12
        if y < 4:
            y = p.y() + 12
        if x + w > self.width() - 4:
            x = self.width() - w - 4
        qp.fillRect(QRectF(x, y, w, h), QColor(8, 12, 16, 205))
        qp.setPen(QPen(QColor("#e8eef5"), 1))
        for i, t in enumerate(lines):
            qp.drawText(QPointF(x + 6, y + fm.ascent() + 4 + i * fm.height()), t)

    def _draw_attribution(self, qp: QPainter):
        qp.setFont(QFont("Consolas", 7))
        qp.setPen(QPen(QColor("#7d8894"), 1))
        text = self.source.get("attribution", "")
        w = qp.fontMetrics().horizontalAdvance(text)
        qp.drawText(QPointF(self.width() - w - 8, self.height() - 8), text)
