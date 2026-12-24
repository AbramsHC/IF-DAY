#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""基地下属设施：跑道、配套设施、港口。数据来自 base.capacity，按需生成显示行。"""
from __future__ import annotations

FACILITY_LABELS = (
    ("parking", "停机位"),
    ("repair_level", "修理厂"),
    ("fuel_kg", "油库"),
    ("ammo_kg", "弹药库"),
    ("height_m", "天线高度"),
    ("mobility", "机动性"),
    ("launchers", "发射架"),
    ("reload_s", "再装填"),
    ("staff", "人员"),
    ("garrison", "编制"),
)

MOBILITY_LABEL = {"fixed": "固定", "mobile": "机动", "towed": "牵引"}

# 这些配套设施会被生成为地图上的独立可摧毁目标。
TARGET_FACILITY_KEYS = (
    "parking", "repair_level", "fuel_kg", "ammo_kg",
    "height_m", "launchers", "staff", "garrison",
)

# 基地设施目标的最大 Damage Point（DP）耐久。数值为游戏化估计值。
TARGET_MAX_DP = {
    "runway": 500.0, "port": 400.0, "radar": 200.0,
    "parking": 300.0, "repair_level": 400.0, "fuel_kg": 450.0,
    "ammo_kg": 500.0, "height_m": 200.0, "launchers": 300.0,
    "staff": 150.0, "garrison": 250.0,
}


def target_max_dp(spec):
    kind = spec.get("kind") if isinstance(spec, dict) else ""
    if kind in TARGET_MAX_DP:
        return float(TARGET_MAX_DP[kind])
    key = ""
    if isinstance(spec, dict):
        key = spec.get("key") or spec.get("facility_key") or ""
    return float(TARGET_MAX_DP.get(key, 300.0))


def runway_rows(base):
    cap = base.get("capacity") or {}
    rows = []
    for i, r in enumerate(cap.get("runways") or [], 1):
        length = float(r.get("length_m") or 0.0)
        heading = float(r.get("heading_deg") or 0.0)
        rows.append({
            "index": i - 1,
            "key": f"runway:{i - 1}",
            "heading_deg": heading,
            "name": r.get("name") or f"跑道 {i}",
            "value": f"{length:.0f} m · {heading:03.0f}°",
        })
    return rows


def _facility_value(key, cap, usage):
    val = cap.get(key)
    if key == "parking":
        return f"{usage.get('parking', 0)}/{int(val)}"
    if key == "repair_level":
        return f"等级 {val}"
    if key in ("fuel_kg", "ammo_kg"):
        return f"{float(val) / 1e6:.1f} kt"
    if key == "height_m":
        return f"{float(val):.0f} m"
    if key == "mobility":
        return MOBILITY_LABEL.get(str(val), str(val))
    if key == "launchers":
        return f"{int(val)} 部"
    if key == "reload_s":
        return f"{float(val):.0f} s"
    if key in ("staff", "garrison"):
        return f"{int(val)} 人"
    return str(val)


def facility_rows(base, usage=None):
    cap = base.get("capacity") or {}
    usage = usage or {}
    rows = []
    for key, label in FACILITY_LABELS:
        if key in cap:
            rows.append({"key": key, "name": label,
                         "value": _facility_value(key, cap, usage)})
    return rows


def port_rows(base, usage=None, coastal=True):
    """基地下属港口；没有泊位/干船坞，或非沿海基地时不生成。"""
    cap = base.get("capacity") or {}
    usage = usage or {}
    if not coastal and base.get("category") != "naval_base":
        return []
    if "berths" not in cap and "drydocks" not in cap:
        return []
    base_name = str(base.get("name") or base.get("id") or "基地")
    name = base_name if base_name.endswith("港") else base_name + "港区"
    return [{
        "id": f"{base.get('id')}_port",
        "index": 0,
        "name": name,
        "berths": int(cap.get("berths", 0)),
        "drydocks": int(cap.get("drydocks", 0)),
        "used_berths": int(usage.get("berths", 0)),
    }]


def target_specs(base):
    """把基地基础设施行转换为独立目标的规格。"""
    specs = []
    for r in runway_rows(base):
        specs.append({
            "kind": "runway", "key": r.get("key", "runway"),
            "index": int(r.get("index", 0)),
            "name": r.get("name", ""), "value": r.get("value", ""),
            "heading_deg": r.get("heading_deg", 0.0),
        })
    for i, p in enumerate(port_rows(base, {}, True)):
        specs.append({
            "kind": "port", "key": "port", "index": i,
            "name": p.get("name", ""),
            "value": (f"泊位 {p.get('berths', 0)} · "
                      f"干船坞 {p.get('drydocks', 0)}"),
        })
    for r in facility_rows(base, {}):
        if r.get("key") in TARGET_FACILITY_KEYS:
            specs.append({
                "kind": "facility", "key": r.get("key", ""),
                "index": 0, "name": r.get("name", ""),
                "value": r.get("value", ""),
            })
    return specs


def target_status_text(target):
    """独立基地目标的损伤显示文本。"""
    if target is None:
        return ""
    if target.get("state") in ("dead", "disabled"):
        return "已摧毁"
    dmg = float(target.get("damage", 0.0) or 0.0)
    max_dp = float(target.get("max_dp", 0.0) or 0.0)
    dp = float(target.get("dp", max_dp * (1.0 - dmg)) or 0.0)
    if dmg > 0.0:
        if max_dp > 0.0:
            return f"损伤 {dmg * 100:.0f}%（DP {dp:.0f}/{max_dp:.0f}）"
        return f"损伤 {dmg * 100:.0f}%"
    return "完好"
