#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""雷达地平线与探测距离估算。

雷达不是"标称多远就能看多远"：电磁波是直线传播，地/海面会挡住视线。
标准近似（视距）：

    d_km ≈ 4.12 · (√h_r + √h_t)      h 单位米

h_r = 本机天线高度（舰艇桅杆/飞机飞行高度/地面雷达天线），
h_t = 目标高度（海面目标为 0，低空目标取其高度）。

有效探测距离 = min(传感器标称距离, 地平线距离)。

天线高度是**假设值**（数据里没有实际安装高度），按平台类别取常量：
    飞机/直升机 = 当前 alt_m（无则 8000m，直升机 500m）
    水面舰艇    = 25 m（桅杆）
    潜艇        = 10 m（潜望/浮出状态）
    地面/SAM    = 15 m
    其他        = 20 m
这些数值是占位假设，后续可在传感器数据里加 antenna_height_m 覆盖。
"""

from __future__ import annotations

import math

AIR_CATS = {"fighter", "bomber", "aew", "ew", "transport", "tanker",
            "trainer", "uav", "helicopter"}
SHIP_CATS = {"carrier", "destroyer", "frigate", "corvette", "missile_boat",
             "amphibious", "auxiliary_supply", "hospital", "salvage",
             "submarine_support", "minesweeper", "training"}
GROUND_CATS = {"sam", "ground_vehicle", "coastal_battery"}

DEFAULT_ANTENNA_M = 20.0
SHIP_ANTENNA_M = 25.0
SUB_ANTENNA_M = 10.0
GROUND_ANTENNA_M = 15.0


def radar_horizon_m(h_r_m: float, h_t_m: float = 0.0) -> float:
    """两部天线之间的雷达地平线距离（米）。"""
    hr = max(float(h_r_m or 0.0), 0.0)
    ht = max(float(h_t_m or 0.0), 0.0)
    return 4120.0 * (math.sqrt(hr) + math.sqrt(ht))


def effective_radar_range_m(ref_m: float, h_r_m: float, h_t_m: float = 0.0) -> float:
    """受地平线限制后的雷达有效探测距离（米）。"""
    return min(float(ref_m or 0.0), radar_horizon_m(h_r_m, h_t_m))


def antenna_height_m(unit: dict) -> float:
    """平台天线高度（假设值，见模块说明）。"""
    cat = unit.get("category", "")
    alt = unit.get("alt_m")
    if cat in AIR_CATS or alt is not None:
        if alt is not None:
            return float(alt)
        return 500.0 if cat == "helicopter" else 8000.0
    if cat in SHIP_CATS:
        return SHIP_ANTENNA_M
    if cat == "submarine":
        return SUB_ANTENNA_M
    if cat in GROUND_CATS:
        return GROUND_ANTENNA_M
    return DEFAULT_ANTENNA_M


def target_height_m(target: dict) -> float:
    alt = target.get("alt_m")
    return float(alt) if alt is not None else 0.0


def _emcon_allows(unit: dict, kind: str) -> bool:
    """当前 EMCON/静默状态是否允许这种传感器工作。

    IF DAY 的传感器数据还没有统一的“主动/被动”字段，因此这里做最小但明确的约束：
    - 雷达：只有主动且未静默时探测；被动雷达不发射，不能发现目标。
    - 声呐：静默时关闭；被动声呐仍可监听，不因被动模式被禁用。
    - ESM/红外：被动接收，保持可用。
    """
    if kind in ("radar", "sonar") and unit.get("silent"):
        return False
    if kind == "radar":
        emcon = unit.get("emcon") or {}
        return str(emcon.get("radar", "active") or "active") != "passive"
    return True


def sensor_detects(unit: dict, target: dict, ring: dict, distance_m: float) -> bool:
    """unit 的这个传感器能否在 distance_m 处发现 target。"""
    kind = ring.get("kind")
    ref = float(ring.get("range_m", 0.0))
    if ref <= 0.0 or distance_m > ref:
        return False
    if not _emcon_allows(unit, kind):
        return False
    if kind == "radar":
        eff = effective_radar_range_m(ref, antenna_height_m(unit),
                                      target_height_m(target))
        return distance_m <= eff
    if kind == "sonar":
        # 声呐传播未建模，先用标称距离
        return True
    if kind == "esm":
        # 被动侦察只能发现正在辐射的目标
        return not bool(target.get("silent", False))
    if kind == "ir":
        # 红外/光电导引头，短程，没有地平线模型
        return True
    # ecm 不探测
    return False


def unit_detects(unit: dict, target: dict, rings, distance_m: float) -> bool:
    return any(sensor_detects(unit, target, r, distance_m) for r in (rings or ()))
