#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""校验数据：传感器 / 武器 / 单位。单位按类别检查必填字段。"""

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

SENSOR_REQUIRED = ["id", "name", "kind", "reference_range_m", "scan_period_s",
                   "track_capacity", "confidence", "source"]
WEAPON_REQUIRED = ["id", "name", "kind", "range_min_m", "range_max_m", "speed_mps",
                   "warhead_kg", "pk", "confidence", "source"]
CONFIDENCE = {"reported", "estimate", "placeholder"}

SHIP_CATEGORIES = {"carrier", "cruiser", "destroyer", "frigate", "corvette",
                   "missile_boat", "amphibious", "submarine",
                   "auxiliary_supply", "hospital", "salvage",
                   "submarine_support", "minesweeper", "training"}
AIR_CATEGORIES = {"fighter", "bomber", "aew", "helicopter", "ew", "transport",
                  "tanker", "trainer", "uav"}


def load_many(pattern):
    rows = []
    for p in sorted(DATA.glob(pattern)):
        rows.extend(json.loads(p.read_text(encoding="utf-8")))
    return rows


def find_node(tree, segs):
    """逐层匹配；节点名里可能自带 "/"，所以按最长候选贪心合并。"""
    nodes = tree
    i = 0
    while i < len(segs):
        matched = False
        for j in range(len(segs), i, -1):
            name = "/".join(segs[i:j])
            nxt = next((n for n in nodes if n["name"] == name), None)
            if nxt is not None:
                nodes = nxt["children"]
                i = j
                matched = True
                break
        if not matched:
            return None
    return True


