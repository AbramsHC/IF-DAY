#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""单位行动状态（给自动化脚本用）。

状态是有向图，只能沿允许的边切换；静默（silent）是独立开关，不占状态。

和脚本对应的状态：
  cruise 巡航 / orbit 绕飞 / auto_engage 自动交战 / rtb 返航 ...
"""

from __future__ import annotations

STATE_LABELS = {
    "idle": "待机",
    "move": "机动",
    "deploy": "展开/部署",
    "cruise": "巡航",
    "orbit": "绕飞",
    "auto_engage": "自动交战",
    "engage": "交战",
    "retreat": "撤离",
    "rtb": "返航",
    "repair": "补给/维修",
    "disabled": "失能",
    "dead": "被击毁",
}

TRANSITIONS = {
    "idle": {"move", "deploy", "cruise", "orbit", "auto_engage", "engage", "retreat", "repair"},
    "move": {"idle", "deploy", "cruise", "orbit", "auto_engage", "engage", "retreat"},
    "deploy": {"idle", "engage", "retreat", "repair"},
    "cruise": {"idle", "orbit", "auto_engage", "engage", "retreat", "rtb"},
    "orbit": {"idle", "cruise", "auto_engage", "engage", "retreat", "rtb"},
    "auto_engage": {"idle", "cruise", "orbit", "engage", "retreat", "rtb"},
    "engage": {"idle", "cruise", "orbit", "auto_engage", "retreat", "rtb"},
    "retreat": {"idle", "cruise", "rtb"},
    "rtb": {"idle", "cruise", "orbit", "repair"},
    "repair": {"idle"},
    "disabled": set(),
    "dead": set(),
}


def get_state(unit: dict) -> str:
    return str(unit.get("state", "idle"))


def can_transition(unit: dict, new_state: str) -> bool:
    if new_state not in STATE_LABELS:
        return False
    return new_state in TRANSITIONS.get(get_state(unit), set())


def set_state(unit: dict, new_state: str) -> None:
    if new_state not in STATE_LABELS:
        raise ValueError(f"未知状态: {new_state}")
    if not can_transition(unit, new_state):
        raise ValueError(f"{unit.get('id')}: {get_state(unit)} -> {new_state} 不允许")
    unit["state"] = new_state


def force_state(unit: dict, new_state: str) -> None:
    """脚本需要直接硬切时用（例如被击毁），跳过状态图检查。"""
    if new_state not in STATE_LABELS:
        raise ValueError(f"未知状态: {new_state}")
    unit["state"] = new_state


def main():
    u = {"id": "j16", "state": "idle"}
    for s in ("cruise", "orbit", "auto_engage"):
        set_state(u, s)
        print(f"j16 -> {s} ({STATE_LABELS[s]})")
    try:
        set_state(u, "repair")
    except ValueError as e:
        print("拒绝:", e)
    force_state(u, "dead")
    print("强制切换 -> dead")


if __name__ == "__main__":
    main()
