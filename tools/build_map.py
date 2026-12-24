#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 Natural Earth 1:110m land 裁出「第一岛链」区域，写入 data/maps/。

用法：python tools/build_map.py
输入：data/maps/_ne_110m_land.geojson（下载文件）
输出：data/maps/first_island_chain.json
"""

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "data" / "maps" / "_ne_110m_land.geojson"
OUT = ROOT / "data" / "maps" / "first_island_chain.json"

WEST, EAST, SOUTH, NORTH = 105.0, 150.0, 5.0, 45.0


def _interp(a, b, axis, value):
    """在 a→b 连线上求坐标为 value 的点（axis: 0=lon, 1=lat）。"""
    if a[axis] == b[axis]:
        return list(b)
    t = (value - a[axis]) / (b[axis] - a[axis])
    return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t]


def clip_axis(poly, axis, value, keep_greater):
    """半平面裁剪（Sutherland–Hodgman 的单个轴）。"""
    if not poly:
        return []
    out = []
    prev = poly[-1]
    p_in = (prev[axis] >= value) if keep_greater else (prev[axis] <= value)
    for cur in poly:
        c_in = (cur[axis] >= value) if keep_greater else (cur[axis] <= value)
        if c_in != p_in:
            out.append(_interp(prev, cur, axis, value))
        if c_in:
            out.append(list(cur))
        prev, p_in = cur, c_in
    return out


def clip(poly):
    poly = clip_axis(poly, 0, WEST, True)
    poly = clip_axis(poly, 0, EAST, False)
    poly = clip_axis(poly, 1, SOUTH, True)
    poly = clip_axis(poly, 1, NORTH, False)
    return poly


def main():
    if not SRC.exists():
        print("缺少源文件:", SRC)
        return 1
    gj = json.loads(SRC.read_text(encoding="utf-8"))
    land = []
    for feat in gj["features"]:
        geom = feat.get("geometry") or {}
        gtype = geom.get("type")
        coords = geom.get("coordinates", [])
        polys = [coords] if gtype == "Polygon" else coords if gtype == "MultiPolygon" else []
        for poly in polys:
            rings = []
            for ring in poly:
                clipped = clip(ring)
                if len(clipped) >= 3:
                    rings.append([[round(p[0], 4), round(p[1], 4)] for p in clipped])
            if rings:
                land.append(rings)

    out = {
        "id": "first_island_chain",
        "name": "第一岛链",
        "bounds": {"west": WEST, "east": EAST, "south": SOUTH, "north": NORTH},
        "ref": {"lat": 25.0, "lon": 130.0},
        "source": "Natural Earth 1:110m land（公有领域）",
        "notes": "1:110m 精度，适合战役级；起降/瞄准需要更高精度时换 1:10m",
        "land": land,
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    pts = sum(len(r) for p in land for r in p)
    print(f"多边形 {len(land)} 个，顶点 {pts} 个 -> {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