def main():
    errors = []
    sensors = load_many("sensors*.json")
    weapons = load_many("weapons*.json")
    units = load_many("units_*.json")
    bases = load_many("bases_*.json")
    datalinks = json.loads((DATA / "datalinks.json").read_text(encoding="utf-8")) if (DATA / "datalinks.json").exists() else []

    ids = {}
    for tab, rows in (("sensors", sensors), ("weapons", weapons), ("units", units), ("bases", bases)):
        for r in rows:
            rid = r.get("id", "")
            if not rid:
                errors.append(f"{tab}: 有条目缺 id")
                continue
            if rid in ids:
                errors.append(f"重复 id: {rid}（{ids[rid]} / {tab}）")
            ids[rid] = tab
            if r.get("confidence") not in CONFIDENCE:
                errors.append(f"{rid}: confidence 非法")
            if not str(r.get("source", "")).strip():
                errors.append(f"{rid}: source 为空")

    for s in sensors:
        for k in SENSOR_REQUIRED:
            if k not in s:
                errors.append(f"{s.get('id')}: 缺字段 {k}")
        kind = s.get("kind")
        rng = float(s.get("reference_range_m", 0))
        if not (0.0 < rng <= 2_000_000.0):
            errors.append(f"{s['id']}: reference_range_m 不合理")
        if kind == "radar" and float(s.get("reference_rcs_m2", 0)) <= 0:
            errors.append(f"{s['id']}: radar 缺 reference_rcs_m2")
        if kind == "sonar" and float(s.get("reference_acoustic_db", 0)) <= 0:
            errors.append(f"{s['id']}: sonar 缺 reference_acoustic_db")
        if float(s.get("scan_period_s", 0)) <= 0:
            errors.append(f"{s['id']}: scan_period_s 非法")

    for w in weapons:
        for k in WEAPON_REQUIRED:
            if k not in w:
                errors.append(f"{w.get('id')}: 缺字段 {k}")
        lo, hi = float(w.get("range_min_m", 0)), float(w.get("range_max_m", 0))
        if lo <= 0 or hi <= lo:
            errors.append(f"{w.get('id')}: 射程不合法")
        # 弹道导弹末端速度可达 7 km/s，放宽上限
        limit = 8000.0 if str(w.get("kind")) in ("slbm", "icbm", "mrbm", "irbm") else 5000.0
        if not (0 < float(w.get("speed_mps", 0)) <= limit):
            errors.append(f"{w.get('id')}: speed_mps 非法")
        if not (0 < float(w.get("pk", 0)) <= 1):
            errors.append(f"{w.get('id')}: pk 非法")

    sent = {r["id"] for r in sensors}
    wid = {r["id"] for r in weapons}
    roster = json.loads((DATA / "roster.json").read_text(encoding="utf-8"))

    for u in units:
        uid = u.get("id", "?")
        cat = u.get("category")
        for s in u.get("sensors", []):
            if s.get("sensor") not in sent:
                errors.append(f"{uid}: 传感器 {s.get('sensor')} 不存在")
        for w in u.get("weapons", []):
            if w.get("weapon") not in wid:
                errors.append(f"{uid}: 武器 {w.get('weapon')} 不存在")
        if cat in SHIP_CATEGORIES:
            if "dimensions_m" not in u:
                errors.append(f"{uid}: 缺 dimensions_m")
            if float(u.get("displacement_kg", 0)) <= 0:
                errors.append(f"{uid}: displacement_kg 必须为正")
        elif cat in AIR_CATEGORIES:
            if "dimensions_m" not in u or "mass_kg" not in u:
                errors.append(f"{uid}: 飞机类缺 dimensions_m/mass_kg")
        elif cat == "coastal_battery":
            if not u.get("weapons"):
                errors.append(f"{uid}: 岸防单位必须有 weapons")
        elif cat == "sam":
            for k in ("performance", "sensors", "weapons"):
                if k not in u:
                    errors.append(f"{uid}: SAM 缺字段 {k}")
        elif cat == "ground_vehicle":
            if "dimensions_m" not in u or "mass_kg" not in u:
                errors.append(f"{uid}: 地面车辆缺 dimensions_m/mass_kg")
        else:
            errors.append(f"{uid}: 未知类别 {cat}")
        if u.get("state") not in {"idle","move","deploy","cruise","orbit","auto_engage","engage","retreat","rtb","repair","disabled","dead"}:
            errors.append(f"{uid}: state 非法 ({u.get('state')})")
        if u.get("script") is not None and not isinstance(u["script"], dict):
            errors.append(f"{uid}: script 必须是 null 或对象")
        if "silent" not in u or not isinstance(u["silent"], bool):
            errors.append(f"{uid}: silent 必须是 bool")
        if "datalink" not in u:
            errors.append(f"{uid}: 缺 datalink 字段")
        elif u["datalink"] is not None and u["datalink"] not in {d["id"] for d in datalinks}:
            errors.append(f"{uid}: datalink 引用不存在 {u['datalink']}")
        rp = u.get("roster_path")
        if rp and find_node(roster, rp.split("/")) is None:
            errors.append(f"{uid}: roster_path 在 roster.json 中找不到: {rp}")

    # ---- 基地
    dl_ids = {d["id"] for d in datalinks}
    mapf = DATA / "maps" / "first_island_chain.json"
    bounds = json.loads(mapf.read_text(encoding="utf-8")).get("bounds") if mapf.exists() else None
    BASE_CATS = {"airbase", "naval_base", "ground_base", "radar_site",
                 "sam_site", "missile_site", "command_post", "depot"}
    for b in bases:
        bid = b.get("id", "?")
        for k in ("id", "name", "category", "nation", "lat", "lon", "state", "silent",
                  "datalink", "sensors", "weapons", "capacity", "confidence", "source"):
            if k not in b:
                errors.append(f"{bid}: 基地缺字段 {k}")
        if b.get("category") not in BASE_CATS:
            errors.append(f"{bid}: 未知基地类别 {b.get('category')}")
        lat, lon = float(b.get("lat", 0)), float(b.get("lon", 0))
        if bounds and not (bounds["south"] <= lat <= bounds["north"]
                           and bounds["west"] <= lon <= bounds["east"]):
            errors.append(f"{bid}: 坐标超出地图范围 ({lat}, {lon})")
        for s in b.get("sensors", []):
            if s.get("sensor") not in sent:
                errors.append(f"{bid}: 传感器 {s.get('sensor')} 不存在")
        for w in b.get("weapons", []):
            if w.get("weapon") not in wid:
                errors.append(f"{bid}: 武器 {w.get('weapon')} 不存在")
        if b.get("datalink") is not None and b["datalink"] not in dl_ids:
            errors.append(f"{bid}: datalink 不存在 {b['datalink']}")
        if not isinstance(b.get("capacity", {}), dict):
            errors.append(f"{bid}: capacity 必须是对象")
        if b.get("state") not in {"idle", "move", "deploy", "cruise", "orbit",
                                  "auto_engage", "engage", "retreat", "rtb", "repair",
                                  "disabled", "dead"}:
            errors.append(f"{bid}: state 非法 ({b.get('state')})")

    stationing_count = 0
    stationing_path = DATA / "stationing.json"
    if stationing_path.exists():
        stationing = json.loads(stationing_path.read_text(encoding="utf-8"))
        stationing_count = len(stationing)
        unit_ids = {u["id"] for u in units}
        base_ids = {b["id"] for b in bases}
        seen = {}
        for rec in stationing:
            uid = rec.get("unit")
            bid = rec.get("base")
            if uid not in unit_ids:
                errors.append(f"stationing: 未知单位 {uid}")
            if bid not in base_ids:
                errors.append(f"stationing: 未知基地 {bid}")
            if uid in seen:
                errors.append(f"stationing: 单位重复分配 {uid}")
            seen[uid] = bid
            cnt = rec.get("count")
            if cnt is not None and not isinstance(cnt, int):
                errors.append(f"stationing: count 非法 {uid}")
        missing = unit_ids - set(seen)
        if missing:
            errors.append(f"stationing: {len(missing)} 个单位未分配"
                          f"（如 {sorted(missing)[:3]}）")
        extra = set(seen) - unit_ids
        if extra:
            errors.append(f"stationing: {len(extra)} 个多余单位引用")

    print(f"sensors   {len(sensors):3d}")
    print(f"weapons   {len(weapons):3d}")
    print(f"units     {len(units):3d}")
    print(f"bases     {len(bases):3d}")
    print(f"datalinks {len(datalinks):3d}")
    if stationing_count:
        print(f"stationing {stationing_count:3d}")
    if errors:
        print(f"\n{len(errors)} 个问题:")
        for e in errors:
            print("  -", e)
        return 1
    print("\n全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
