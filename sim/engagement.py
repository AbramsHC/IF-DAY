#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""自动交战的规则判定。

这里只放不依赖 Qt 的纯逻辑：
- 目标分类（敌/友/不明）；
- ROE / WCS / 武器域判定；
- 武器射程、目标高度、发射高度筛选；
- 低燃油 / 重损撤收条件。

CMO 的自动交战不是“看到敌人就打”：ROE、WCS、WRA、EMCON 会共同约束它。
IF DAY 2.1.8 先实现其中最关键、最容易被玩家感知的部分：
ROE、四域 WCS、武器-目标域匹配、低油/重损撤收。WRA 留到下一阶段。
"""
from __future__ import annotations

import json
import pathlib

from sim import domains

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

# 自动撤收阈值。P0 先使用固定值；未来可放回 Doctrine，让玩家修改。
AUTO_RTB_FUEL_BELOW = 0.20
AUTO_RTB_DAMAGE_AT_OR_ABOVE = 0.75

_WCS_BY_DOMAIN = {"air": "air", "ship": "surface", "sub": "sub", "ground": "land"}
_WEAPON_CATALOG = None


def weapon_catalog():
    """读取并缓存 weapons*.json。"""
    global _WEAPON_CATALOG
    if _WEAPON_CATALOG is None:
        out = {}
        for p in sorted(DATA.glob("weapons*.json")):
            for w in json.loads(p.read_text(encoding="utf-8")):
                out[w["id"]] = w
        _WEAPON_CATALOG = out
    return _WEAPON_CATALOG


def contact_classification(contact):
    """返回 hostile / friendly / unknown。

    `_contacts_for` 会直接写 classification；测试和旧数据可能只有 hostile 布尔值。
    只有明确不是 hostile 的旧接触，按 friendly 处理，避免把没有分类信息的对象
    当成“不明目标”而意外自动开火。
    """
    cls = str((contact or {}).get("classification") or "").lower()
    if cls in ("hostile", "friendly", "unknown"):
        return cls
    return "hostile" if (contact or {}).get("hostile") else "friendly"


def target_priority_rank(contact):
    """自动攻击的粗优先级：先打明确敌对，再打不明目标。"""
    return 0 if contact_classification(contact) == "hostile" else 1


def wcs_for_contact(unit, contact):
    """取目标域对应的 WCS 值；没有域信息时返回 free。"""
    domain = domains.target_domain(
        contact or {}, is_base=bool((contact or {}).get("is_base")))
    key = _WCS_BY_DOMAIN.get(domain)
    if key is None:
        return "free"
    wcs = (unit or {}).get("wcs") or {}
    return str(wcs.get(key, "free") or "free")


def engage_allowed(unit, contact):
    """自动交战是否允许对当前接触开火。

    语义：
    - hold 的 ROE 或对应域 WCS：禁止。
    - friendly：永不自动攻击。
    - known hostile：ROE 和 WCS 均不能是 hold。
    - unknown：只有 ROE 与目标域 WCS 都是 free 时才可自动攻击；
      tight 要求先确认敌对，避免“严格”状态下自动打不明目标。
    """
    if unit is None or contact is None:
        return False
    if contact.get("dead") or contact.get("is_base"):
        return False
    cls = contact_classification(contact)
    if cls == "friendly":
        return False
    roe = str(unit.get("roe", "free") or "free")
    if roe == "hold":
        return False
    wcs = wcs_for_contact(unit, contact)
    if wcs == "hold":
        return False
    if cls == "unknown":
        return roe == "free" and wcs == "free"
    return roe in ("free", "tight") and wcs in ("free", "tight")


def _altitude_or_depth(contact):
    return contact.get("alt_m")


def weapon_can_engage(unit, contact, distance_m, wid, wd):
    """一件武器能否对当前接触开火。不负责弹量/冷却/批次检查。"""
    if unit is None or contact is None or not wd:
        return False
    domain = domains.target_domain(
        contact, is_base=bool(contact.get("is_base")))
    if not domain:
        return False
    if domain not in domains.weapon_domains(wid, wd):
        return False
    distance = float(distance_m or 0.0)
    rmin = float(wd.get("range_min_m", 0.0) or 0.0)
    rmax = float(wd.get("range_max_m", 0.0) or 0.0)
    if distance < rmin or distance > rmax:
        return False

    target_alt = _altitude_or_depth(contact)
    if target_alt is not None:
        lo = wd.get("target_alt_min_m")
        hi = wd.get("target_alt_max_m")
        if lo is not None and float(target_alt) < float(lo):
            return False
        if hi is not None and float(target_alt) > float(hi):
            return False

    target_speed = contact.get("speed_mps")
    smax = wd.get("target_speed_max_mps")
    if target_speed is not None and smax is not None:
        if float(target_speed) > float(smax):
            return False

    launch_alt = unit.get("alt_m")
    if launch_alt is not None:
        lo = wd.get("launch_alt_min_m")
        hi = wd.get("launch_alt_max_m")
        if lo is not None and float(launch_alt) < float(lo):
            return False
        if hi is not None and float(launch_alt) > float(hi):
            return False
    return True


def weapon_options(unit, contact, distance_m):
    """返回当前单位所有可用的武器选项，按射程/PK 从高到低。"""
    catalog = weapon_catalog()
    options = []
    for w in (unit or {}).get("weapons", []):
        wid = w.get("weapon")
        try:
            count = int(w.get("count", 0) or 0)
        except (TypeError, ValueError):
            count = 0
        if not wid or count <= 0:
            continue
        wd = catalog.get(wid)
        if not wd or not weapon_can_engage(unit, contact, distance_m, wid, wd):
            continue
        options.append((wid, wd))
    options.sort(
        key=lambda item: (
            float(item[1].get("range_max_m", 0.0) or 0.0),
            float(item[1].get("pk", 0.0) or 0.0),
        ),
        reverse=True,
    )
    return options


def choose_weapon(unit, contact, distance_m):
    """选择自动交战武器；没有合适武器时返回 None，不再跨域兜底。"""
    options = weapon_options(unit, contact, distance_m)
    return options[0] if options else None


def ammo_exhausted(unit):
    """单位是否所有挂载武器都已打空。"""
    weapons = (unit or {}).get("weapons") or []
    if not weapons:
        return False
    for w in weapons:
        try:
            if int(w.get("count", 0) or 0) > 0:
                return False
        except (TypeError, ValueError):
            continue
    return True


def withdraw_reason(unit):
    """返回自动返航原因：low_fuel / heavy_damage / None。

    是否具备母基地、是否有脚本、是否已返航，由主窗口决定。
    """
    if not unit:
        return None
    fuel = unit.get("fuel")
    if fuel is not None:
        try:
            if float(fuel) <= AUTO_RTB_FUEL_BELOW:
                return "low_fuel"
        except (TypeError, ValueError):
            pass
    damage = unit.get("damage")
    try:
        damage_value = float(damage or 0.0)
    except (TypeError, ValueError):
        damage_value = 0.0
    systems = unit.get("systems")
    if systems is not None:
        try:
            damage_value = max(damage_value, 1.0 - float(systems))
        except (TypeError, ValueError):
            pass
    if damage_value >= AUTO_RTB_DAMAGE_AT_OR_ABOVE:
        return "heavy_damage"
    return None
