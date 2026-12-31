# -*- coding: utf-8 -*-
"""统一读取顶层 CN/US 数据与 data/russia/ 数据。

主游戏和独立校验都从这里取数，避免两处 glob 规则不一致。
俄罗斯数据仍保留在独立目录，方便维护；本模块只负责装配。
"""

import json
from pathlib import Path

from sim import protection

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RUSSIA = DATA / "russia"


def _load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _many(folder, pattern):
    rows = []
    for path in sorted(folder.glob(pattern)):
        rows.extend(_load(path))
    return rows


def all_sensors():
    return _many(DATA, "sensors*.json") + _many(RUSSIA, "sensors*.json")


def all_weapons():
    return _many(DATA, "weapons*.json") + _many(RUSSIA, "weapons*.json")


def all_units():
    rows = _many(DATA, "units_*.json") + _many(RUSSIA, "units_*.json")
    # 防护属性在读取时按地面/地下规则补齐；不写入原始生成文件。
    return protection.ensure_all(rows)


def all_bases():
    rows = _many(DATA, "bases_*.json") + _many(RUSSIA, "bases_*.json")
    # 基地是地面设施的主要防护对象。
    return protection.ensure_all(rows)


def all_datalinks():
    rows = []
    path = DATA / "datalinks.json"
    if path.exists():
        rows.extend(_load(path))
    rows.extend(_many(RUSSIA, "datalinks_*.json"))
    return rows


def all_stationing():
    rows = []
    path = DATA / "stationing.json"
    if path.exists():
        rows.extend(_load(path))
    rows.extend(_many(RUSSIA, "stationing_*.json"))
    return rows
