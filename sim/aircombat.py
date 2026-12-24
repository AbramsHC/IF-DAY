#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""空中目标毁伤模型。

- 空中目标先按隐身 RCS 计算“未命中概率”；武器的 pk 再乘上未命中后的剩余概率，
  得到最终命中概率。
- 小型战斗机（category == fighter）命中即 100% 损毁。
- 其他空中目标命中后按弹头质量累计损伤（warhead_kg / 60，限制在 15%–100%）。
- 非空中目标沿用原有 pk × 弹头/150 的占位损伤模型。

数值用于演示级推演，不替代真实 Pk 曲线、红外/雷达制导差异与电子战。
"""
from __future__ import annotations

import math

from sim.base import AIR_CATS

RCS_REF_M2 = 10.0
RCS_BASE_MISS = 0.08
RCS_MISS_PER_DECADE = 0.10
RCS_MIN_MISS = 0.05
RCS_MAX_MISS = 0.75
AIR_REFERENCE_WARHEAD_KG = 60.0

DEFAULT_RCS = {
    "fighter": 5.0, "bomber": 50.0, "aew": 50.0, "ew": 20.0,
    "transport": 50.0, "tanker": 50.0, "trainer": 3.0,
    "uav": 1.0, "helicopter": 5.0,
}


def is_air_target(target: dict) -> bool:
    return target.get("category") in AIR_CATS


def rcs_of(target: dict):
    sig = target.get("signatures") or {}
    rcs = sig.get("rcs_m2")
    if rcs is None:
        rcs = DEFAULT_RCS.get(target.get("category"))
    try:
        return float(rcs) if rcs is not None else None
    except (TypeError, ValueError):
        return None


def stealth_miss_chance(target: dict) -> float:
    rcs = rcs_of(target)
    if rcs is None:
        return RCS_BASE_MISS
    miss = RCS_BASE_MISS + RCS_MISS_PER_DECADE * math.log10(
        RCS_REF_M2 / max(rcs, 1e-9))
    return max(RCS_MIN_MISS, min(RCS_MAX_MISS, miss))


def hit_chance(target: dict, weapon_pk) -> tuple:
    """返回 (未命中概率, 最终命中概率)。"""
    miss = stealth_miss_chance(target)
    try:
        pk = max(0.0, min(1.0, float(weapon_pk)))
    except (TypeError, ValueError):
        pk = 0.0
    hit = max(0.0, min(1.0, pk * (1.0 - miss)))
    return miss, hit


def is_small_fighter(target: dict) -> bool:
    return target.get("category") == "fighter"


def damage_on_hit(target: dict, weapon: dict) -> float:
    if is_small_fighter(target):
        return 1.0
    try:
        warhead = float(weapon.get("warhead_kg", 20.0) or 20.0)
    except (TypeError, ValueError):
        warhead = 20.0
    return max(0.15, min(1.0, warhead / AIR_REFERENCE_WARHEAD_KG))
