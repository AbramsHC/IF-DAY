#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""地面单位防护属性。

字段格式：protection = [本体设计防护, 外部附加防护, 冲击波防护]，单位为百分比。

- 本体设计防护：按单位类型从 DESIGN_DEFAULTS 取默认值；
- 外部附加防护：初始 0，后续由手动加固/改装流程修改；
- 冲击波防护：地面 0，地下单位 100。

当前按用户给定的初始口径，设计防护默认表先全部为 0；后续可直接在
DESIGN_DEFAULTS 中填类型默认值，不必逐单位改数据。
"""
from __future__ import annotations

from sim.domains import GROUND_CATS

# 当前地面单位类别；未来若有更细的 unit_type/protection_type，可扩展此表。
DESIGN_DEFAULTS = {
    "ground_vehicle": 0.0,
    "sam": 0.0,
    "coastal_battery": 0.0,
}
EXTERNAL_DEFAULT = 0.0
SHOCKWAVE_GROUND = 0.0
SHOCKWAVE_UNDERGROUND = 100.0

# 井基/发射井导弹、井基发射阵地、战略指挥所：按地下单位处理。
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


def protection_type(unit: dict) -> str:
    return str(unit.get("protection_type") or unit.get("unit_type")
               or unit.get("category") or "")


def design_default(unit: dict) -> float:
    return _clamp(DESIGN_DEFAULTS.get(protection_type(unit), 0.0))


def is_underground(unit: dict) -> bool:
    """显式 underground 标记优先；否则按内置地下单位 ID 判断。"""
    if unit.get("underground") is not None:
        return bool(unit.get("underground"))
    return unit.get("id") in UNDERGROUND_UNIT_IDS


def shockwave_protection(unit: dict) -> float:
    return SHOCKWAVE_UNDERGROUND if is_underground(unit) else SHOCKWAVE_GROUND


def ensure_protection(unit: dict) -> dict:
    """给地面单位补齐/校正防护字段；保留已有的设计/附加防护值。"""
    if not is_ground_unit(unit):
        return unit
    current = unit.get("protection")
    if isinstance(current, (list, tuple)) and len(current) >= 3:
        design = _clamp(current[0])
        external = _clamp(current[1])
    else:
        design = design_default(unit)
        external = EXTERNAL_DEFAULT
    unit["protection"] = [
        design,
        external,
        shockwave_protection(unit),
    ]
    # 显式记录，便于 UI/存档检查“为什么冲击波是 100”。
    unit["underground"] = is_underground(unit)
    return unit


def ensure_all(units) -> list:
    for unit in units:
        ensure_protection(unit)
    return units


def get_protection(unit: dict):
    """返回已有三元素防护；非地面单位返回 None。"""
    if not is_ground_unit(unit):
        return None
    ensure_protection(unit)
    return unit["protection"]


def set_external_protection(unit: dict, percent) -> float:
    """后期手动加固入口：修改外部附加防护，限制在 0–100。"""
    ensure_protection(unit)
    if not is_ground_unit(unit):
        return 0.0
    unit["protection"][1] = _clamp(percent)
    return unit["protection"][1]


def set_underground(unit: dict, underground: bool) -> bool:
    """改变地下/地面归属时同步冲击波防护。"""
    unit["underground"] = bool(underground)
    if is_ground_unit(unit):
        ensure_protection(unit)
        unit["protection"][2] = shockwave_protection(unit)
    return bool(underground)
