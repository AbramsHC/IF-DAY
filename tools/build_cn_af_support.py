#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 PLA 空军 保障装备 / 电子信息装备 的单位（公开资料量级估计）。

输出：
    data/sensors_cn_af_support.json
    data/units_cn_af_support.json
"""

import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

SRC_SENSOR = "公开资料量级估计：性能取公开报道中数量级"
SRC_SUPPORT = "公开资料：编制/装备数量级；具体型号与性能未公开，条目为站点/分队占位"


def radar(sid, name, rng, roles, band, rcs=5.0, scan=2.0, tracks=100, notes=""):
    return {"id": sid, "name": name, "kind": "radar", "roles": roles, "band": band,
            "reference_rcs_m2": rcs, "reference_range_m": float(rng),
            "scan_period_s": float(scan), "track_capacity": tracks,
            "min_range_m": 1000.0, "confidence": "estimate",
            "source": SRC_SENSOR, "notes": notes}


def esm(sid, name, rng, notes=""):
    return {"id": sid, "name": name, "kind": "esm", "roles": ["esm"],
            "reference_range_m": float(rng), "scan_period_s": 2.0,
            "track_capacity": 100, "confidence": "estimate",
            "source": SRC_SENSOR, "notes": notes}


def ecm(sid, name, rng, notes=""):
    return {"id": sid, "name": name, "kind": "ecm", "roles": ["ecm"],
            "reference_range_m": float(rng), "scan_period_s": 2.0,
            "track_capacity": 1, "confidence": "estimate",
            "source": SRC_SENSOR, "notes": notes}


SENSORS = [
    radar("weather_radar", "气象雷达", 250000, ["air_search"], "X", 5.0, 5.0, 100,
          "气象探测用；战术探测意义有限"),
    esm("ground_ew_esm", "地面电子侦察/测向", 300000,
        "对辐射源被动侦收，测向精度受基线影响"),
    ecm("ground_ew_ecm", "地面电子干扰", 80000),
]


def _roster():
    tree = json.loads((DATA / "roster.json").read_text(encoding="utf-8"))
    cn = next(n for n in tree if n["name"] == "CN")
    return next(n for n in cn["children"] if n["name"] == "PLA Air Force")


AF = _roster()


def _path(leaf_key):
    def walk(node, path):
        if not node["children"]:
            yield path + [node["name"]]
            return
        for c in node["children"]:
            yield from walk(c, path + [node["name"]])

    cands = list(walk(AF, []))
    for p in cands:
        if p[-1] == leaf_key:
            return "/".join(["CN"] + p)
    for p in cands:
        if leaf_key in p[-1]:
            return "/".join(["CN"] + p)
    raise KeyError(leaf_key)


def ground(uid, leaf, name, L, W, H, mass, vmax_kmh, range_km, sensors=(),
           crew=0, notes="", datalink="cn_ground_dl"):
    return {
        "id": uid, "name": name, "roster_path": _path(leaf), "category": "ground_vehicle",
        "dimensions_m": {"length": float(L), "width": float(W), "height": float(H)},
        "mass_kg": float(mass),
        "performance": {"max_speed_kmh": float(vmax_kmh), "range_km": float(range_km)},
        "sensors": [{"sensor": s, "count": n} for s, n in sensors],
        "weapons": [], "crew": crew, "confidence": "estimate",
        "source": SRC_SUPPORT, "notes": notes, "datalink": datalink,
        "silent": False, "state": "idle", "script": None, "nation": "CN",
    }


def helo(uid, leaf, name, L, span, empty, mtow, vmax, ceil, cr, ferry, rcs,
         sensors, weapons, crew, notes=""):
    return {
        "id": uid, "name": name, "roster_path": _path(leaf), "category": "helicopter",
        "dimensions_m": {"length": float(L), "wingspan": float(span)},
        "mass_kg": {"empty": float(empty), "max_takeoff": float(mtow)},
        "performance": {"max_speed_mach": 0.0, "max_speed_mps": float(vmax),
                        "ceiling_m": float(ceil), "combat_radius_m": float(cr),
                        "ferry_range_m": float(ferry)},
        "signatures": {"rcs_m2": rcs},
        "sensors": [{"sensor": s, "count": n} for s, n in sensors],
        "weapons": [{"weapon": w, "count": n} for w, n in weapons],
        "crew": crew, "confidence": "estimate", "source": SRC_SUPPORT,
        "notes": notes, "datalink": "cn_helo_dl", "silent": False,
        "state": "idle", "script": None, "nation": "CN",
    }


UNITS = [
    # ---- 保障装备
    ground("af_runway_repair", "跑道抢修", "跑道抢修分队", 8.0, 3.0, 2.8, 20000,
           60, 500, crew=8, notes="机场工程 / 跑道抢修（分队占位）"),
    ground("af_airfield_service", "场务保障", "场务保障分队", 6.0, 2.5, 2.5, 15000,
           60, 400, crew=6, notes="场务保障（分队占位）"),
    ground("af_aviation_supply", "航材储供", "航材储供分队", 8.0, 3.0, 2.8, 25000,
           60, 500, crew=6, notes="航材保障（分队占位）"),
    ground("af_engine_repair", "发动机修理", "发动机修理分队", 8.0, 3.0, 2.8,
           25000, 60, 500, crew=8, notes="航材保障（分队占位）"),
    ground("af_radar_fixed", "固定阵地", "雷达阵地（固定）", 20.0, 20.0, 15.0,
           50000, 0, 0, sensors=[("ground_ylc8b", 1), ("ground_jy27a", 1)],
           crew=20, notes="固定雷达阵地（站点占位）"),
    ground("af_radar_mobile", "机动阵地", "雷达阵地（机动）", 12.0, 3.0, 4.0,
           20000, 50, 400, sensors=[("ground_ylc2v", 1), ("ground_ew_esm", 1)],
           crew=15, notes="机动雷达阵地（站点占位）"),
    ground("af_weather_radar", "气象雷达", "气象雷达站", 10.0, 5.0, 5.0, 10000,
           0, 0, sensors=[("weather_radar", 1)], crew=6,
           notes="气象保障（站点占位）"),
    ground("af_weather_sat", "气象卫星接收", "气象卫星接收站", 6.0, 4.0, 3.0,
           5000, 0, 0, crew=6, datalink="cn_sat_dl",
           notes="气象保障（站点占位）"),
    helo("af_sar_helo", "搜救直升机", "搜救直升机", 23.0, 18.9, 7000, 13000, 90,
         6000, 400000, 1000000, 8.0, [("helo_radar", 1)], [], 4,
         notes="搜索救援（占位，按直-8 量级）"),
    ground("af_para_rescue", "伞降救援", "伞降救援分队", 1.5, 1.0, 1.0, 300,
           5, 10, crew=6, notes="搜索救援（分队占位）"),
    # ---- 电子信息装备
    ground("af_ylc8b", "YLC-8B(反隐身)", "YLC-8B 反隐身雷达", 12.0, 3.0, 4.0,
           20000, 50, 400, sensors=[("ground_ylc8b", 1)], crew=10,
           notes="地面雷达网（机动式）"),
    ground("af_jy27a", "JY-27A(米波)", "JY-27A 米波雷达", 12.0, 3.0, 4.0, 20000,
           50, 400, sensors=[("ground_jy27a", 1)], crew=10,
           notes="地面雷达网（机动式）"),
    ground("af_ylc2v", "YLC-2V(机动)", "YLC-2V 机动雷达", 10.0, 2.8, 3.5, 15000,
           50, 400, sensors=[("ground_ylc2v", 1)], crew=8,
           notes="地面雷达网（机动式）"),
    ground("af_command_post", "空军指挥所系统", "空军指挥所系统", 10.0, 5.0, 4.0,
           20000, 0, 0, crew=20, datalink="cn_afl_dl",
           notes="指挥自动化系统（站点占位）"),
    ground("af_satcom", "卫星通信", "卫星通信车/站", 8.0, 3.0, 3.5, 15000, 40, 400,
           crew=6, datalink="cn_sat_dl", notes="空天信息链路（占位）"),
    ground("af_datalink", "数据链", "数据链车/站", 8.0, 3.0, 3.5, 15000, 40, 400,
           crew=6, datalink="cn_afl_dl", notes="空天信息链路（占位）"),
    ground("af_ground_jam", "地面干扰", "地面电子干扰站", 8.0, 3.0, 3.5, 15000, 40,
           400, sensors=[("ground_ew_ecm", 1), ("ground_ew_esm", 1)], crew=10,
           notes="电子对抗（站点/分队占位）"),
    ground("af_ground_esm", "侦察测向", "电子侦察测向站", 8.0, 3.0, 3.5, 15000, 40,
           400, sensors=[("ground_ew_esm", 1)], crew=10,
           notes="电子对抗（站点/分队占位）"),
]


def dump(path, rows):
    path.write_text(json.dumps(rows, ensure_ascii=False, indent=1),
                    encoding="utf-8")
    print(f"{path.name}: {len(rows)}")


def main():
    dump(DATA / "sensors_cn_af_support.json", SENSORS)
    dump(DATA / "units_cn_af_support.json", UNITS)


if __name__ == "__main__":
    main()
