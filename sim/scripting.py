#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""载具控制脚本：条件规则。

当前采用轻量、可存档的条件→动作规则，不执行任意代码。

一条规则：

    {
      "name": "低燃油返航",
      "enabled": True,
      "once": True,
      "when": {"fuel_below_pct": 20},
      "action": {"type": "rtb"},
      "fired": False,
      "active": False
    }

条件全部满足才触发；条件为空时不触发。动作由主窗口执行，因为需要基地、
项目符号和地图等运行时数据。
"""
from __future__ import annotations

CONDITION_FIELDS = (
    "fuel_below_pct",
    "ammo_below_pct",
    "damage_above_pct",
    "under_attack",
    "contact_within_km",
    "time_after_min",
)
ACTION_LABELS = {
    "rtb": "自动返航",
    "hold": "原地待命",
    "auto_engage": "自动交战",
    "patrol": "当前点巡逻",
    "emcon": "设置 EMCON",
}


def _number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def conditions_match(when, context):
    """规则条件是否全部满足。when 为空或没有有效条件时返回 False。"""
    if not isinstance(when, dict) or not when:
        return False
    context = context or {}
    matched_any = False

    if "fuel_below_pct" in when:
        matched_any = True
        threshold = _number(when.get("fuel_below_pct"))
        value = _number(context.get("fuel_pct"))
        if threshold is None or value is None or value > threshold:
            return False
    if "ammo_below_pct" in when:
        matched_any = True
        threshold = _number(when.get("ammo_below_pct"))
        value = _number(context.get("ammo_pct"))
        if threshold is None or value is None or value > threshold:
            return False
    if "damage_above_pct" in when:
        matched_any = True
        threshold = _number(when.get("damage_above_pct"))
        value = _number(context.get("damage_pct"))
        if threshold is None or value is None or value < threshold:
            return False
    if "under_attack" in when:
        matched_any = True
        if bool(when.get("under_attack")) and not bool(
                context.get("under_attack")):
            return False
    if "contact_within_km" in when:
        matched_any = True
        threshold = _number(when.get("contact_within_km"))
        value = _number(context.get("hostile_contact_km"))
        if threshold is None or value is None or value > threshold:
            return False
    if "time_after_min" in when:
        matched_any = True
        threshold = _number(when.get("time_after_min"))
        seconds = _number(context.get("sim_seconds"))
        if threshold is None or seconds is None or seconds < threshold * 60.0:
            return False
    return matched_any


def condition_summary(when):
    when = when if isinstance(when, dict) else {}
    parts = []
    if "fuel_below_pct" in when:
        parts.append(f"燃油≤{_number(when.get('fuel_below_pct')) or 0:g}%")
    if "ammo_below_pct" in when:
        parts.append(f"弹药≤{_number(when.get('ammo_below_pct')) or 0:g}%")
    if "damage_above_pct" in when:
        parts.append(f"损伤≥{_number(when.get('damage_above_pct')) or 0:g}%")
    if when.get("under_attack"):
        parts.append("受到攻击")
    if "contact_within_km" in when:
        parts.append(
            f"发现敌对≤{_number(when.get('contact_within_km')) or 0:g}km")
    if "time_after_min" in when:
        parts.append(f"时间≥{_number(when.get('time_after_min')) or 0:g}分")
    return " 且 ".join(parts) if parts else "无条件"


def action_summary(action):
    action = action if isinstance(action, dict) else {}
    typ = action.get("type", "")
    label = ACTION_LABELS.get(typ, typ or "—")
    if typ == "patrol":
        try:
            radius = float(action.get("radius_km", 30.0))
        except (TypeError, ValueError):
            radius = 30.0
        return f"{label} {radius:g}km"
    if typ == "emcon":
        def txt(value, on="主动", off="被动"):
            return on if value == "active" else off
        return (f"{label} 雷达{txt(action.get('radar'))}/"
                f"声呐{txt(action.get('sonar'))}/"
                f"OECM{txt(action.get('oecm'), '开机', '关机')}")
    return label


def rule_summary(rule):
    rule = rule if isinstance(rule, dict) else {}
    name = str(rule.get("name") or "未命名规则")
    when = condition_summary(rule.get("when"))
    act = action_summary(rule.get("action"))
    state = "启用" if rule.get("enabled", True) else "停用"
    once = "一次" if rule.get("once", True) else "重复"
    return f"{name} · {when} → {act} · {state}/{once}"
