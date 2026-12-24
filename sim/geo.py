#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""地理工具：经纬度 ↔ 本地平面坐标、球面距离、方位角、点在多边形内。

本地平面用等距圆柱近似（适合战役级、几十到几千公里）：
    x = (lon - lon0) * cos(lat0) * R
    y = (lat - lat0) * R
R = 6371 km。误差在几百公里内 < 0.5%。
"""

from __future__ import annotations

import math

EARTH_R = 6371000.0


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_R * math.asin(min(1.0, math.sqrt(a)))


def to_xy(lat: float, lon: float, ref_lat: float, ref_lon: float):
    x = math.radians(lon - ref_lon) * math.cos(math.radians(ref_lat)) * EARTH_R
    y = math.radians(lat - ref_lat) * EARTH_R
    return x, y


def to_latlon(x: float, y: float, ref_lat: float, ref_lon: float):
    lat = ref_lat + math.degrees(y / EARTH_R)
    lon = ref_lon + math.degrees(x / (EARTH_R * math.cos(math.radians(ref_lat))))
    return lat, lon


def bearing_deg(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """初始方位角（真北为 0，顺时针）。"""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    x = math.sin(dl) * math.cos(p2)
    y = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(x, y)) + 360.0) % 360.0


def point_in_ring(lat: float, lon: float, ring) -> bool:
    """射线法判断点是否在环内。ring: [[lon, lat], ...]"""
    inside = False
    n = len(ring)
    j = n - 1
    for i in range(n):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if ((yi > lat) != (yj > lat)) and \
           (lon < (xj - xi) * (lat - yi) / ((yj - yi) or 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def point_in_land(lat: float, lon: float, land) -> bool:
    """land: 多边形列表，每个多边形是环列表（外环 + 洞）。"""
    for poly in land:
        if not poly:
            continue
        if point_in_ring(lat, lon, poly[0]):
            in_hole = any(point_in_ring(lat, lon, hole) for hole in poly[1:])
            if not in_hole:
                return True
    return False


def nearest_sea_point(lat: float, lon: float, land, avoid=(), min_sep_km: float = 5.0,
                      max_km: float = 200.0, step_km: float = 3.0,
                      angles: int = 36):
    """在 land 数据中寻找距离给定点最近的海域点。

    逐圈向外搜索（step_km/angles 决定精度）；避开 avoid 中已有舰艇的
    min_sep_km 范围。找不到时返回原坐标。
    """
    def is_sea(a, b):
        return not point_in_land(a, b, land)

    def far_enough(a, b):
        for p in avoid or ():
            if haversine_m(a, b, float(p[0]), float(p[1])) < min_sep_km * 1000.0:
                return False
        return True

    if is_sea(lat, lon) and far_enough(lat, lon):
        return float(lat), float(lon)
    steps = int(max(1.0, max_km) / max(0.1, step_km))
    for i in range(1, steps + 1):
        dist = i * step_km
        for j in range(max(4, angles)):
            ang = 2.0 * math.pi * j / max(4, angles)
            dlat = dist * math.cos(ang) / 110.57
            dlon = (dist * math.sin(ang)
                    / (111.32 * max(math.cos(math.radians(lat)), 0.1)))
            lat2, lon2 = lat + dlat, lon + dlon
            if is_sea(lat2, lon2) and far_enough(lat2, lon2):
                return float(lat2), float(lon2)
    return float(lat), float(lon)
