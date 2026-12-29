#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""校验 data/russia/ 俄罗斯基础数据包（不接入主游戏）。"""

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "russia"
CONFIDENCE = {"reported", "estimate", "placeholder"}
STATES = {"idle", "move", "deploy", "cruise", "orbit", "auto_engage", "engage",
          "retreat", "rtb", "repair", "disabled", "dead"}
SHIP_CATEGORIES = {"carrier", "cruiser", "destroyer", "frigate", "corvette",
                   "missile_boat", "amphibious", "submarine",
                   "auxiliary_supply", "hospital", "salvage",
                   "submarine_support", "minesweeper", "training"}
AIR_CATEGORIES = {"fighter", "bomber", "aew", "helicopter", "ew", "transport",
                  "tanker", "trainer", "uav"}
BASE_CATS = {"airbase", "naval_base", "ground_base", "radar_site",
             "sam_site", "missile_site", "command_post", "depot"}


def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def validate():
    errors = []
    datalinks = load("datalinks_ru.json")
    sensors = load("sensors_ru.json")
    weapons = load("weapons_ru.json")
    units = load("units_ru.json")
    bases = load("bases_ru.json")
    stationing = load("stationing_ru.json")
    oob = load("oob_ru.json")

    ids = {}
    for tab, rows in (("datalinks", datalinks), ("sensors", sensors),
                      ("weapons", weapons), ("units", units), ("bases", bases),
                      ("oob", oob)):
        for row in rows:
            rid = row.get("id", "")
            if not rid:
                errors.append(f"{tab}: 有条目缺 id")
                continue
            if rid in ids:
                errors.append(f"重复 id: {rid}（{ids[rid]} / {tab}）")
            ids[rid] = tab
            if row.get("confidence") not in CONFIDENCE:
                errors.append(f"{rid}: confidence 非法")
            if not str(row.get("source", "")).strip():
                errors.append(f"{rid}: source 为空")

    for row in datalinks:
        for key in ("id", "name", "range_m", "latency_ms", "share_ratio",
                    "confidence", "source"):
            if key not in row:
                errors.append(f"{row.get('id')}: datalink 缺字段 {key}")
        if float(row.get("range_m", 0)) <= 0:
            errors.append(f"{row.get('id')}: datalink range_m 非法")

    for row in sensors:
        for key in ("id", "name", "kind", "reference_range_m", "scan_period_s",
                    "track_capacity", "confidence", "source"):
            if key not in row:
                errors.append(f"{row.get('id')}: 传感器缺字段 {key}")
        rng = float(row.get("reference_range_m", 0))
        if not (0.0 < rng <= 2_000_000.0):
            errors.append(f"{row.get('id')}: reference_range_m 不合理")
        if row.get("kind") == "radar" and float(row.get("reference_rcs_m2", 0)) <= 0:
            errors.append(f"{row.get('id')}: radar 缺 reference_rcs_m2")
        if row.get("kind") == "sonar" and float(row.get("reference_acoustic_db", 0)) <= 0:
            errors.append(f"{row.get('id')}: sonar 缺 reference_acoustic_db")
        if float(row.get("scan_period_s", 0)) <= 0:
            errors.append(f"{row.get('id')}: scan_period_s 非法")

    for row in weapons:
        for key in ("id", "name", "kind", "range_min_m", "range_max_m", "speed_mps",
                    "warhead_kg", "pk", "confidence", "source"):
            if key not in row:
                errors.append(f"{row.get('id')}: 武器缺字段 {key}")
        lo, hi = float(row.get("range_min_m", 0)), float(row.get("range_max_m", 0))
        if lo <= 0 or hi <= lo:
            errors.append(f"{row.get('id')}: 射程不合法")
        limit = 8000.0 if str(row.get("kind")) in ("slbm", "icbm", "mrbm", "irbm") else 5000.0
        if not (0 < float(row.get("speed_mps", 0)) <= limit):
            errors.append(f"{row.get('id')}: speed_mps 非法")
        if not (0 < float(row.get("pk", 0)) <= 1):
            errors.append(f"{row.get('id')}: pk 非法")

    sensor_ids = {row["id"] for row in sensors}
    weapon_ids = {row["id"] for row in weapons}
    datalink_ids = {row["id"] for row in datalinks}

    for row in units:
        uid = row.get("id", "?")
        if row.get("nation") != "RU":
            errors.append(f"{uid}: nation 必须为 RU")
        cat = row.get("category")
        if cat in SHIP_CATEGORIES:
            if "dimensions_m" not in row:
                errors.append(f"{uid}: 缺 dimensions_m")
            if float(row.get("displacement_kg", 0)) <= 0:
                errors.append(f"{uid}: displacement_kg 必须为正")
        elif cat in AIR_CATEGORIES:
            if "dimensions_m" not in row or "mass_kg" not in row:
                errors.append(f"{uid}: 飞机类缺 dimensions_m/mass_kg")
        elif cat == "coastal_battery":
            if not row.get("weapons"):
                errors.append(f"{uid}: 岸防单位必须有 weapons")
        elif cat == "sam":
            for key in ("performance", "sensors", "weapons"):
                if key not in row:
                    errors.append(f"{uid}: SAM 缺字段 {key}")
        elif cat == "ground_vehicle":
            if "dimensions_m" not in row or "mass_kg" not in row:
                errors.append(f"{uid}: 地面车辆缺 dimensions_m/mass_kg")
        else:
            errors.append(f"{uid}: 未知类别 {cat}")
        for mount in row.get("sensors", []):
            if mount.get("sensor") not in sensor_ids:
                errors.append(f"{uid}: 传感器 {mount.get('sensor')} 不存在")
        for mount in row.get("weapons", []):
            if mount.get("weapon") not in weapon_ids:
                errors.append(f"{uid}: 武器 {mount.get('weapon')} 不存在")
        if row.get("state") not in STATES:
            errors.append(f"{uid}: state 非法 ({row.get('state')})")
        if not isinstance(row.get("silent"), bool):
            errors.append(f"{uid}: silent 必须是 bool")
        if row.get("script") is not None and not isinstance(row.get("script"), dict):
            errors.append(f"{uid}: script 必须是 null 或对象")
        if "datalink" not in row:
            errors.append(f"{uid}: 缺 datalink 字段")
        elif row["datalink"] is not None and row["datalink"] not in datalink_ids:
            errors.append(f"{uid}: datalink 引用不存在 {row['datalink']}")

    bounds = json.loads((ROOT / "data" / "maps" / "global.json").read_text(
        encoding="utf-8")).get("bounds")
    for row in bases:
        bid = row.get("id", "?")
        if row.get("nation") != "RU":
            errors.append(f"{bid}: nation 必须为 RU")
        for key in ("id", "name", "category", "nation", "lat", "lon", "state",
                    "silent", "datalink", "sensors", "weapons", "capacity",
                    "confidence", "source"):
            if key not in row:
                errors.append(f"{bid}: 基地缺字段 {key}")
        if row.get("category") not in BASE_CATS:
            errors.append(f"{bid}: 未知基地类别")
        lat, lon = float(row.get("lat", 0)), float(row.get("lon", 0))
        if bounds and not (bounds["south"] <= lat <= bounds["north"]
                           and bounds["west"] <= lon <= bounds["east"]):
            errors.append(f"{bid}: 坐标超出地图范围 ({lat}, {lon})")
        for mount in row.get("sensors", []):
            if mount.get("sensor") not in sensor_ids:
                errors.append(f"{bid}: 传感器 {mount.get('sensor')} 不存在")
        for mount in row.get("weapons", []):
            if mount.get("weapon") not in weapon_ids:
                errors.append(f"{bid}: 武器 {mount.get('weapon')} 不存在")
        if row.get("datalink") is not None and row["datalink"] not in datalink_ids:
            errors.append(f"{bid}: datalink 引用不存在 {row['datalink']}")
        if not isinstance(row.get("capacity", {}), dict):
            errors.append(f"{bid}: capacity 必须是对象")
        if row.get("state") not in STATES:
            errors.append(f"{bid}: state 非法")

    unit_ids = {row["id"] for row in units}
    base_ids = {row["id"] for row in bases}
    seen = set()
    for row in stationing:
        uid, bid = row.get("unit"), row.get("base")
        if uid not in unit_ids:
            errors.append(f"stationing: 未知单位 {uid}")
        if bid not in base_ids:
            errors.append(f"stationing: 未知基地 {bid}")
        if uid in seen:
            errors.append(f"stationing: 单位重复分配 {uid}")
        seen.add(uid)
        if not isinstance(row.get("count"), int) or row.get("count", 0) <= 0:
            errors.append(f"stationing: count 非法 {uid}")
    missing = unit_ids - seen
    if missing:
        errors.append(f"stationing: {len(missing)} 个单位未分配（如 {sorted(missing)[:3]}）")

    for row in oob:
        oid = row.get("id", "?")
        for key in ("id", "formation", "name", "echelon", "service", "base",
                    "subordinate_units", "equipment_templates", "confidence",
                    "source"):
            if key not in row:
                errors.append(f"{oid}: OOB 缺字段 {key}")
        if row.get("base") is not None and row.get("base") not in base_ids:
            errors.append(f"{oid}: OOB 未知基地 {row.get('base')}")
        for template in row.get("equipment_templates", []):
            if template not in unit_ids:
                errors.append(f"{oid}: OOB 未知单位模板 {template}")

    print(f"datalinks {len(datalinks):3d}")
    print(f"weapons   {len(weapons):3d}")
    print(f"sensors   {len(sensors):3d}")
    print(f"units     {len(units):3d}")
    print(f"bases     {len(bases):3d}")
    print(f"stationing {len(stationing):3d}")
    print(f"oob       {len(oob):3d}")
    if errors:
        print("\n校验失败：")
        for error in errors[:80]:
            print(" -", error)
        if len(errors) > 80:
            print(f" ... 另有 {len(errors) - 80} 项")
        return False
    print("\n俄罗斯数据包校验通过")
    return True


if __name__ == "__main__":
    sys.exit(0 if validate() else 1)
