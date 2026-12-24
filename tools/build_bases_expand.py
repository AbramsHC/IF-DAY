#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""扩充基地数据：给已有基地补 service 字段，并追加陆军/火箭军/空军/海军等基地。"""

import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


def mk_base(bid, name, cat, nation, service, lat, lon, capacity, source,
            notes="", datalink=None):
    return {
        "id": bid, "name": name, "category": cat, "nation": nation,
        "service": service, "lat": lat, "lon": lon,
        "state": "idle", "silent": False,
        "datalink": datalink or ("cn_ground_dl" if nation == "CN" else "us_link16"),
        "sensors": [], "weapons": [],
        "capacity": capacity, "confidence": "estimate", "source": source,
        "notes": notes,
    }


ARMY_SRC = "公开报道：集团军机关驻地城市；位置/容量为量级估计"
RF_SRC = "公开报道：火箭军基地机关驻地近似；具体部署保密"
AF_SRC = "公开资料：机场位置公开，容量为估计"
NAVY_SRC = "公开资料：军港位置公开，容量为估计"
RADAR_SRC = "公开资料：雷达站位置近似"
SAM_SRC = "公开资料：防空阵地位置近似"
CMD_SRC = "公开报道：战区指挥所驻地近似"
DEPOT_SRC = "公开资料：仓库位置为量级估计"
US_SRC = "公开资料：基地位置/容量为量级估计"


def army_ground(bid, name, lat, lon):
    return mk_base(bid, name, "ground_base", "CN", "PLA Army", lat, lon,
                   {"garrison": 8000, "repair_level": 2,
                    "fuel_kg": 1500000.0, "ammo_kg": 400000.0}, ARMY_SRC)


def rfind(bid, name, lat, lon):
    return mk_base(bid, name, "missile_site", "CN", "PLA Rocket Force", lat, lon,
                   {"launchers": 6, "reload_s": 600.0,
                    "fuel_kg": 800000.0, "ammo_kg": 300000.0}, RF_SRC)


def airbase(bid, name, lat, lon, parking=36, rw=2800.0, hdg=0.0,
            fuel=2000000.0, ammo=600000.0, nation="CN", service="PLA Air Force",
            source=AF_SRC):
    return mk_base(bid, name, "airbase", nation, service, lat, lon,
                   {"parking": parking,
                    "runways": [{"length_m": rw, "heading_deg": hdg}],
                    "repair_level": 2 if nation == "CN" else 3,
                    "fuel_kg": fuel, "ammo_kg": ammo}, source)


def naval(bid, name, lat, lon, berths=6, drydocks=1, fuel=1200000.0,
          ammo=400000.0):
    return mk_base(bid, name, "naval_base", "CN", "PLA Navy", lat, lon,
                   {"berths": berths, "drydocks": drydocks, "repair_level": 2,
                    "fuel_kg": fuel, "ammo_kg": ammo}, NAVY_SRC)


def radar_site(bid, name, lat, lon, height=25.0):
    return mk_base(bid, name, "radar_site", "CN", "PLA Air Force", lat, lon,
                   {"height_m": height, "mobility": "fixed"}, RADAR_SRC)


def sam_site(bid, name, lat, lon, launchers=8):
    return mk_base(bid, name, "sam_site", "CN", "PLA Air Force", lat, lon,
                   {"launchers": launchers, "reload_s": 300.0}, SAM_SRC)


def command_post(bid, name, lat, lon, staff=200):
    return mk_base(bid, name, "command_post", "CN", "联合作战", lat, lon,
                   {"staff": staff}, CMD_SRC)


def depot(bid, name, lat, lon):
    return mk_base(bid, name, "depot", "CN", "联合作战", lat, lon,
                   {"fuel_kg": 2000000.0, "ammo_kg": 1000000.0,
                    "repair_level": 1}, DEPOT_SRC)


