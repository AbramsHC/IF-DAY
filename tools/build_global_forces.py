#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成全球扩展用的美国/中国基地与基地单位。

输出：
    data/bases_global_us.json
    data/bases_global_cn.json
    data/units_global_us.json
    data/units_global_cn.json
    data/stationing_global.json
    data/scenarios/global.json

新基地文件会被 app 的 bases_*.json 加载；新单位会进入 stationing 编制表。
"""
from __future__ import annotations

import copy
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

SRC_US = "公开资料估算：2026-12 美军全球主要基地/前沿分遣（强敌口径）"
SRC_CN = "公开资料估算：2026-12 解放军西部/海外基地与分遣（强敌口径）"

# (id, 名称, 短名, 类别, lat, lon, 军种, 单位模板, 数量[, 单位自定义名称])
# 每个新基地先补一个代表性基地单位；后续可在同一基地继续追加。
US = [
    ("base_pearl_harbor", "珍珠港海军基地", "珍珠港", "naval_base", 21.35, -157.95, "USN", "ssn774", 6),
    ("base_hickam", "希卡姆空军基地", "希卡姆", "airbase", 21.32, -157.92, "USAF", "c17a", 8),
    ("base_eielson", "艾尔森空军基地", "艾尔森", "airbase", 64.67, -147.10, "USAF", "f35a", 24),
    ("base_elmendorf", "埃尔门多夫空军基地", "埃尔门多夫", "airbase", 61.25, -149.80, "USAF", "f22a", 24),
    ("base_kitsap", "基察普海军基地", "基察普", "naval_base", 47.72, -122.63, "USN", "ssbn726", 8),
    ("base_san_diego", "圣迭戈海军基地", "圣迭戈", "naval_base", 32.68, -117.13, "USN", "ddg_flight2a", 8),
    ("base_whidbey", "惠德比岛海军航空站", "惠德比岛", "airbase", 48.35, -122.66, "USN", "ea18g", 8),
    ("base_travis", "特拉维斯空军基地", "特拉维斯", "airbase", 38.26, -121.93, "USAF", "c5m", 16),
    ("base_mcchord", "麦科德空军基地", "麦科德", "airbase", 47.14, -122.49, "USAF", "c17a", 24),
    ("base_wainwright", "温赖特堡", "温赖特", "ground_base", 64.85, -147.72, "USA", "stryker_m1126", 100),
    ("base_langley", "兰利空军基地", "兰利", "airbase", 37.08, -76.36, "USAF", "f22a", 36),
    ("base_seymour_johnson", "西摩·约翰逊空军基地", "西摩·约翰逊", "airbase", 35.34, -77.96, "USAF", "f15e", 48),
    ("base_shaw", "肖空军基地", "肖", "airbase", 33.97, -80.47, "USAF", "f16cd", 48),
    ("base_whiteman", "怀特曼空军基地", "怀特曼", "airbase", 38.73, -93.55, "USAF", "b2a", 16),
    ("base_barksdale", "巴克斯代尔空军基地", "巴克斯代尔", "airbase", 32.50, -93.66, "USAF", "b52h", 40),
    ("base_tinker", "廷克空军基地", "廷克", "airbase", 35.41, -97.39, "USAF", "e3", 4),
    ("base_offutt", "奥福特空军基地", "奥福特", "airbase", 41.12, -95.91, "USAF", "rc135", 20),
    ("base_beale", "比尔空军基地", "比尔", "airbase", 39.14, -121.44, "USAF", "u2", 9),
    ("base_eglin", "埃格林空军基地", "埃格林", "airbase", 30.48, -86.53, "USAF", "f35a", 24),
    ("base_hurlburt", "赫尔伯特机场", "赫尔伯特", "airbase", 30.43, -86.69, "USAF", "ac130j", 12),
    ("base_cherry_point", "切里波因特海军陆战队航空站", "切里波因特", "airbase", 34.90, -76.88, "USMC", "f35b", 24),
    ("base_beaufort", "博福特海军陆战队航空站", "博福特", "airbase", 32.48, -80.72, "USMC", "f35b", 24),
    ("base_miramar", "米拉马尔海军陆战队航空站", "米拉马尔", "airbase", 32.87, -117.14, "USMC", "f35b", 24),
    ("base_yuma", "尤马海军陆战队航空站", "尤马", "airbase", 32.66, -114.59, "USMC", "f35b", 24),
    ("base_camp_pendleton", "彭德尔顿营", "彭德尔顿", "ground_base", 33.30, -117.38, "USMC", "lav25", 100),
    ("base_camp_lejeune", "勒琼营", "勒琼", "ground_base", 34.60, -77.33, "USMC", "lav25", 100),
    ("base_fort_liberty", "自由堡", "自由堡", "ground_base", 35.14, -79.00, "USA", "uh60m", 30),
    ("base_fort_cavazos", "卡瓦佐斯堡", "卡瓦佐斯", "ground_base", 31.13, -97.78, "USA", "m1a2_sepv3", 58),
    ("base_fort_bliss", "布利斯堡", "布利斯", "ground_base", 31.81, -106.42, "USA", "m1a2_sepv3", 58),
    ("base_fort_campbell", "坎贝尔堡", "坎贝尔", "ground_base", 36.67, -87.46, "USA", "uh60m", 30),
    ("base_fort_stewart", "斯图尔特堡", "斯图尔特", "ground_base", 32.00, -81.60, "USA", "m1a2_sepv3", 58),
    ("base_bondsteel", "邦德斯蒂尔营", "邦德斯蒂尔", "ground_base", 42.19, 21.55, "USA", "m2a4", 87),
    ("base_fort_drum", "德拉姆堡", "德拉姆", "ground_base", 44.05, -75.75, "USA", "uh60m", 30),
    ("base_malmstrom", "马尔姆斯特伦空军基地", "马尔姆斯特伦", "airbase", 47.51, -111.19, "USAF", "minuteman3", 150),
    ("base_fe_warren", "沃伦空军基地", "沃伦", "airbase", 41.15, -104.86, "USAF", "minuteman3", 150),
    ("base_fairchild", "费尔柴尔德空军基地", "费尔柴尔德", "airbase", 47.62, -117.65, "USAF", "kc135rt", 24),
    ("base_ramstein", "拉姆施泰因空军基地", "拉姆施泰因", "airbase", 49.44, 7.60, "USAF", "c130j", 14),
    ("base_spangdahlem", "施庞达勒姆空军基地", "施庞达勒姆", "airbase", 49.98, 6.70, "USAF", "f16cd", 24),
    ("base_lakenheath", "莱肯希思空军基地", "莱肯希思", "airbase", 52.41, 0.56, "USAF", "f35a", 48),
    ("base_mildenhall", "米尔登霍尔空军基地", "米尔登霍尔", "airbase", 52.36, 0.48, "USAF", "kc135rt", 24),
    ("base_aviano", "阿维亚诺空军基地", "阿维亚诺", "airbase", 46.03, 12.60, "USAF", "f16cd", 24),
    ("base_rota", "罗塔海军基地", "罗塔", "naval_base", 36.63, -6.35, "USN", "ddg_flight2a", 4),
    ("base_naples", "那不勒斯海军基地", "那不勒斯", "naval_base", 40.85, 14.27, "USN", "ddg_flight2a", 4),
    ("base_sigonella", "锡戈内拉海军航空站", "锡戈内拉", "airbase", 37.40, 14.92, "USN", "p8a", 6),
    ("base_stuttgart", "斯图加特驻军基地", "斯图加特", "ground_base", 48.78, 9.18, "USA", "uh60m", 12),
    ("base_grafenwoehr", "格拉芬沃尔训练区", "格拉芬沃尔", "ground_base", 49.72, 11.91, "USA", "m1a2_sepv3", 58),
    ("base_moron", "莫龙空军基地", "莫龙", "airbase", 37.17, -5.61, "USAF", "f15e", 12),
    ("base_lajes", "拉日什机场", "拉日什", "airbase", 38.76, -27.09, "USAF", "c130j", 4),
    ("base_al_udeid", "乌代德空军基地", "乌代德", "airbase", 25.12, 51.31, "USAF", "kc135rt", 12),
    ("base_al_dhafra", "达夫拉空军基地", "达夫拉", "airbase", 24.25, 54.55, "USAF", "f35a", 12),
    ("base_isa", "伊萨空军基地", "伊萨", "airbase", 26.13, 50.50, "USN", "p8a", 6),
    ("base_arifjan", "阿里夫詹营", "阿里夫詹", "ground_base", 29.08, 48.14, "USA", "m1a2_sepv3", 58),
    ("base_lemonnier", "莱蒙尼尔营", "莱蒙尼尔", "airbase", 11.55, 43.16, "USAF", "mq9", 4),
    ("base_diego_garcia", "迪戈加西亚空军基地", "迪戈加西亚", "airbase", 7.32, 72.41, "USAF", "b52h", 6),
    ("base_tindal", "廷德尔空军基地", "廷德尔", "airbase", 14.52, 132.38, "USAF", "f35a", 12),
    ("base_guantanamo", "关塔那摩湾基地", "关塔那摩", "airbase", 19.90, -75.15, "USN", "p8a", 4),
    ("base_soto_cano", "索托卡诺空军基地", "索托卡诺", "airbase", 14.38, -87.62, "USA", "uh60m", 12),
    ("base_incirlik", "因吉尔利克空军基地", "因吉尔利克", "airbase", 37.00, 35.43, "USAF", "f16cd", 12),
    ("base_darwin", "达尔文海军陆战队基地", "达尔文", "airbase", 12.43, 130.85, "USMC", "f35b", 12),
    ("base_jacksonville", "杰克逊维尔海军航空站", "杰克逊维尔", "airbase", 30.24, -81.68, "USN", "p8a", 6),
]

CN = [
    ("base_command_west", "西部战区指挥所", "西部战区", "command_post", 30.57, 104.06,
     "联合作战", "a_bde_c2", 1, "西部战区联合指挥所"),
    ("base_af_kashgar", "喀什机场", "喀什", "airbase", 39.54, 75.95, "PLA Air Force", "j16", 24),
    ("base_af_hotan", "和田机场", "和田", "airbase", 37.04, 79.87, "PLA Air Force", "j10c", 12),
    ("base_af_lhasa", "拉萨贡嘎机场", "拉萨", "airbase", 29.30, 90.91, "PLA Air Force", "j10c", 12),
    ("base_af_urumqi", "乌鲁木齐机场", "乌鲁木齐", "airbase", 43.90, 87.47, "PLA Air Force", "j20a", 8),
    ("base_af_lanzhou", "兰州机场", "兰州", "airbase", 36.52, 103.62, "PLA Air Force", "j16", 24),
    ("base_af_kunming", "昆明机场", "昆明", "airbase", 25.10, 102.93, "PLA Air Force", "j10c", 24),
    ("base_af_chongqing", "重庆机场", "重庆", "airbase", 29.72, 106.64, "PLA Air Force", "j20_late", 12),
    ("base_af_haikou", "海口机场", "海口", "airbase", 20.00, 110.33, "PLA Air Force", "j11b", 24),
    ("base_radar_ngari", "阿里雷达站", "阿里", "radar_site", 32.50, 80.10, "PLA Air Force", "af_radar_fixed", 1, "阿里固定雷达站"),
    ("base_sam_urumqi", "乌鲁木齐防空阵地", "乌鲁木齐防空", "sam_site", 43.90, 87.47, "PLA Air Force", "sam_hq9b", 1, "乌鲁木齐红旗-9B阵地"),
    ("base_djibouti", "吉布提保障基地", "吉布提", "naval_base", 11.55, 43.15, "PLA Navy", "ddg_052d", 1),
]


def service_of(roster_path: str) -> str:
    parts = (roster_path or "").split("/")
    raw = parts[1] if len(parts) > 1 else "?"
    return {
        "US Air Force（美国空军）": "USAF",
        "US Army（美国陆军）": "USA",
        "US Navy（美国海军）": "USN",
        "US Marine Corps（美国海军陆战队）": "USMC",
        "US Space Force（美国太空军）": "USSF",
        "跨军种与联合": "Joint",
    }.get(raw, raw)


def capacity(category: str) -> dict:
    if category == "airbase":
        return {"parking": 96, "runways": [{"length_m": 3000.0, "heading_deg": 0.0}],
                "repair_level": 3, "fuel_kg": 3000000.0, "ammo_kg": 1500000.0}
    if category == "naval_base":
        return {"berths": 8, "drydocks": 1, "repair_level": 3,
                "fuel_kg": 2000000.0, "ammo_kg": 800000.0}
    if category == "ground_base":
        return {"garrison": 8000, "repair_level": 2,
                "fuel_kg": 2000000.0, "ammo_kg": 1000000.0}
    if category == "command_post":
        return {"staff": 600}
    if category == "radar_site":
        return {"height_m": 25.0, "mobility": "fixed"}
    if category == "sam_site":
        return {"launchers": 8, "reload_s": 300.0}
    if category == "missile_site":
        return {"launchers": 6, "reload_s": 600.0,
                "fuel_kg": 800000.0, "ammo_kg": 300000.0}
    return {"parking": 48}


def load_units():
    out = {}
    for p in sorted(DATA.glob("units_*.json")):
        # 全局扩展文件由本工具自身生成；重跑时只从原始模板克隆，
        # 避免把上一次生成的单位再当成模板并触发重复 ID。
        if p.name.startswith("units_global_"):
            continue
        for u in json.loads(p.read_text(encoding="utf-8")):
            out[u["id"]] = u
    return out


def main():
    templates = load_units()
    all_bases, all_units, extra, deployments = [], [], [], []
    seen_units = set(templates)
    seen_bases = set()
    for p in sorted(DATA.glob("bases_*.json")):
        if p.name.startswith("bases_global_"):
            continue
        for b in json.loads(p.read_text(encoding="utf-8")):
            seen_bases.add(b["id"])
    for nation, specs, out_base, out_unit, src in (
        ("US", US, "bases_global_us.json", "units_global_us.json", SRC_US),
        ("CN", CN, "bases_global_cn.json", "units_global_cn.json", SRC_CN),
    ):
        bases, units = [], []
        for row in specs:
            (bid, name, short, cat, lat, lon, service, tmpl, count, *rest) = row
            custom_name = rest[0] if rest else None
            if tmpl not in templates:
                raise SystemExit(f"缺少单位模板: {tmpl} ({bid})")
            if bid in seen_bases:
                raise SystemExit(f"基地 ID 重复: {bid}")
            seen_bases.add(bid)
            uid = f"{nation.lower()}_{bid.removeprefix('base_')}_{tmpl}"
            if uid in seen_units:
                raise SystemExit(f"单位 ID 重复: {uid}")
            seen_units.add(uid)
            tpl = templates[tmpl]
            unit = copy.deepcopy(tpl)
            unit["id"] = uid
            unit["name"] = custom_name or f"{tpl.get('name', tmpl)}（{short}）"
            unit["notes"] = (f"全球基地分遣单位；驻{name}。"
                             f"{tpl.get('notes', '')}").strip()
            unit["source"] = tpl.get("source", "公开资料量级估计")
            units.append(unit)
            all_units.append(unit)

            base = {
                "id": bid,
                "name": name,
                "category": cat,
                "nation": nation,
                "lat": float(lat),
                "lon": float(lon),
                "state": "idle",
                "silent": False,
                "datalink": "us_link16" if nation == "US" else "cn_ground_dl",
                "sensors": [],
                "weapons": [],
                "capacity": capacity(cat),
                "confidence": "estimate",
                "source": src,
                "notes": "全球扩展基地；数量/归属按公开资料量级估算。",
                "service": service,
            }
            bases.append(base)
            all_bases.append(base)
            extra.append({
                "unit": uid,
                "base": bid,
                "service": service_of(tpl.get("roster_path", "")),
                "count": int(count),
                "confidence": "estimate",
                "source": src,
            })
            deployments.append({"unit": uid, "base": bid, "count": 1})

        (DATA / out_base).write_text(
            json.dumps(bases, ensure_ascii=False, indent=1), encoding="utf-8")
        (DATA / out_unit).write_text(
            json.dumps(units, ensure_ascii=False, indent=1), encoding="utf-8")
        print(out_base, len(bases), out_unit, len(units))

    (DATA / "stationing_global.json").write_text(
        json.dumps(extra, ensure_ascii=False, indent=1), encoding="utf-8")

    old = json.loads((DATA / "scenarios" / "first_island_chain.json")
                     .read_text(encoding="utf-8"))
    ru_stationing = json.loads(
        (DATA / "russia" / "stationing_ru.json").read_text(encoding="utf-8"))
    ru_deployments = [{"unit": rec["unit"], "base": rec["base"], "count": 1}
                      for rec in ru_stationing]
    scenario = {
        "id": "global",
        "name": "全球 · 初始部署",
        "map": "global",
        "time": old.get("time", "2026-12-15T14:00:00"),
        "notes": "全球初始部署：原第一岛链前沿单位 + 新增美国/中国基地分遣队"
                 " + 俄罗斯基础数据包单位；数量、基地归属和单位配置均为公开资料量级估算。",
        "deployments": (list(old.get("deployments", [])) + deployments
                        + ru_deployments),
    }
    (DATA / "scenarios" / "global.json").write_text(
        json.dumps(scenario, ensure_ascii=False, indent=2), encoding="utf-8")
    print("stationing_global.json", len(extra), "global scenario", len(scenario["deployments"]),
          "bases", len(all_bases), "units", len(all_units))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
