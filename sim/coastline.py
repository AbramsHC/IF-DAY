#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""海岸线判定。

利用地图的 land 多边形（1:110m）计算基地到海岸线的近似距离，并给出
沿海 / 近岸 / 内陆的判定。1:110m 底图不包含一些小型岛屿；现有想定中的
岛屿基地通过 ISLAND_BASE_IDS 显式标为“岛屿沿海”，避免被误判为远海/内陆。
"""
from __future__ import annotations

import math

from sim import geo

COASTAL_KM = 50.0
NEAR_COAST_KM = 150.0

# 1:110m 底图未收录（或未完整收录）的小岛基地。
ISLAND_BASE_IDS = {
    "base_kadena", "base_futenma", "base_white_beach",
    "base_camp_butler", "base_andersen", "base_guam_naval",
    "base_camp_blaz", "base_woody", "base_mischief",
    "base_fiery_cross",
}


def _segment_distance_km(lat, lon, a, b):
    """点到线段 ab 的近似距离；a/b = [lon, lat]。"""
    kx = 111.32 * math.cos(math.radians(lat))
    ky = 110.57
    ax = (float(a[0]) - lon) * kx
    ay = (float(a[1]) - lat) * ky
    bx = (float(b[0]) - lon) * kx
    by = (float(b[1]) - lat) * ky
    vx, vy = bx - ax, by - ay
    l2 = vx * vx + vy * vy
    if l2 <= 0:
        t = 0.0
    else:
        t = max(0.0, min(1.0, -(ax * vx + ay * vy) / l2))
    return math.hypot(ax + t * vx, ay + t * vy)


def distance_to_coast_km(lat, lon, land):
    """到最近海岸线段的距离（km）；没有 land 数据时返回 None。"""
    if not land:
        return None
    best = None
    for poly in land:
        for ring in poly:
            for i in range(1, len(ring)):
                d = _segment_distance_km(lat, lon, ring[i - 1], ring[i])
                if best is None or d < best:
                    best = d
    return best


def base_coast_info(base, land):
    """返回基地的海岸线判定信息。"""
    bid = str(base.get("id") or "")
    lat, lon = float(base["lat"]), float(base["lon"])
    naval = base.get("category") == "naval_base"
    if bid in ISLAND_BASE_IDS:
        return {
            "island": True, "coastal": True, "on_land": None,
            "distance_km": None, "label": "岛屿沿海",
        }
    dist = distance_to_coast_km(lat, lon, land)
    on_land = geo.point_in_land(lat, lon, land) if land else None
    if dist is None:
        label = "未判定"
        coastal = bool(naval)
    elif dist <= COASTAL_KM:
        label = "沿海"
        coastal = True
    elif dist <= NEAR_COAST_KM:
        label = "近岸"
        coastal = bool(naval)
    elif on_land:
        label = "内陆"
        coastal = bool(naval)
    else:
        label = "离岸（岛屿未收录）"
        coastal = bool(naval)
    if naval and not coastal:
        coastal = True
    if naval and label in ("内陆", "离岸（岛屿未收录）"):
        label = "沿海（海军基地）" if dist is not None and dist <= NEAR_COAST_KM else "离岸（海军基地）"
    return {
        "island": False, "coastal": coastal, "on_land": on_land,
        "distance_km": dist, "label": label,
    }


def coast_text(info):
    """用于面板显示的短文本。"""
    label = info.get("label") or "未判定"
    if info.get("island"):
        return f"{label}（1:110m 底图未收录小岛）"
    dist = info.get("distance_km")
    if dist is None:
        return label
    return f"{label} · 距海岸线约 {dist:.0f} km"
