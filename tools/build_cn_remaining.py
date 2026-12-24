#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补齐 CN 剩余条目：陆军保障/电子信息、海军电子信息 + 批次、火箭军配套。

输出：
    data/sensors_cn_support.json
    data/units_cn_army_support.json
    data/units_cn_navy_support.json
    data/units_cn_navy_batches.json
    data/units_cn_rf_support.json
"""

import copy
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

SRC_SENSOR = "公开资料量级估计：性能取公开报道中数量级"
SRC_SUPPORT = "公开资料：编制/装备数量级；具体型号与性能未公开，条目为站点/分队占位"


def radar(sid, name, rng, roles, band, rcs=3.0, scan=2.0, tracks=50, notes=""):
    return {"id": sid, "name": name, "kind": "radar", "roles": roles, "band": band,
            "reference_rcs_m2": rcs, "reference_range_m": float(rng),
            "scan_period_s": float(scan), "track_capacity": tracks,
            "min_range_m": 1000.0, "confidence": "estimate",
            "source": SRC_SENSOR, "notes": notes}


def ecm(sid, name, rng, notes=""):
    return {"id": sid, "name": name, "kind": "ecm", "roles": ["ecm"],
            "reference_range_m": float(rng), "scan_period_s": 2.0,
            "track_capacity": 1, "confidence": "estimate",
            "source": SRC_SENSOR, "notes": notes}


SENSORS = [
    radar("cuas_radar", "反无人机侦测雷达", 20000,
          ["air_search", "fire_control"], "X", 0.5, 2.0, 50),
    ecm("ground_comm_jam", "通信干扰车", 50000),
    ecm("ground_radar_jam", "雷达干扰车", 80000),
    ecm("cuas_jammer", "反无人机干扰设备", 5000),
]


def _roster():
    tree = json.loads((DATA / "roster.json").read_text(encoding="utf-8"))
    return next(n for n in tree if n["name"] == "CN")


CN = _roster()
_SVCS = {n["name"]: n for n in CN["children"]}


def _leaves(svc):
    def walk(node, path):
        if not node["children"]:
            yield path + [node["name"]]
            return
        for c in node["children"]:
            yield from walk(c, path + [node["name"]])
    return list(walk(svc, []))


def _path(svc_name, chain):
    """按完整名称链找叶子，返回 CN/... 路径。"""
    svc = _SVCS[svc_name]
    for p in _leaves(svc):
        if p[-len(chain):] == list(chain):
            return "/".join(["CN"] + p)
    raise KeyError(f"{svc_name} / {'/'.join(chain)}")


def _path_leaf(svc_name, leaf_key):
    svc = _SVCS[svc_name]
    cands = _leaves(svc)
    for p in cands:
        if p[-1] == leaf_key:
            return "/".join(["CN"] + p)
    for p in cands:
        if leaf_key in p[-1]:
            return "/".join(["CN"] + p)
    raise KeyError(f"{svc_name} / {leaf_key}")


def ground(svc_name, uid, leaf, name, L, W, H, mass, vmax_kmh, range_km,
           sensors=(), weapons=(), crew=0, notes="", datalink="cn_ground_dl",
           confidence="estimate"):
    return {
        "id": uid, "name": name, "roster_path": _path_leaf(svc_name, leaf),
        "category": "ground_vehicle",
        "dimensions_m": {"length": float(L), "width": float(W), "height": float(H)},
        "mass_kg": float(mass),
        "performance": {"max_speed_kmh": float(vmax_kmh), "range_km": float(range_km)},
        "sensors": [{"sensor": s, "count": n} for s, n in sensors],
        "weapons": [{"weapon": w, "count": n} for w, n in weapons],
        "crew": crew, "confidence": confidence, "source": SRC_SUPPORT,
        "notes": notes, "datalink": datalink, "silent": False, "state": "idle",
        "script": None, "nation": "CN",
    }


ARMY = "PLA Army"
NAVY = "PLA Navy"
RF = "PLA Rocket Force"

UNITS_ARMY_SUPPORT = [
    # ---- 保障装备（陆军）
    ground(ARMY, "a_armor_recovery", "装甲抢修车", "装甲抢修车", 8.0, 3.3, 2.8,
           40000, 60, 500, crew=5, notes="装甲抢修（车辆占位）"),
    ground(ARMY, "a_tank_tractor", "坦克牵引车", "坦克牵引车", 8.0, 3.3, 2.8,
           35000, 60, 500, crew=4),
    ground(ARMY, "a_bulldozer", "推土机", "推土机", 6.0, 3.0, 3.0, 20000, 60, 400,
           crew=2),
    ground(ARMY, "a_excavator", "挖掘机", "挖掘机", 6.0, 3.0, 3.0, 20000, 60, 400,
           crew=2),
    ground(ARMY, "a_bridge_layer", "架桥车", "架桥车", 9.0, 3.5, 3.0, 40000, 60,
           500, crew=4),
    ground(ARMY, "a_pontoon", "重型舟桥", "重型舟桥", 12.0, 5.0, 3.0, 50000, 40,
           300, crew=10),
    ground(ARMY, "a_tactical_truck", "战术卡车", "战术卡车", 8.0, 2.5, 2.8,
           10000, 80, 600, crew=2),
    ground(ARMY, "a_fuel_truck", "油罐车", "油罐车", 8.0, 2.5, 2.8, 12000, 80,
           600, crew=2),
    ground(ARMY, "a_field_kitchen", "野战炊事车", "野战炊事车", 6.0, 2.5, 2.5,
           8000, 80, 600, crew=3),
    ground(ARMY, "a_ambulance", "卫生救护车", "卫生救护车", 6.0, 2.5, 2.5, 6000,
           90, 600, crew=3),
    # ---- 电子信息装备（陆军）
    ground(ARMY, "a_hf_radio", "短波电台", "短波电台车", 5.0, 2.5, 2.5, 5000, 60,
           400, crew=3),
    ground(ARMY, "a_vhf_radio", "超短波电台", "超短波电台车", 5.0, 2.5, 2.5, 5000,
           60, 400, crew=3),
    ground(ARMY, "a_sat_terminal", "卫星通信终端", "卫星通信终端", 5.0, 2.5, 2.5,
           5000, 60, 400, crew=3, datalink="cn_sat_dl"),
    ground(ARMY, "a_bn_datalink", "营连级数据链", "营连级数据链终端", 5.0, 2.5, 2.5,
           4000, 60, 400, crew=2),
    ground(ARMY, "a_bde_c2", "旅营连指挥系统", "旅营连指挥系统", 6.0, 2.5, 2.8,
           8000, 60, 400, crew=4),
    ground(ARMY, "a_comm_jammer", "通信干扰车", "通信干扰车", 6.0, 2.5, 2.8,
           10000, 60, 400, sensors=[("ground_comm_jam", 1)], crew=4),
    ground(ARMY, "a_radar_jammer", "雷达干扰车", "雷达干扰车", 6.0, 2.5, 2.8,
           10000, 60, 400, sensors=[("ground_radar_jam", 1)], crew=4),
    ground(ARMY, "a_cuas_radar", "侦测雷达", "反无人机侦测雷达", 6.0, 2.5, 3.0,
           8000, 60, 400, sensors=[("cuas_radar", 1)], crew=3),
    ground(ARMY, "a_cuas_jammer", "干扰设备", "反无人机干扰设备", 4.0, 2.0, 2.0,
           3000, 40, 200, sensors=[("cuas_jammer", 1)], crew=2),
    {
        **ground(ARMY, "a_cuas_gun", "硬杀伤武器", "反无人机硬杀伤武器",
                 4.0, 2.0, 2.0, 3000, 40, 200,
                 sensors=[("cuas_radar", 1)],
                 weapons=[("cn_30mm_autocannon", 1)], crew=2),
        "category": "sam",
        "performance": {"max_speed_kmh": 40.0, "range_km": 200.0,
                        "deploy_time_s": 10.0},
        "notes": "反无人机硬杀伤（弹炮结合，占位）",
    },
]

UNITS_NAVY_SUPPORT = [
    ground(NAVY, "n_radar_346", "346型", "346型相控阵雷达", 8.0, 3.0, 3.0, 20000,
           0, 0, sensors=[("type_346", 1)], crew=8,
           notes="舰载相控阵雷达（系统条目占位）"),
    ground(NAVY, "n_radar_346a", "346A型", "346A型相控阵雷达", 8.0, 3.0, 3.0,
           20000, 0, 0, sensors=[("type_346a", 1)], crew=8,
           notes="舰载相控阵雷达（系统条目占位）"),
    ground(NAVY, "n_radar_346b", "346B型", "346B型相控阵雷达", 8.0, 3.0, 3.0,
           20000, 0, 0, sensors=[("type_346b", 1)], crew=8,
           notes="舰载相控阵雷达（系统条目占位）"),
    ground(NAVY, "n_combat_system", "舰载指挥控制系统", "舰载指挥控制系统",
           8.0, 3.0, 3.0, 15000, 0, 0, crew=10, datalink="cn_cec",
           notes="综合作战系统（系统条目占位）"),
    ground(NAVY, "n_all_force_dl", "全军综合数据链", "全军综合数据链终端",
           5.0, 2.5, 2.5, 3000, 40, 200, crew=3, datalink="cn_navy_dl"),
    ground(NAVY, "n_cec", "协同交战能力", "协同交战能力 (CEC)", 5.0, 2.5, 2.5,
           3000, 40, 200, crew=3, datalink="cn_cec"),
    ground(NAVY, "n_esm", "电子侦察", "舰载电子侦察", 5.0, 2.5, 2.5, 3000, 0, 0,
           sensors=[("esm_ship", 1)], crew=4),
    ground(NAVY, "n_ecm", "有源干扰", "舰载有源干扰", 5.0, 2.5, 2.5, 3000, 0, 0,
           sensors=[("ecm_ship", 1)], crew=4),
    ground(NAVY, "n_chaff", "箔条与诱饵", "箔条与诱饵发射装置", 3.0, 2.0, 2.0,
           1000, 0, 0, crew=2),
    ground(NAVY, "n_hull_sonar", "舰壳声呐", "舰壳声呐", 5.0, 2.5, 2.5, 3000,
           0, 0, sensors=[("sonar_hull_navy", 1)], crew=3),
    ground(NAVY, "n_towed_sonar", "拖曳线列阵声呐", "拖曳线列阵声呐", 5.0, 2.5, 2.5,
           3000, 0, 0, sensors=[("sonar_towed_navy", 1)], crew=3),
    ground(NAVY, "n_yaogan", "遥感系列", "遥感系列海洋监视卫星", 5.0, 5.0, 5.0,
           3000, 0, 0, crew=0, datalink="cn_sat_dl",
           notes="卫星，无轨道模型（占位）"),
    ground(NAVY, "n_haiyang", "海洋系列", "海洋系列海洋监视卫星", 5.0, 5.0, 5.0,
           3000, 0, 0, crew=0, datalink="cn_sat_dl",
           notes="卫星，无轨道模型（占位）"),
]

UNITS_RF_SUPPORT = [
    ground(RF, "rf_command_post", "战略指挥所", "战略指挥所", 20.0, 10.0, 8.0,
           50000, 0, 0, crew=30),
    ground(RF, "rf_command_net", "指挥通信网", "指挥通信网节点", 8.0, 3.0, 3.0,
           10000, 40, 200, crew=6, datalink="cn_afl_dl"),
    ground(RF, "rf_silo", "井基阵地", "井基发射阵地", 30.0, 10.0, 5.0, 100000, 0,
           0, crew=10, notes="发射井（站点占位）"),
    ground(RF, "rf_road_mobile", "公路机动", "公路机动发射单元", 15.0, 3.0, 3.0,
           40000, 60, 500, crew=4),
    ground(RF, "rf_rail_mobile", "铁路机动", "铁路机动发射单元", 20.0, 3.5, 4.0,
           80000, 60, 500, crew=6, notes="铁路机动（占位）"),
    ground(RF, "rf_tel", "运输起竖发射车", "运输起竖发射车 (TEL)", 18.0, 3.0, 3.0,
           45000, 60, 500, crew=3),
    ground(RF, "rf_loader", "装填车", "导弹装填车", 15.0, 3.0, 3.0, 40000, 60,
           500, crew=3),
    ground(RF, "rf_nuke_storage", "核弹头储存", "核弹头储存设施", 30.0, 15.0, 8.0,
           50000, 0, 0, crew=20, notes="核弹头储存（站点占位）"),
    ground(RF, "rf_conv_warhead", "常规弹头", "常规弹头储存设施", 20.0, 10.0, 6.0,
           30000, 0, 0, crew=10),
    ground(RF, "rf_ttc", "测控与气象保障", "测控与气象保障站", 8.0, 3.0, 3.0,
           10000, 40, 300, crew=6),
]


def build_navy_batches():
    """按舰队批次叶子复制基础舰型单位。"""
    base = {}
    for f in ("units_cn_navy.json", "units_cn_navy_air.json"):
        p = DATA / f
        if p.exists():
            for u in json.loads(p.read_text(encoding="utf-8")):
                base[u["id"]] = u
    specs = [
        ("ddg_055", "ddg_055", "主战装备/驱逐舰/055型", "055型", ["第一批", "第二批"],
         "055型（第一批）", "055型（第二批）"),
        ("ffg_054a", "ffg_054a", "主战装备/护卫舰/054A型", "054A型",
         ["第一批", "第二批", "第三批", "第四批"],
         "054A型（第一批）", "054A型（第二批）", "054A型（第三批）", "054A型（第四批）"),
        ("lha_075", "lha_075", "主战装备/两栖舰/075型两栖攻击舰", "075型两栖攻击舰",
         ["首批", "后续批次"], "075型（首批）", "075型（后续批次）"),
    ]
    out = []
    for base_id, id_prefix, parent, parent_name, leaves, *names in specs:
        u0 = base[base_id]
        for i, leaf in enumerate(leaves):
            u = copy.deepcopy(u0)
            u["id"] = f"{id_prefix}_b{i + 1}"
            u["name"] = names[i]
            u["roster_path"] = _path("PLA Navy", parent.split("/") + [leaf])
            u["notes"] = (u.get("notes", "") + "；批次细分占位").strip("；")
            out.append(u)
    return out


def dump(path, rows):
    path.write_text(json.dumps(rows, ensure_ascii=False, indent=1),
                    encoding="utf-8")
    print(f"{path.name}: {len(rows)}")


def main():
    dump(DATA / "sensors_cn_support.json", SENSORS)
    dump(DATA / "units_cn_army_support.json", UNITS_ARMY_SUPPORT)
    dump(DATA / "units_cn_navy_electronics.json", UNITS_NAVY_SUPPORT)
    dump(DATA / "units_cn_rf_support.json", UNITS_RF_SUPPORT)
    dump(DATA / "units_cn_navy_batches.json", build_navy_batches())


if __name__ == "__main__":
    main()
