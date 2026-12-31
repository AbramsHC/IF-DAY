#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""地面单位防护属性。

字段格式：protection = [本体设计防护, 外部附加防护, 冲击波防护]，单位为百分比。

- 本体设计防护：按单位/设计类型从 DESIGN_DEFAULTS 取默认值；
- 外部附加防护：初始 0，后续由手动加固/改装流程修改；
- 冲击波防护：地上 0，地下 100。

防护类型标签 protection_type 只有两个值：
- ground      地上
- underground 地下

装备/设备从地上转到地下或反向转移时调用 set_protection_type()，
冲击波防护会随标签同步变化；本体设计防护和外部附加防护保持不变。
"""
from __future__ import annotations

from sim.domains import GROUND_CATS

# 当前地面设施/单位类别；未来若有更细的设计类型，可扩展此表。
DESIGN_DEFAULTS = {
    "ground_vehicle": 0.0,
    "sam": 0.0,
    "coastal_battery": 0.0,
    "airbase": 0.0,
    "naval_base": 0.0,
    "ground_base": 0.0,
    "missile_site": 0.0,
    "sam_site": 0.0,
    "radar_site": 0.0,
    "command_post": 0.0,
    "depot": 0.0,
    "city": 0.0,
    "region": 0.0,
    "facility": 0.0,
}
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

# 军事基地类别；这些是地面设施的主要防护对象。
BASE_CATEGORIES = frozenset({
    "airbase", "naval_base", "ground_base", "sam_site",
    "radar_site", "command_post", "depot", "missile_site",
})
CITY_OBJECT_CATEGORIES = frozenset({"city", "region"})
FACILITY_KINDS = frozenset({"facility", "key_area"})
# 井基导弹阵地/战略指挥所初始按地下设施处理；可在运行中转移标签。
UNDERGROUND_BASE_CATEGORIES = frozenset({"missile_site", "command_post"})

# 井基/发射井导弹、井基发射阵地、战略指挥所：初始按地下单位处理。
UNDERGROUND_UNIT_IDS = frozenset({
    "rf_silo",
    "rf_command_post",
    "ru_command_post",
    "rf_df4",
    "rf_df5",
    "rf_df5a",
    "rf_df5b",
    "rf_df5c",
    "rf_df31a",
    "us_malmstrom_minuteman3",
    "us_fe_warren_minuteman3",
    "minuteman3",
    "ru_sarmat",
})


def _clamp(value) -> float:
    try:
        value = float(value)
    except (TypeError, ValueError):
        value = 0.0
    return max(0.0, min(100.0, value))


def is_ground_unit(unit: dict) -> bool:
    return (unit.get("category") in GROUND_CATS)


def is_ground_facility(unit: dict) -> bool:
    """地面设施：军事基地、城市/区域、设施、重点区域（含基地下属目标）。"""
    category = unit.get("category")
    return (category in BASE_CATEGORIES
            or category in CITY_OBJECT_CATEGORIES
            or category == "facility"
            or unit.get("kind") in FACILITY_KINDS)


def is_protectable(unit: dict) -> bool:
    return is_ground_unit(unit) or is_ground_facility(unit)


def design_type_key(unit: dict) -> str:
    """本体设计防护使用的设计类型键。"""
    return str(unit.get("design_type") or unit.get("unit_type")
               or unit.get("facility_type") or unit.get("category")
               or unit.get("kind") or "")


def design_default(unit: dict) -> float:
    return _clamp(DESIGN_DEFAULTS.get(design_type_key(unit), 0.0))


def _resolve_protection_type(unit: dict) -> str:
    raw = unit.get("protection_type")
    if raw in _TAG_ALIASES:
        return _TAG_ALIASES[raw]
    if unit.get("underground") is not None:
        return (PROTECTION_TYPE_UNDERGROUND if unit.get("underground")
                else PROTECTION_TYPE_GROUND)
    if unit.get("id") in UNDERGROUND_UNIT_IDS:
        return PROTECTION_TYPE_UNDERGROUND
    if unit.get("category") in UNDERGROUND_BASE_CATEGORIES:
        return PROTECTION_TYPE_UNDERGROUND
    return PROTECTION_TYPE_GROUND


def protection_type_label(unit: dict) -> str:
    return PROTECTION_TYPE_LABELS[_resolve_protection_type(unit)]


def is_underground(unit: dict) -> bool:
    return _resolve_protection_type(unit) == PROTECTION_TYPE_UNDERGROUND


def shockwave_protection(unit: dict) -> float:
    return (SHOCKWAVE_UNDERGROUND if is_underground(unit)
            else SHOCKWAVE_GROUND)


def ensure_protection(unit: dict) -> dict:
    """给地面单位补齐/校正防护字段。

    保留已有的设计/附加防护值；防护类型标签、冲击波防护始终按当前标签校正。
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
    # 保留布尔镜像，兼容旧的存档/检查代码；canonical 是 protection_type。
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
    """返回已有三元素防护；非地面保护对象返回 None。"""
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