CN_NEW = [
    # 陆军集团军
    army_ground("base_army_71", "第71集团军基地", 34.26, 117.19),
    army_ground("base_army_72", "第72集团军基地", 30.87, 120.09),
    army_ground("base_army_73", "第73集团军基地", 24.48, 118.09),
    army_ground("base_army_74", "第74集团军基地", 23.11, 114.42),
    army_ground("base_army_79", "第79集团军基地", 41.27, 123.17),
    army_ground("base_army_80", "第80集团军基地", 36.71, 119.16),
    army_ground("base_army_81", "第81集团军基地", 40.82, 114.88),
    army_ground("base_army_82", "第82集团军基地", 38.87, 115.46),
    army_ground("base_army_83", "第83集团军基地", 35.30, 113.93),
    # 火箭军基地
    rfind("base_rf_61", "火箭军61基地", 29.71, 118.34),
    rfind("base_rf_63", "火箭军63基地", 27.55, 110.00),
    rfind("base_rf_65", "火箭军65基地", 41.80, 123.43),
    rfind("base_rf_66", "火箭军66基地", 34.62, 112.45),
    rfind("base_rf_67", "火箭军67基地", 34.36, 107.24),
    # 空军机场
    airbase("base_af_jinan", "济南机场", 36.68, 116.98, 36, 3000, 0),
    airbase("base_af_zhengzhou", "郑州机场", 34.75, 113.62, 48, 3000, 0),
    airbase("base_af_wuhan", "武汉机场", 30.78, 114.21, 48, 3000, 0),
    airbase("base_af_changsha", "长沙机场", 28.23, 112.94, 40, 2800, 0),
    airbase("base_af_guangzhou", "广州机场", 23.13, 113.26, 48, 3000, 0),
    airbase("base_af_nanning", "南宁机场", 22.82, 108.37, 36, 2800, 0),
    airbase("base_af_xian", "西安机场", 34.34, 108.94, 48, 3000, 0),
    airbase("base_af_shenyang", "沈阳机场", 41.80, 123.43, 48, 3000, 0),
    airbase("base_af_changchun", "长春机场", 43.90, 125.32, 40, 2800, 0),
    airbase("base_af_taiyuan", "太原机场", 37.87, 112.55, 36, 2800, 0),
    airbase("base_af_hangzhou", "杭州机场", 30.27, 120.15, 40, 2800, 0),
    airbase("base_af_nanjing", "南京机场", 32.06, 118.80, 48, 3000, 0),
    # 海军基地
    naval("base_navy_xiamen", "厦门基地", 24.48, 118.09, 6, 1),
    naval("base_navy_shanghai", "上海基地", 31.23, 121.47, 8, 2, 1500000.0,
          500000.0),
    naval("base_navy_huludao", "葫芦岛基地", 40.71, 120.84, 6, 1),
    naval("base_navy_shantou", "汕头基地", 23.35, 116.70, 4, 0, 800000.0,
          300000.0),
    naval("base_navy_wenzhou", "温州基地", 28.00, 120.70, 4, 0, 800000.0,
          300000.0),
    # 雷达站
    radar_site("base_radar_xiamen", "厦门雷达站", 24.48, 118.09),
    radar_site("base_radar_haikou", "海口雷达站", 20.04, 110.34, 20.0),
    radar_site("base_radar_zhoushan", "舟山雷达站", 30.00, 122.10),
    radar_site("base_radar_zhanjiang", "湛江雷达站", 21.27, 110.35),
    # 防空阵地
    sam_site("base_sam_nanjing", "南京防空阵地", 32.06, 118.80),
    sam_site("base_sam_wuhan", "武汉防空阵地", 30.59, 114.30),
    sam_site("base_sam_xian", "西安防空阵地", 34.34, 108.94),
    sam_site("base_sam_dalian", "大连防空阵地", 38.92, 121.63),
    # 指挥所
    command_post("base_command_south", "南部战区指挥所", 23.13, 113.26, 250),
    command_post("base_command_north", "北部战区指挥所", 41.80, 123.43, 200),
    command_post("base_command_central", "中部战区指挥所", 39.90, 116.40, 250),
    # 仓库
    depot("base_depot_wuhan", "武汉仓库", 30.59, 114.30),
    depot("base_depot_zhengzhou", "郑州仓库", 34.75, 113.62),
    depot("base_depot_shenyang", "沈阳仓库", 41.80, 123.43),
    depot("base_depot_guangzhou", "广州仓库", 23.13, 113.26),
]

