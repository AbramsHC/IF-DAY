#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""基地模块：驻扎关系、容量核算、环形停放位置。

数据里的基地是静态字典；"驻军"关系由单位运行时的 home_base 字段给出。
这里集中所有与驻扎相关的纯函数，地图/面板/窗口共用。
"""
from __future__ import annotations

import math

AIR_CATS = {
    "fighter", "bomber", "aew", "ew", "transport", "tanker", "trainer",
    "uav", "helicopter",
}
SHIP_CATS = {
    "carrier", "cruiser", "destroyer", "frigate", "corvette", "missile_boat",
    "amphibious", "submarine", "auxiliary_supply", "hospital", "salvage",
    "submarine_support", "minesweeper", "training",
}
# 计入基地“下属火力”的编制单位：地面固定/半固定火力，不含飞机、舰艇和潜艇。
BASE_FIREPOWER_CATS = {"sam", "coastal_battery", "ground_vehicle"}


def base_firepower_units(base_id, stationing, unit_by_id):
    """按编制表取某基地的下属火力单位（只取带武器的地面编制单位）。"""
    out = []
    for rec in stationing or []:
        if rec.get("base") != base_id:
            continue
        tpl = unit_by_id.get(rec.get("unit"))
        if tpl is None or tpl.get("category") not in BASE_FIREPOWER_CATS:
            continue
        weapons = []
        for w in tpl.get("weapons") or []:
            wid = w.get("weapon")
            try:
                count = int(w.get("count", 0) or 0)
            except (TypeError, ValueError):
                count = 0
            if wid and count > 0:
                weapons.append({"weapon": wid, "count": count})
        if weapons:
            out.append({
                "unit_id": tpl.get("id"),
                "name": tpl.get("name", tpl.get("id")),
                "category": tpl.get("category"),
                "weapons": weapons,
                "oob_count": rec.get("count"),
            })
    return out


def base_firepower_weapons(base_id, stationing, unit_by_id):
    """把基地下属火力单位的武器按型号汇总成基地武器列表。"""
    agg = {}
    for row in base_firepower_units(base_id, stationing, unit_by_id):
        for w in row["weapons"]:
            wid = w["weapon"]
            agg[wid] = int(agg.get(wid, 0)) + int(w["count"])
    return [{"weapon": wid, "count": count} for wid, count in agg.items()]


def slot_kind(unit: dict) -> str:
    """单位占用的基地资源类型：air / sea / ground。"""
    cat = unit.get("category", "")
    if cat in AIR_CATS:
        return "air"
    if cat in SHIP_CATS:
        return "sea"
    return "ground"


def standby_label(unit: dict) -> str:
    """待命/在港状态的显示标签：未起飞、未出港或待命。"""
    if not unit.get("standby"):
        return ""
    cat = unit.get("category")
    if cat in AIR_CATS:
        return "未起飞"
    if cat in SHIP_CATS:
        return "未出港"
    return "待命"


def stationed_units(units, base_id):
    return [u for u in units if u.get("home_base") == base_id]


def capacity_usage(base: dict, units) -> dict:
    """返回容量占用：parking/berths（若基地有该容量）+ 分类计数。"""
    st = stationed_units(units, base.get("id"))
    counts = {"air": 0, "sea": 0, "ground": 0}
    for u in st:
        counts[slot_kind(u)] += 1
    cap = base.get("capacity", {})
    usage = {"total": len(st), **counts}
    if "parking" in cap:
        usage["parking"] = counts["air"]
    if "berths" in cap:
        usage["berths"] = counts["sea"]
    return usage


def capacity_problems(base: dict, units):
    """超出容量时返回可读的提示列表。"""
    cap = base.get("capacity", {})
    usage = capacity_usage(base, units)
    problems = []
    if "parking" in cap and usage.get("parking", 0) > int(cap["parking"]):
        problems.append(f"停车位 {usage['parking']}/{cap['parking']}")
    if "berths" in cap and usage.get("berths", 0) > int(cap["berths"]):
        problems.append(f"泊位 {usage['berths']}/{cap['berths']}")
    return problems


def compatible_unit(unit: dict, base: dict) -> bool:
    """停放兼容性：飞机→机场，舰艇→海军基地，地面单位→任意基地。"""
    kind = slot_kind(unit)
    cat = base.get("category")
    if kind == "air":
        return cat == "airbase"
    if kind == "sea":
        return cat == "naval_base"
    return cat in ("airbase", "naval_base", "ground_base", "sam_site",
                   "radar_site", "command_post", "depot", "missile_site")


def place_around(base: dict, index: int, count: int, radius_deg: float = 0.22):
    """在基地周围按环形分配经纬度（和原想定载入逻辑一致）。"""
    ang = 2.0 * math.pi * index / max(count, 1)
    lat = float(base["lat"]) + radius_deg * math.sin(ang)
    lon = float(base["lon"]) + radius_deg * math.cos(ang) / max(
        math.cos(math.radians(float(base["lat"]))), 0.1)
    lon = ((lon + 180.0) % 360.0) - 180.0
    return round(lat, 4), round(lon, 4)


def slot_label(kind: str) -> str:
    return {"air": "航空", "sea": "舰艇", "ground": "地面"}.get(kind, kind)
