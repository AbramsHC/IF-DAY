#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""城市内设施/重点区域的防护属性。

字段格式：protection = [本体设计防护, 外部附加防护, 冲击波防护]，单位为百分比。

- 本体设计防护：按城市设施类型（facility_type）从 DESIGN_DEFAULTS 取默认值；
- 外部附加防护：初始 0，后续由手动加固/改装流程修改；
- 冲击波防护：地上 0，地下 100。

防护类型标签 protection_type 只有两个值：ground（地上）/ underground（地下）。
设施/设备转移时调用 set_protection_type()，冲击波防护随之同步；设计/附加防护不变。

当前仅城市内设施和重点区域（kind = facility / key_area）适用；
军事基地、基地下属设施、城市/区域容器、地面战斗单位不套用本属性。
"""
from __future__ import annotations

# 城市设施/重点区域类型默认设计防护（百分比，已按用户填表）。
# 后续改类型默认只需改这里，不必逐单位改数据。
DESIGN_DEFAULTS = {
    "industrial_park": 0.0,
    "rail_station": 40.0,
    "border_crossing": 80.0,
    "port": 80.0,
    "sports_center": 0.0,
    "university": 20.0,
    "bonded_zone": 90.0,
    "logistics_park": 50.0,
    "tourism_area": 0.0,
    "airport": 80.0,
    "bus_station": 40.0,
    "commercial_district": 40.0,
    "convention_center": 20.0,
    "government_center": 60.0,
    "historic_site": 0.0,
    "lng_terminal": 80.0,
    "power_plant": 100.0,
    "research_park": 50.0,
    "science_city": 50.0,
    "urban_center": 50.0,
}
FACILITY_KINDS = frozenset({"facility", "key_area"})

EXTERNAL_DEFAULT = 0.0
SHOCKWAVE_GROUND = 0.0
SHOCKWAVE_UNDERGROUND = 100.0

PROTECTION_TYPE_GROUND = "ground"
PROTECTION_TYPE_UNDERGROUND = "underground"
PROTECTION_TYPE_LABELS = {
    PROTECTION_TYPE_GROUND: "地上",
    PROTECTION_TYPE_UNDERGROUND: "地下",
}
_TAG_ALIASES = {
    "ground": PROTECTION_TYPE_GROUND,
    "地上": PROTECTION_TYPE_GROUND,
    "underground": PROTECTION_TYPE_UNDERGROUND,
    "地下": PROTECTION_TYPE_UNDERGROUND,
}


def _clamp(value) -> float:
    try:
        value = float(value)
    except (TypeError, ValueError):
        value = 0.0
    return max(0.0, min(100.0, value))


def is_protectable(unit: dict) -> bool:
    """仅城市内设施/重点区域。"""
    return unit.get("kind") in FACILITY_KINDS


# 兼容旧函数名：现在只代表“城市内设施/重点区域”。
def is_city_facility(unit: dict) -> bool:
    return is_protectable(unit)


def design_type_key(unit: dict) -> str:
    return str(unit.get("design_type") or unit.get("facility_type")
               or unit.get("unit_type") or unit.get("kind") or "")


def design_default(unit: dict) -> float:
    return _clamp(DESIGN_DEFAULTS.get(design_type_key(unit), 0.0))


def _resolve_protection_type(unit: dict) -> str:
    raw = unit.get("protection_type")
    if raw in _TAG_ALIASES:
        return _TAG_ALIASES[raw]
    if unit.get("underground") is not None:
        return (PROTECTION_TYPE_UNDERGROUND if unit.get("underground")
                else PROTECTION_TYPE_GROUND)
    return PROTECTION_TYPE_GROUND


def protection_type_label(unit: dict) -> str:
    return PROTECTION_TYPE_LABELS[_resolve_protection_type(unit)]


def is_underground(unit: dict) -> bool:
    return _resolve_protection_type(unit) == PROTECTION_TYPE_UNDERGROUND


def shockwave_protection(unit: dict) -> float:
    return (SHOCKWAVE_UNDERGROUND if is_underground(unit)
            else SHOCKWAVE_GROUND)


def ensure_protection(unit: dict) -> dict:
    """给城市内设施/重点区域补齐/校正防护字段。

    保留已有设计/附加防护值；标签、冲击波防护始终按当前标签校正。
    """
    if not is_protectable(unit):
        return unit
    current = unit.get("protection")
    if isinstance(current, (list, tuple)) and len(current) >= 3:
        design = _clamp(current[0])
        external = _clamp(current[1])
    else:
        design = design_default(unit)
        external = EXTERNAL_DEFAULT
    tag = _resolve_protection_type(unit)
    unit["protection_type"] = tag
    # 兼容镜像；canonical 是 protection_type。
    unit["underground"] = tag == PROTECTION_TYPE_UNDERGROUND
    unit["protection"] = [
        design,
        external,
        SHOCKWAVE_UNDERGROUND if unit["underground"] else SHOCKWAVE_GROUND,
    ]
    return unit


def ensure_all(units) -> list:
    for unit in units:
        ensure_protection(unit)
    return units


def get_protection(unit: dict):
    """返回城市内设施的三元素防护；其他对象返回 None。"""
    if not is_protectable(unit):
        return None
    ensure_protection(unit)
    return unit["protection"]


def set_protection_type(unit: dict, protection_type):
    """转移地上/地下标签：ground↔underground，同步冲击波防护。"""
    key = str(protection_type or "").strip().lower()
    if key not in _TAG_ALIASES:
        raise ValueError(
            "protection_type 必须是 ground/underground（或 地上/地下）")
    tag = _TAG_ALIASES[key]
    ensure_protection(unit)
    unit["protection_type"] = tag
    unit["underground"] = tag == PROTECTION_TYPE_UNDERGROUND
    if is_protectable(unit):
        unit["protection"][2] = shockwave_protection(unit)
    return tag


def set_external_protection(unit: dict, percent) -> float:
    """后期手动加固入口：修改外部附加防护，限制在 0–100。"""
    ensure_protection(unit)
    if not is_protectable(unit):
        return 0.0
    unit["protection"][1] = _clamp(percent)
    return unit["protection"][1]


def set_underground(unit: dict, underground: bool) -> bool:
    """兼容旧接口：切到地下/地上。"""
    tag = set_protection_type(
        unit, PROTECTION_TYPE_UNDERGROUND if underground
        else PROTECTION_TYPE_GROUND)
    return tag == PROTECTION_TYPE_UNDERGROUND
