#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""作战域分类：用于武器-目标双向筛选。

域：air / ship / sub / ground。基地统一归 ground。
武器按 kind 分类，并对少量「名称是 ASM、实际用于对地」的弹药做覆盖。
"""
from __future__ import annotations

from sim.base import AIR_CATS, SHIP_CATS

GROUND_CATS = {"sam", "ground_vehicle", "coastal_battery"}
DOMAIN_LABEL = {"air": "对空", "ship": "对舰", "sub": "反潜", "ground": "对地"}

# 反舰弹种里实际承担对地/反辐射任务的型号
_GROUND_ASM_IDS = {"kd_88", "hk_9", "yj_91", "agm_65_maverick", "agm_88_harm"}
_ANTISHIP_BALLISTIC_IDS = {"df_21d", "df_26", "df_26b"}


def target_domain(obj: dict, is_base: bool = False) -> str:
    if is_base:
        return "ground"
    cat = obj.get("category") or ""
    if cat in AIR_CATS:
        return "air"
    if cat == "submarine":
        return "sub"
    if cat in SHIP_CATS:
        return "ship"
    if cat in GROUND_CATS:
        return "ground"
    return ""


def weapon_domains(wid: str, wd: dict) -> set:
    kind = wd.get("kind") or ""
    name = str(wd.get("name") or "")
    wid = str(wid or "")
    if kind in ("aam", "sam", "ciws"):
        return {"air"}
    if kind == "torpedo":
        return {"sub", "ship"}
    if kind == "asroc":
        return {"sub"}
    if kind in ("atgm", "bomb", "rocket"):
        return {"ground"}
    if kind == "cruise_missile":
        return {"ground"}
    if kind in ("srbm", "mrbm", "irbm", "icbm", "slbm"):
        doms = {"ground"}
        if wid in _ANTISHIP_BALLISTIC_IDS:
            doms.add("ship")
        return doms
    if kind == "asm":
        if wid in _GROUND_ASM_IDS or any(
                k in name for k in ("空地", "反辐射", "Maverick", "HARM")):
            return {"ground"}
        return {"ship"}
    if kind == "gun":
        if ("高炮" in name or "高射" in name or "防空" in name
                or wid.startswith("pgz")):
            return {"air"}
        if ("航炮" in name or "机炮" in name or "链炮" in name
                or "机关炮" in name or "autocannon" in name):
            return {"air", "ground"}
        if "舰炮" in name:
            return {"ship", "ground"}
        return {"ground"}
    return set()


def domains_label(doms) -> str:
    if not doms:
        return "通用"
    return "/".join(DOMAIN_LABEL[d] for d in ("air", "ship", "sub", "ground")
                    if d in doms)