US_NEW = [
    airbase("base_yokota", "Yokota 空军基地", 35.75, 139.35, 72, 3350, 0,
            4000000.0, 1500000.0, "US", "USAF", US_SRC),
    airbase("base_osan", "Osan 空军基地", 37.09, 127.03, 72, 2740, 0,
            3500000.0, 1500000.0, "US", "USAF", US_SRC),
    airbase("base_kunsan", "Kunsan 空军基地", 35.90, 126.62, 48, 2740, 0,
            3000000.0, 1200000.0, "US", "USAF", US_SRC),
    mk_base("base_white_beach", "White Beach 基地", "naval_base", "US", "USN",
            26.30, 127.90,
            {"berths": 4, "drydocks": 0, "repair_level": 1,
             "fuel_kg": 500000.0, "ammo_kg": 200000.0}, US_SRC),
    airbase("base_futenma", "Futenma 陆战队航空站", 26.27, 127.72, 48, 2740,
            60, 2500000.0, 800000.0, "US", "USMC", US_SRC),
    mk_base("base_camp_butler", "Camp Butler", "ground_base", "US", "USMC",
            26.30, 127.78,
            {"garrison": 5000, "repair_level": 2, "fuel_kg": 1500000.0,
             "ammo_kg": 500000.0}, US_SRC),
    mk_base("base_camp_blaz", "Camp Blaz", "ground_base", "US", "USMC",
            13.50, 144.80,
            {"garrison": 3000, "repair_level": 2, "fuel_kg": 800000.0,
             "ammo_kg": 300000.0}, US_SRC),
    mk_base("base_camp_humphreys", "Camp Humphreys", "ground_base", "US", "USA",
            36.96, 127.03,
            {"garrison": 8000, "repair_level": 2, "fuel_kg": 2000000.0,
             "ammo_kg": 700000.0}, US_SRC),
    mk_base("base_camp_zama", "Camp Zama", "ground_base", "US", "USA",
            35.51, 139.39,
            {"garrison": 4000, "repair_level": 2, "fuel_kg": 1000000.0,
             "ammo_kg": 400000.0}, US_SRC),
    mk_base("base_usfk_hq", "USFK 指挥所", "command_post", "US", "USA",
            36.96, 127.03, {"staff": 500}, US_SRC),
]


def service_for_existing(base):
    nation = base.get("nation")
    cat = base.get("category")
    if base.get("service"):
        return
    if nation == "CN":
        mapping = {"airbase": "PLA Air Force", "naval_base": "PLA Navy",
                   "radar_site": "PLA Air Force", "sam_site": "PLA Air Force",
                   "command_post": "联合作战", "depot": "联合作战",
                   "missile_site": "PLA Rocket Force", "ground_base": "PLA Army"}
        base["service"] = mapping.get(cat, "PLA")
    else:
        mapping = {"airbase": "USAF", "naval_base": "USN",
                   "radar_site": "USAF", "sam_site": "USA",
                   "command_post": "USA", "depot": "USN",
                   "missile_site": "USA", "ground_base": "USA"}
        svc = mapping.get(cat, "US")
        if base.get("id") == "base_iwakuni":
            svc = "USMC"
        base["service"] = svc


def merge(path, new_bases):
    data = json.loads(path.read_text(encoding="utf-8"))
    for b in data:
        service_for_existing(b)
    have = {b.get("id") for b in data}
    added = 0
    for nb in new_bases:
        if nb["id"] not in have:
            data.append(nb)
            have.add(nb["id"])
            added += 1
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1),
                    encoding="utf-8")
    print(f"{path.name}: {len(data)}（新增 {added}）")


def main():
    merge(DATA / "bases_cn.json", CN_NEW)
    merge(DATA / "bases_us.json", US_NEW)


if __name__ == "__main__":
    main()
