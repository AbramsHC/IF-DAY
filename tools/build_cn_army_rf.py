#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 PLA 陆军 / 火箭军 的主战装备数据（公开资料量级估计）。

输出：
    data/sensors_cn_army.json
    data/weapons_cn_army.json
    data/units_cn_army.json
    data/units_cn_rf.json
"""

import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

SRC_SENSOR = "公开资料量级估计：性能取公开报道中数量级"
SRC_WEAPON = "公开资料量级估计：射程/速度/战斗部取公开报道量级"
SRC_GROUND = "公开资料量级估计：尺寸/重量/速度取公开数据量级"
SRC_AIR = "公开资料量级估计：尺寸/重量/速度/航程取公开数据量级"


def radar(sid, name, rng, roles, band, rcs=3.0, scan=2.0, tracks=50, notes=""):
    return {"id": sid, "name": name, "kind": "radar", "roles": roles, "band": band,
            "reference_rcs_m2": rcs, "reference_range_m": float(rng),
            "scan_period_s": float(scan), "track_capacity": tracks,
            "min_range_m": 1000.0, "confidence": "estimate",
            "source": SRC_SENSOR, "notes": notes}


def ir(sid, name, rng, notes=""):
    return {"id": sid, "name": name, "kind": "ir", "roles": ["fire_control"],
            "reference_range_m": float(rng), "scan_period_s": 1.0,
            "track_capacity": 1, "confidence": "estimate",
            "source": SRC_SENSOR, "notes": notes}


SENSORS = [
    radar("hq16_radar", "红旗-16 制导雷达", 150000,
          ["air_search", "fire_control"], "S", 3.0, 2.0, 50),
    radar("hq17_radar", "红旗-17 搜索/制导雷达", 35000,
          ["air_search", "fire_control"], "X", 3.0, 2.0, 20),
    radar("hq7b_radar", "红旗-7B 制导雷达", 25000,
          ["air_search", "fire_control"], "X", 3.0, 2.0, 20),
    radar("pgz09_radar", "PGZ-09 火控雷达", 20000,
          ["air_search", "fire_control"], "X", 3.0, 2.0, 20),
    radar("pgz95_radar", "PGZ-95 火控雷达", 15000,
          ["air_search", "fire_control"], "X", 3.0, 2.0, 20),
    radar("hq2_radar", "红旗-2 制导雷达", 80000,
          ["air_search", "fire_control"], "X", 3.0, 2.0, 20),
    radar("hq61_radar", "红旗-61 制导雷达", 20000,
          ["air_search", "fire_control"], "X", 3.0, 2.0, 20),
    ir("cn_uav_eo", "机载光电/红外转塔", 15000),
    ir("cn_ir_seeker", "反坦克导弹红外/光学瞄准", 4000),
]


def weapon(wid, name, kind, guidance, rmin, rmax, speed, warhead_kg, warhead, pk,
           notes=""):
    return {"id": wid, "name": name, "kind": kind, "guidance": guidance,
            "range_min_m": float(rmin), "range_max_m": float(rmax),
            "speed_mps": float(speed), "warhead_kg": float(warhead_kg),
            "warhead": warhead, "pk": float(pk), "confidence": "estimate",
            "source": SRC_WEAPON, "notes": notes}


WEAPONS = [
    # 坦克/步战
    weapon("zpt_125mm", "ZPT-98 125mm 坦克炮", "gun", ["radar"], 100, 3000, 1700,
           8.0, "ap", 0.7),
    weapon("cn_105mm_gun", "105mm 坦克炮", "gun", ["radar"], 100, 3000, 1500, 10.0,
           "ap", 0.6),
    weapon("cn_100mm_gun", "100mm 坦克炮", "gun", ["radar"], 100, 2500, 900, 15.0,
           "ap", 0.55),
    weapon("cn_85mm_gun", "85mm 坦克炮", "gun", ["radar"], 100, 2000, 800, 9.0,
           "ap", 0.5),
    weapon("cn_30mm_autocannon", "30mm 机关炮", "gun", ["radar"], 100, 3000, 1000,
           0.4, "he", 0.35),
    weapon("cn_73mm_gun", "73mm 低压炮", "gun", ["radar"], 100, 1500, 400, 3.5,
           "he", 0.35),
    weapon("cn_12_7mm_hmg", "12.7mm 高射机枪", "gun", ["radar"], 100, 2000, 900,
           0.05, "he", 0.2),
    # 火炮
    weapon("cn_155mm_howitzer", "155mm 榴弹炮", "gun", ["ins"], 100, 40000, 900,
           43.0, "he", 0.5),
    weapon("cn_152mm_howitzer", "152mm 加榴炮", "gun", ["ins"], 100, 25000, 880,
           43.0, "he", 0.45),
    weapon("cn_130mm_gun", "130mm 加农炮", "gun", ["ins"], 100, 27000, 930, 33.0,
           "he", 0.4),
    weapon("cn_122mm_howitzer", "122mm 榴弹炮", "gun", ["ins"], 100, 22000, 700,
           21.0, "he", 0.4),
    weapon("cn_120mm_mortar", "120mm 迫榴炮", "gun", ["ins"], 100, 9000, 300, 13.0,
           "he", 0.4),
    # 火箭炮
    weapon("phl191_370mm", "PHL-191 370mm 制导火箭", "rocket", ["ins", "gps"],
           10000, 350000, 900, 200.0, "he", 0.7),
    weapon("phl191_750mm", "PHL-191 750mm 战术导弹", "rocket", ["ins", "gps"],
           10000, 600000, 1200, 300.0, "he", 0.75),
    weapon("phl03_300mm", "PHL-03 300mm 火箭炮", "rocket", ["ins"], 10000,
           130000, 900, 200.0, "he", 0.5),
    weapon("phl11_122mm", "PHL-11 122mm 火箭炮", "rocket", ["ins"], 1000, 40000,
           700, 20.0, "he", 0.4),
    weapon("cn_122mm_rocket", "122mm 火箭弹", "rocket", ["ins"], 1000, 30000, 700,
           20.0, "he", 0.35),
    weapon("cn_107mm_rocket", "107mm 火箭弹", "rocket", ["ins"], 500, 8000, 400,
           8.0, "he", 0.3),
    # 战术导弹（陆军/火箭军共用）
    weapon("df_11", "东风-11 (DF-11)", "srbm", ["ins", "inertial"], 50000, 300000,
           1800, 500.0, "he", 0.6),
    weapon("df_11a", "东风-11A (DF-11A)", "srbm", ["ins", "inertial"], 50000,
           600000, 2000, 500.0, "he", 0.65),
    weapon("df_15", "东风-15 (DF-15)", "srbm", ["ins", "inertial"], 50000,
           600000, 2000, 500.0, "he", 0.6),
    weapon("df_15b", "东风-15B (DF-15B)", "srbm", ["ins", "inertial"], 50000,
           600000, 2500, 500.0, "he", 0.7),
    weapon("df_16", "东风-16 (DF-16)", "mrbm", ["ins", "inertial"], 50000,
           1000000, 3000, 500.0, "he", 0.7),
    weapon("df_16a", "东风-16A (DF-16A)", "mrbm", ["ins", "inertial"], 50000,
           1000000, 3000, 500.0, "he", 0.72),
    # 反坦克导弹
    weapon("hj_10", "红箭-10", "atgm", ["fiber_optic"], 500, 10000, 200, 10.0,
           "he", 0.75),
    weapon("hj_12", "红箭-12", "atgm", ["ir_terminal"], 100, 4000, 200, 8.4, "he",
           0.75),
    weapon("hj_9", "红箭-9", "atgm", ["laser"], 100, 5000, 200, 8.0, "he", 0.75),
    weapon("hj_8", "红箭-8", "atgm", ["wire"], 100, 3000, 200, 4.5, "he", 0.7),
    # 防空
    weapon("hhq_17", "红旗-17", "sam", ["ins", "command"], 500, 15000, 800, 15.0,
           "blast_frag", 0.7),
    weapon("hhq_16b", "红旗-16B", "sam", ["ins", "active_radar_terminal"], 1000,
           70000, 1000, 70.0, "blast_frag", 0.75),
    weapon("hhq_7b", "红旗-7B", "sam", ["ins", "radar_terminal"], 500, 15000, 600,
           14.0, "blast_frag", 0.62),
    weapon("hhq_61", "红旗-61", "sam", ["ins", "radar_terminal"], 500, 10000, 600,
           30.0, "blast_frag", 0.55),
    weapon("pgz_09_35mm", "PGZ-09 35mm 高炮", "gun", ["radar"], 100, 4000, 1000,
           0.5, "he", 0.4),
    weapon("pgz_95_25mm", "PGZ-95 25mm 高炮", "gun", ["radar"], 100, 3000, 1000,
           0.3, "he", 0.35),
    # 直升机/无人机
    weapon("akd_10", "AKD-10 空地导弹", "atgm", ["laser", "tv_terminal"], 500,
           10000, 200, 10.0, "he", 0.75),
    weapon("akd_9", "AKD-9 空地导弹", "atgm", ["laser"], 500, 8000, 200, 8.0, "he",
           0.72),
    weapon("ty_90", "TY-90 空空导弹", "aam", ["ir_terminal"], 300, 6000, 600, 3.0,
           "blast_frag", 0.7),
    weapon("cn_23mm_gun", "23mm 航炮", "gun", ["radar"], 100, 2000, 900, 0.3, "he",
           0.3),
    weapon("ar_1", "AR-1 空地导弹", "atgm", ["laser"], 500, 10000, 300, 10.0, "he",
           0.72),
    # 火箭军战略导弹
    weapon("df_41", "东风-41 (DF-41)", "icbm", ["ins", "star"], 100000, 14000000,
           7000, 320.0, "nuclear", 0.9),
    weapon("df_31ag", "东风-31AG (DF-31AG)", "icbm", ["ins", "star"], 100000,
           11000000, 7000, 320.0, "nuclear", 0.88),
    weapon("df_31a", "东风-31A (DF-31A)", "icbm", ["ins", "star"], 100000, 11000000,
           7000, 320.0, "nuclear", 0.85),
    weapon("df_31", "东风-31 (DF-31)", "icbm", ["ins", "star"], 100000, 8000000,
           7000, 320.0, "nuclear", 0.8),
    weapon("df_5b", "东风-5B (DF-5B)", "icbm", ["ins", "star"], 100000, 13000000,
           7000, 320.0, "nuclear", 0.88),
    weapon("df_5c", "东风-5C (DF-5C)", "icbm", ["ins", "star"], 100000, 13000000,
           7000, 320.0, "nuclear", 0.9),
    weapon("df_5a", "东风-5A (DF-5A)", "icbm", ["ins", "star"], 100000, 12000000,
           7000, 320.0, "nuclear", 0.8),
    weapon("df_5", "东风-5 (DF-5)", "icbm", ["ins", "star"], 100000, 12000000,
           7000, 320.0, "nuclear", 0.75),
    weapon("df_4", "东风-4 (DF-4)", "irbm", ["ins", "star"], 100000, 4750000,
           5000, 320.0, "nuclear", 0.75),
    weapon("df_3", "东风-3 (DF-3)", "mrbm", ["ins", "inertial"], 100000, 2800000,
           4000, 320.0, "nuclear", 0.7),
    weapon("df_2", "东风-2 (DF-2)", "mrbm", ["ins", "inertial"], 100000, 1250000,
           2500, 320.0, "nuclear", 0.55),
    weapon("df_26", "东风-26 (DF-26)", "irbm", ["ins", "star"], 50000, 4000000,
           5000, 500.0, "he", 0.8),
    weapon("df_26b", "东风-26B (DF-26B)", "irbm", ["ins", "star"], 50000, 4000000,
           5000, 500.0, "he", 0.82),
    weapon("df_17", "东风-17 (DF-17)", "mrbm", ["ins", "star"], 50000, 2000000,
           4000, 500.0, "he", 0.8),
    weapon("df_21d", "东风-21D (DF-21D)", "mrbm", ["ins", "star"], 50000, 1500000,
           4000, 500.0, "he", 0.75),
    weapon("df_21c", "东风-21C (DF-21C)", "mrbm", ["ins", "star"], 50000, 1500000,
           4000, 500.0, "he", 0.7),
    weapon("df_21", "东风-21 (DF-21)", "mrbm", ["ins", "star"], 50000, 1700000,
           4000, 500.0, "he", 0.65),
    weapon("cj_10", "长剑-10 (CJ-10)", "cruise_missile", ["ins", "gps", "dsmac"],
           20000, 1500000, 250, 500.0, "he", 0.78),
    weapon("cj_10a", "长剑-10A (CJ-10A)", "cruise_missile", ["ins", "gps", "dsmac"],
           20000, 1500000, 250, 500.0, "he", 0.8),
    weapon("cj_100", "长剑-100 (CJ-100)", "cruise_missile", ["ins", "gps"],
           20000, 2000000, 900, 300.0, "he", 0.8),
]


# ---------------------------------------------------------------- 单位模板
def _roster():
    tree = json.loads((DATA / "roster.json").read_text(encoding="utf-8"))
    return next(n for n in tree if n["name"] == "CN")


CN_NODE = _roster()
ARMY = next(n for n in CN_NODE["children"] if n["name"] == "PLA Army")
RF = next(n for n in CN_NODE["children"] if n["name"] == "PLA Rocket Force")


def _path(svc, leaf_key):
    def walk(node, path):
        if not node["children"]:
            yield path + [node["name"]]
            return
        for c in node["children"]:
            yield from walk(c, path + [node["name"]])

    cands = list(walk(svc, []))
    for p in cands:
        if p[-1] == leaf_key:
            return "/".join(["CN"] + p)
    for p in cands:
        if leaf_key in p[-1]:
            return "/".join(["CN"] + p)
    raise KeyError(leaf_key)


def ground(uid, leaf, svc, name, cat, L, W, H, mass, vmax_kmh, range_km,
           sensors=(), weapons=(), crew=0, notes="", confidence="estimate",
           source=SRC_GROUND, dl="cn_ground_dl", deploy_time_s=None):
    perf = {"max_speed_kmh": float(vmax_kmh), "range_km": float(range_km)}
    if deploy_time_s is not None:
        perf["deploy_time_s"] = float(deploy_time_s)
    return {
        "id": uid, "name": name, "roster_path": _path(svc, leaf), "category": cat,
        "dimensions_m": {"length": float(L), "width": float(W), "height": float(H)},
        "mass_kg": float(mass), "performance": perf,
        "sensors": [{"sensor": s, "count": n} for s, n in sensors],
        "weapons": [{"weapon": w, "count": n} for w, n in weapons],
        "crew": crew, "confidence": confidence, "source": source, "notes": notes,
        "datalink": dl, "silent": False, "state": "idle", "script": None,
        "nation": "CN",
    }


def air(uid, leaf, svc, name, cat, L, span, empty, mtow, vmax, ceil, cr, ferry,
        rcs, sensors, weapons, crew, notes="", confidence="estimate",
        source=SRC_AIR, dl="cn_helo_dl"):
    return {
        "id": uid, "name": name, "roster_path": _path(svc, leaf), "category": cat,
        "dimensions_m": {"length": float(L), "wingspan": float(span)},
        "mass_kg": {"empty": float(empty), "max_takeoff": float(mtow)},
        "performance": {"max_speed_mps": float(vmax), "ceiling_m": float(ceil),
                        "combat_radius_m": float(cr), "ferry_range_m": float(ferry)},
        "signatures": {"rcs_m2": rcs},
        "sensors": [{"sensor": s, "count": n} for s, n in sensors],
        "weapons": [{"weapon": w, "count": n} for w, n in weapons],
        "crew": crew, "confidence": confidence, "source": source, "notes": notes,
        "datalink": dl, "silent": False, "state": "idle", "script": None,
        "nation": "CN",
    }


G = ground
UNITS_ARMY = [
    # 主战坦克
    G("a_99a", "99A", ARMY, "99A 主战坦克", "ground_vehicle", 7.6, 3.5, 2.4, 58000,
      70, 600, weapons=[("zpt_125mm", 1)], crew=3),
    G("a_99a2", "99A2", ARMY, "99A2 主战坦克", "ground_vehicle", 7.6, 3.5, 2.4, 60000,
      70, 600, weapons=[("zpt_125mm", 1)], crew=3),
    G("a_99", "99式", ARMY, "99式 主战坦克", "ground_vehicle", 7.6, 3.4, 2.4, 54000,
      70, 600, weapons=[("zpt_125mm", 1)], crew=3),
    G("a_96b", "96B式", ARMY, "96B 主战坦克", "ground_vehicle", 6.5, 3.4, 2.3, 43500,
      70, 600, weapons=[("zpt_125mm", 1)], crew=3),
    G("a_96a", "96A式", ARMY, "96A 主战坦克", "ground_vehicle", 6.5, 3.4, 2.3, 42500,
      65, 600, weapons=[("zpt_125mm", 1)], crew=3),
    G("a_96", "96式", ARMY, "96式 主战坦克", "ground_vehicle", 6.5, 3.4, 2.3, 41000,
      65, 500, weapons=[("zpt_125mm", 1)], crew=3),
    G("a_15", "15式", ARMY, "15式 轻型坦克", "ground_vehicle", 6.5, 3.2, 2.3, 36000,
      70, 500, weapons=[("cn_105mm_gun", 1)], crew=3),
    G("a_88", "88A/88B式", ARMY, "88A/88B 主战坦克", "ground_vehicle", 6.3, 3.3, 2.3,
      39000, 65, 500, weapons=[("cn_105mm_gun", 1)], crew=3),
    G("a_99b", "99B", ARMY, "99B 主战坦克", "ground_vehicle", 7.6, 3.4, 2.4, 55000,
      70, 600, weapons=[("zpt_125mm", 1)], crew=3),
    G("a_100", "100式", ARMY, "100式 坦克", "ground_vehicle", 7.0, 3.2, 2.4, 50000,
      70, 600, weapons=[("zpt_125mm", 1)], crew=3, confidence="placeholder",
      notes="新装备，参数为公开信息量级占位"),
    G("a_59", "59式及 59D", ARMY, "59式/59D", "ground_vehicle", 6.0, 3.3, 2.6, 36000,
      50, 400, weapons=[("cn_100mm_gun", 1)], crew=4),
    G("a_79", "79式", ARMY, "79式 主战坦克", "ground_vehicle", 6.0, 3.3, 2.4, 36000,
      50, 400, weapons=[("cn_105mm_gun", 1)], crew=4),
    G("a_69", "69式", ARMY, "69式 主战坦克", "ground_vehicle", 6.0, 3.3, 2.4, 37000,
      50, 400, weapons=[("cn_100mm_gun", 1)], crew=4),
    G("a_62", "62式轻型坦克", ARMY, "62式 轻型坦克", "ground_vehicle", 5.5, 2.8, 2.2,
      21000, 50, 450, weapons=[("cn_85mm_gun", 1)], crew=4),
    G("a_63", "63式水陆坦克", ARMY, "63式 水陆坦克", "ground_vehicle", 6.3, 3.2, 2.3,
      18000, 45, 400, weapons=[("cn_85mm_gun", 1)], crew=4),
    # 步兵战车
    G("a_04a", "04A式", ARMY, "04A 步兵战车", "ground_vehicle", 7.2, 3.2, 2.5, 26000,
      65, 500, weapons=[("cn_100mm_gun", 1), ("cn_30mm_autocannon", 1)], crew=3),
    G("a_04", "04式", ARMY, "04式 步兵战车", "ground_vehicle", 7.2, 3.2, 2.5, 24000,
      65, 500, weapons=[("cn_100mm_gun", 1), ("cn_30mm_autocannon", 1)], crew=3),
    G("a_08", "08式轮式", ARMY, "08式 轮式步兵战车", "ground_vehicle", 7.0, 3.0, 2.4,
      21000, 100, 800, weapons=[("cn_30mm_autocannon", 1)], crew=3),
    G("a_89ifv", "89式", ARMY, "89式 步兵战车", "ground_vehicle", 6.3, 3.1, 2.4,
      17000, 65, 500, weapons=[("cn_30mm_autocannon", 1)], crew=3),
    G("a_86", "86式", ARMY, "86式 步兵战车", "ground_vehicle", 6.3, 3.0, 2.2, 14000,
      65, 450, weapons=[("cn_73mm_gun", 1)], crew=3),
    # 装甲输送车
    G("a_89apc", "89式装甲输送车", ARMY, "89式 装甲输送车", "ground_vehicle",
      6.3, 3.1, 2.4, 15000, 65, 500, weapons=[("cn_12_7mm_hmg", 1)], crew=2),
    G("a_92", "92式轮式装甲车", ARMY, "92式 轮式装甲车", "ground_vehicle",
      6.6, 2.8, 2.5, 15000, 100, 600, weapons=[("cn_12_7mm_hmg", 1)], crew=3),
    G("a_63apc", "63式装甲输送车", ARMY, "63式 装甲输送车", "ground_vehicle",
      5.5, 3.0, 2.1, 12000, 65, 450, weapons=[("cn_12_7mm_hmg", 1)], crew=2),
    # 自行火炮
    G("a_plz05", "PLZ-05 基本型", ARMY, "PLZ-05 155mm 自行炮", "ground_vehicle",
      11.0, 3.4, 2.8, 43000, 56, 500, weapons=[("cn_155mm_howitzer", 1)], crew=5),
    G("a_plz05a", "PLZ-05A", ARMY, "PLZ-05A 155mm 自行炮", "ground_vehicle",
      11.0, 3.4, 2.8, 44000, 56, 500, weapons=[("cn_155mm_howitzer", 1)], crew=5),
    G("a_plz07", "PLZ-07", ARMY, "PLZ-07 122mm 自行炮", "ground_vehicle",
      6.6, 2.8, 2.5, 24300, 55, 500, weapons=[("cn_122mm_howitzer", 1)], crew=5),
    G("a_plz89", "PLZ-89", ARMY, "PLZ-89 122mm 自行炮", "ground_vehicle",
      6.6, 2.8, 2.5, 20000, 55, 450, weapons=[("cn_122mm_howitzer", 1)], crew=5),
    G("a_plz83", "PLZ-83", ARMY, "PLZ-83 152mm 自行炮", "ground_vehicle",
      6.5, 3.0, 2.5, 17000, 55, 450, weapons=[("cn_152mm_howitzer", 1)], crew=5),
    # 车载火炮
    G("a_pcl181", "PCL-181", ARMY, "PCL-181 155mm 车载炮", "ground_vehicle",
      7.0, 3.0, 3.0, 25000, 85, 600, weapons=[("cn_155mm_howitzer", 1)], crew=5),
    G("a_pll09", "PLL-09", ARMY, "PLL-09 122mm 车载炮", "ground_vehicle",
      7.0, 3.0, 2.6, 22000, 90, 600, weapons=[("cn_122mm_howitzer", 1)], crew=5),
    G("a_pll05", "PLL-05", ARMY, "PLL-05 120mm 迫榴炮", "ground_vehicle",
      7.0, 3.0, 2.6, 18000, 90, 600, weapons=[("cn_120mm_mortar", 1)], crew=4),
    # 牵引火炮
    G("a_66_152", "66式152mm 加榴炮", ARMY, "66式 152mm 加榴炮", "ground_vehicle",
      8.0, 2.5, 2.0, 5500, 30, 300, weapons=[("cn_152mm_howitzer", 1)], crew=8),
    G("a_59_130", "59式130mm 加农炮", ARMY, "59式 130mm 加农炮", "ground_vehicle",
      10.0, 2.5, 2.2, 7700, 30, 300, weapons=[("cn_130mm_gun", 1)], crew=8),
    G("a_83_122", "83式122mm 榴弹炮", ARMY, "83式 122mm 榴弹炮", "ground_vehicle",
      6.5, 2.0, 1.8, 2500, 30, 300, weapons=[("cn_122mm_howitzer", 1)], crew=7),
    G("a_54_122", "54式122mm 榴弹炮", ARMY, "54式 122mm 榴弹炮", "ground_vehicle",
      6.0, 2.0, 1.8, 2750, 30, 300, weapons=[("cn_122mm_howitzer", 1)], crew=7),
    # 远程火箭炮
    G("a_phl191_370", "370mm 模块", ARMY, "PHL-191 370mm 模块", "ground_vehicle",
      7.0, 3.0, 3.0, 30000, 85, 600, weapons=[("phl191_370mm", 8)], crew=3),
    G("a_phl191_750", "750mm 模块", ARMY, "PHL-191 750mm 模块", "ground_vehicle",
      7.0, 3.0, 3.0, 30000, 85, 600, weapons=[("phl191_750mm", 2)], crew=3),
    G("a_phl03", "PHL-03", ARMY, "PHL-03 300mm 火箭炮", "ground_vehicle",
      12.0, 3.0, 3.0, 43000, 60, 500, weapons=[("phl03_300mm", 12)], crew=4),
    G("a_phl11", "PHL-11", ARMY, "PHL-11 122mm 火箭炮", "ground_vehicle",
      7.0, 3.0, 2.8, 20000, 85, 600, weapons=[("phl11_122mm", 40)], crew=3),
    G("a_89_122_rocket", "89式122mm", ARMY, "89式 122mm 火箭炮", "ground_vehicle",
      7.0, 2.5, 2.5, 12000, 60, 450, weapons=[("cn_122mm_rocket", 40)], crew=5),
    G("a_81_122_rocket", "81式122mm", ARMY, "81式 122mm 火箭炮", "ground_vehicle",
      6.0, 2.5, 2.5, 10000, 60, 450, weapons=[("cn_122mm_rocket", 40)], crew=5),
    G("a_63_107_rocket", "63式107mm", ARMY, "63式 107mm 火箭炮", "ground_vehicle",
      3.5, 1.5, 1.2, 600, 40, 300, weapons=[("cn_107mm_rocket", 12)], crew=5),
    # 战术导弹
    G("a_df11a", "东风-11A(近程)", ARMY, "东风-11A (陆军)", "ground_vehicle",
      11.0, 3.0, 3.0, 42000, 60, 500, weapons=[("df_11a", 1)], crew=3),
    G("a_df15b", "东风-15B(近程)", ARMY, "东风-15B (陆军)", "ground_vehicle",
      12.0, 3.0, 3.0, 45000, 60, 500, weapons=[("df_15b", 1)], crew=3),
    G("a_df16", "东风-16(中程)", ARMY, "东风-16 (陆军)", "ground_vehicle",
      13.0, 3.2, 3.2, 50000, 60, 600, weapons=[("df_16", 1)], crew=3),
    G("a_df16a", "东风-16A(改进型)", ARMY, "东风-16A (陆军)", "ground_vehicle",
      13.0, 3.2, 3.2, 50000, 60, 600, weapons=[("df_16a", 1)], crew=3),
    G("a_df11", "东风-11", ARMY, "东风-11 (陆军)", "ground_vehicle",
      11.0, 3.0, 3.0, 40000, 60, 500, weapons=[("df_11", 1)], crew=3),
    # 反坦克导弹
    G("a_hj10", "红箭-10", ARMY, "红箭-10 反坦克导弹组", "ground_vehicle",
      1.5, 0.5, 0.8, 200, 10, 50, sensors=[("cn_ir_seeker", 1)],
      weapons=[("hj_10", 1)], crew=2),
    G("a_hj12", "红箭-12(单兵)", ARMY, "红箭-12 (单兵)", "ground_vehicle",
      1.2, 0.3, 0.3, 22, 5, 5, sensors=[("cn_ir_seeker", 1)],
      weapons=[("hj_12", 1)], crew=2),
    G("a_hj9", "红箭-9(车载)", ARMY, "红箭-9 (车载)", "ground_vehicle",
      5.0, 2.4, 2.2, 12000, 80, 500, sensors=[("cn_ir_seeker", 1)],
      weapons=[("hj_9", 1)], crew=3),
    G("a_hj8", "红箭-8(车载/便携)", ARMY, "红箭-8", "ground_vehicle",
      1.5, 0.5, 0.8, 100, 5, 5, weapons=[("hj_8", 1)], crew=2),
    G("a_hj73", "红箭-73", ARMY, "红箭-73", "ground_vehicle",
      1.5, 0.5, 0.8, 50, 5, 5, weapons=[("hj_73", 1)], crew=2),
    # 防空装备
    G("a_hq17", "红旗-17", ARMY, "红旗-17", "sam", 7.0, 3.2, 3.0, 30000, 60, 600,
      sensors=[("hq17_radar", 1)], weapons=[("hhq_17", 8)], crew=3,
      deploy_time_s=60),
    G("a_hq17a", "红旗-17A(轮式底盘)", ARMY, "红旗-17A", "sam",
      7.0, 3.2, 3.0, 30000, 80, 700, sensors=[("hq17_radar", 1)],
      weapons=[("hhq_17", 8)], crew=3, deploy_time_s=60),
    G("a_hq16a", "红旗-16A", ARMY, "红旗-16A", "sam", 7.0, 3.0, 3.0, 25000, 60, 600,
      sensors=[("hq16_radar", 1)], weapons=[("hhq_16", 8)], crew=4,
      deploy_time_s=120),
    G("a_hq16b", "红旗-16B(增程)", ARMY, "红旗-16B", "sam", 7.0, 3.0, 3.0, 25000,
      60, 600, sensors=[("hq16_radar", 1)], weapons=[("hhq_16b", 8)], crew=4,
      deploy_time_s=120),
    G("a_hq7b", "红旗-7B", ARMY, "红旗-7B", "sam", 6.0, 2.8, 2.5, 15000, 60, 400,
      sensors=[("hq7b_radar", 1)], weapons=[("hhq_7b", 8)], crew=3,
      deploy_time_s=60),
    G("a_pgz09", "PGZ-09", ARMY, "PGZ-09 弹炮结合", "sam", 7.0, 3.2, 2.6, 35000,
      60, 500, sensors=[("pgz09_radar", 1)], weapons=[("pgz_09_35mm", 2)],
      crew=3, deploy_time_s=30),
    G("a_pgz95", "PGZ-95", ARMY, "PGZ-95 弹炮结合", "sam", 6.0, 3.0, 2.6, 22000,
      60, 450, sensors=[("pgz95_radar", 1)],
      weapons=[("pgz_95_25mm", 2), ("hhq_7", 4)], crew=3, deploy_time_s=30),
    G("a_hq2", "红旗-2", ARMY, "红旗-2", "sam", 9.0, 3.0, 3.0, 30000, 50, 300,
      sensors=[("hq2_radar", 1)], weapons=[("hq_2", 4)], crew=6, deploy_time_s=300),
    G("a_hq61", "红旗-61", ARMY, "红旗-61", "sam", 6.0, 2.5, 2.5, 20000, 50, 300,
      sensors=[("hq61_radar", 1)], weapons=[("hhq_61", 4)], crew=5,
      deploy_time_s=120),
    # 直升机
    air("a_z10", "直-10 基本型", ARMY, "直-10 基本型", "helicopter",
        14.15, 12.0, 5100, 7000, 81, 6400, 400000, 800000, 3.0,
        [("helo_radar", 1)], [("akd_10", 8), ("ty_90", 2), ("cn_23mm_gun", 1)], 2),
    air("a_z10a", "直-10 改进型", ARMY, "直-10 改进型(增推)", "helicopter",
        14.15, 12.0, 5300, 7500, 83, 6400, 400000, 800000, 3.0,
        [("helo_radar", 1)], [("akd_10", 8), ("ty_90", 2), ("cn_23mm_gun", 1)], 2),
    air("a_z19", "直-19", ARMY, "直-19", "helicopter",
        12.0, 11.9, 2350, 4000, 77, 6000, 400000, 800000, 2.0,
        [("helo_radar", 1)], [("akd_9", 4), ("ty_90", 4)], 2),
    air("a_z20", "直-20", ARMY, "直-20", "helicopter",
        15.6, 16.4, 5000, 10000, 83, 6000, 500000, 1200000, 5.0,
        [], [], 4),
    air("a_z8g", "直-8G", ARMY, "直-8G", "helicopter",
        15.6, 18.9, 7500, 13000, 65, 6000, 500000, 1000000, 8.0,
        [], [], 4),
    air("a_z8l", "直-8L", ARMY, "直-8L", "helicopter",
        15.6, 18.9, 7500, 13500, 65, 6000, 500000, 1000000, 8.0,
        [], [], 4),
    air("a_z9wz", "直-9WZ", ARMY, "直-9WZ", "helicopter",
        13.7, 11.9, 2000, 4000, 74, 4500, 400000, 800000, 3.0,
        [("helo_radar", 1)], [("akd_9", 4), ("ty_90", 2)], 2),
    air("a_mi171", "米-171", ARMY, "米-171", "helicopter",
        18.5, 21.3, 7200, 13000, 65, 5500, 500000, 1000000, 8.0,
        [], [], 3),
    air("a_mi8", "米-8", ARMY, "米-8", "helicopter",
        18.5, 21.3, 7000, 12000, 65, 5500, 500000, 1000000, 8.0,
        [], [], 3),
    air("a_z5", "直-5", ARMY, "直-5", "helicopter",
        14.0, 21.0, 3200, 5000, 50, 3000, 300000, 600000, 8.0,
        [], [], 2, notes="老式直升机"),
    # 无人机
    air("a_gj2", "攻击-2", ARMY, "攻击-2 察打一体无人机", "uav",
        8.0, 14.0, 800, 1300, 50, 8000, 400000, 3000000, 1.0,
        [("cn_uav_eo", 1)], [("akd_10", 4)], 0, dl="cn_afl_dl"),
    air("a_ch4", "彩虹-4", ARMY, "彩虹-4 察打一体无人机", "uav",
        8.5, 14.0, 1150, 1330, 42, 8000, 400000, 3000000, 1.0,
        [("cn_uav_eo", 1)], [("ar_1", 4)], 0, dl="cn_afl_dl"),
    air("a_ch5", "彩虹-5", ARMY, "彩虹-5 察打一体无人机", "uav",
        11.0, 21.0, 2100, 3300, 48, 9000, 400000, 4000000, 1.0,
        [("cn_uav_eo", 1)], [("ar_1", 8)], 0, dl="cn_afl_dl"),
    air("a_bzk005", "BZK-005", ARMY, "BZK-005 侦察无人机", "uav",
        8.0, 18.0, 800, 1200, 40, 8000, 500000, 3000000, 1.0,
        [("cn_uav_eo", 1)], [], 0, dl="cn_afl_dl"),
]

# ---------------------------------------------------------------- 火箭军
UNITS_RF = [
    G("rf_df41", "东风-41", RF, "东风-41", "ground_vehicle", 21.0, 3.0, 3.5, 80000,
      60, 500, weapons=[("df_41", 1)], crew=3, notes="公路机动发射车"),
    G("rf_df31ag", "东风-31AG", RF, "东风-31AG", "ground_vehicle", 18.0, 3.0, 3.2,
      60000, 60, 500, weapons=[("df_31ag", 1)], crew=3, notes="公路机动发射车"),
    G("rf_df31a", "东风-31A", RF, "东风-31A", "ground_vehicle", 18.0, 3.0, 3.2,
      60000, 0, 0, weapons=[("df_31a", 1)], crew=5, notes="井基部署"),
    G("rf_df5b", "东风-5B", RF, "东风-5B", "ground_vehicle", 33.0, 3.4, 4.0, 200000,
      0, 0, weapons=[("df_5b", 1)], crew=5, notes="井基部署"),
    G("rf_df5c", "东风-5C", RF, "东风-5C", "ground_vehicle", 33.0, 3.4, 4.0, 200000,
      0, 0, weapons=[("df_5c", 1)], crew=5, notes="井基部署"),
    G("rf_df31", "东风-31", RF, "东风-31", "ground_vehicle", 18.0, 3.0, 3.2, 60000,
      60, 500, weapons=[("df_31", 1)], crew=3, notes="公路机动发射车"),
    G("rf_df5a", "东风-5A", RF, "东风-5A", "ground_vehicle", 33.0, 3.4, 4.0, 190000,
      0, 0, weapons=[("df_5a", 1)], crew=5, notes="井基部署"),
    G("rf_df5", "东风-5", RF, "东风-5", "ground_vehicle", 32.0, 3.4, 4.0, 180000,
      0, 0, weapons=[("df_5", 1)], crew=5, notes="井基部署"),
    G("rf_df4", "东风-4", RF, "东风-4", "ground_vehicle", 24.0, 3.0, 3.0, 80000,
      0, 0, weapons=[("df_4", 1)], crew=5, notes="井基/固定发射"),
    G("rf_df3", "东风-3", RF, "东风-3", "ground_vehicle", 20.0, 2.8, 2.8, 60000,
      0, 0, weapons=[("df_3", 1)], crew=4),
    G("rf_df2", "东风-2", RF, "东风-2", "ground_vehicle", 17.0, 2.5, 2.5, 45000,
      0, 0, weapons=[("df_2", 1)], crew=4),
    G("rf_df26", "东风-26", RF, "东风-26", "ground_vehicle", 15.0, 3.2, 3.2, 60000,
      60, 600, weapons=[("df_26", 1)], crew=3, notes="公路机动发射车"),
    G("rf_df26b", "东风-26B", RF, "东风-26B", "ground_vehicle", 15.0, 3.2, 3.2,
      60000, 60, 600, weapons=[("df_26b", 1)], crew=3, notes="公路机动发射车"),
    G("rf_df17", "东风-17", RF, "东风-17", "ground_vehicle", 15.0, 3.2, 3.2, 50000,
      60, 600, weapons=[("df_17", 1)], crew=3, notes="高超声速滑翔弹头"),
    G("rf_df21d", "东风-21D", RF, "东风-21D", "ground_vehicle", 14.0, 2.8, 2.8,
      45000, 60, 500, weapons=[("df_21d", 1)], crew=3),
    G("rf_df21c", "东风-21C", RF, "东风-21C", "ground_vehicle", 14.0, 2.8, 2.8,
      44000, 60, 500, weapons=[("df_21c", 1)], crew=3),
    G("rf_df21", "东风-21", RF, "东风-21", "ground_vehicle", 14.0, 2.8, 2.8, 43000,
      60, 500, weapons=[("df_21", 1)], crew=3),
    G("rf_df16", "东风-16", RF, "东风-16", "ground_vehicle", 12.0, 2.8, 2.8, 45000,
      60, 500, weapons=[("df_16", 1)], crew=3),
    G("rf_df16a", "东风-16A", RF, "东风-16A", "ground_vehicle", 12.0, 2.8, 2.8,
      45000, 60, 500, weapons=[("df_16a", 1)], crew=3),
    G("rf_df15b", "东风-15B", RF, "东风-15B", "ground_vehicle", 11.0, 2.8, 2.8,
      40000, 60, 500, weapons=[("df_15b", 1)], crew=3),
    G("rf_df11a", "东风-11A", RF, "东风-11A", "ground_vehicle", 11.0, 2.8, 2.8,
      38000, 60, 500, weapons=[("df_11a", 1)], crew=3),
    G("rf_df15", "东风-15", RF, "东风-15", "ground_vehicle", 11.0, 2.8, 2.8, 40000,
      60, 500, weapons=[("df_15", 1)], crew=3),
    G("rf_df11", "东风-11", RF, "东风-11", "ground_vehicle", 11.0, 2.8, 2.8, 38000,
      60, 500, weapons=[("df_11", 1)], crew=3),
    G("rf_cj10", "长剑-10", RF, "长剑-10 (CJ-10)", "ground_vehicle", 10.0, 2.8, 2.8,
      45000, 60, 500, weapons=[("cj_10", 1)], crew=3, notes="陆基巡航导弹发射车"),
    G("rf_cj10a", "长剑-10A", RF, "长剑-10A (CJ-10A)", "ground_vehicle", 10.0,
      2.8, 2.8, 45000, 60, 500, weapons=[("cj_10a", 1)], crew=3,
      notes="陆基巡航导弹发射车"),
    G("rf_cj100", "长剑-100", RF, "长剑-100 (CJ-100)", "ground_vehicle", 12.0,
      3.0, 3.0, 50000, 60, 600, weapons=[("cj_100", 1)], crew=3,
      notes="陆基巡航导弹发射车"),
    G("rf_cj20", "长剑-20", RF, "长剑-20 (CJ-20)", "ground_vehicle", 8.0, 2.0, 2.0,
      2500, 0, 0, weapons=[("cj_20", 1)], crew=0,
      notes="空射巡航导弹（通常由轰-6K 携带），此处按武器占位单位"),
]


def dump(path, rows):
    path.write_text(json.dumps(rows, ensure_ascii=False, indent=1),
                    encoding="utf-8")
    print(f"{path.name}: {len(rows)}")


def main():
    dump(DATA / "sensors_cn_army.json", SENSORS)
    dump(DATA / "weapons_cn_army.json", WEAPONS)
    dump(DATA / "units_cn_army.json", UNITS_ARMY)
    dump(DATA / "units_cn_rf.json", UNITS_RF)


if __name__ == "__main__":
    main()
