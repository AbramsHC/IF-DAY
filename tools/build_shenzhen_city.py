#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成深圳市城市区域基础数据（2024 年官方统计口径）。

数据来源：
- 深圳市统计局《深圳统计年鉴 2025》：
  - 表 1-2 分区国土调查面积、人口及人口密度（2024）
  - 表 2-11 各区地区生产总值（2024）
  - 表 2-13 各区分行业增加值（2024）
  - 表 3-4 各区年末常住人口数（2018-2024）
- 民政部行政区划代码（查询日期 2026-12-30）：
  9 个正式行政区；大鹏新区为功能新区，深汕特别合作区为飞地统计单元。
- GB/T 2260-2007：用户提供的命名/代码参考；该版本只收录 2007 年 6 个旧区。
- 2017 年深圳市矿产资源规划附图（用户提供）：区域/地质参考，不进入本期 GDP 常数。

本脚本只生成城市区域数据，不接入游戏运行逻辑。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sim import protection

OUT = ROOT / "data" / "cities"

# 单位：GDP/产业增加值 = 万元；population = 万人；area = 平方公里。
# 数值来自《深圳统计年鉴 2025》（2024 年）。
REGIONS = [
    ("福田区", "440304", "district", 153.63, 78.66, 59488240, 32547, 6073801, 53381892),
    ("罗湖区", "440303", "district", 104.50, 78.80, 24785521, 3226, 1796207, 22986088),
    ("盐田区", "440308", "district", 21.69, 74.75, 6435454, 3665, 1026351, 5405438),
    ("南山区", "440305", "district", 184.44, 185.30, 95009746, 18512, 22892246, 72098988),
    ("宝安区", "440306", "district", 460.33, 391.05, 53004331, 13339, 27381970, 25609021),
    ("龙岗区", "440307", "district", 413.39, 388.18, 59012667, 12502, 37892745, 21107420),
    ("龙华区", "440309", "district", 254.46, 175.65, 31544455, 5477, 15316308, 16222670),
    ("坪山区", "440310", "district", 62.39, 166.31, 14437601, 14753, 10327881, 4094967),
    ("光明区", "440311", "district", 117.41, 155.38, 17213023, 20792, 11507244, 5684988),
    ("大鹏新区", None, "functional_new_district", 17.10, 295.76, 4666124, 7262, 3012327, 1646535),
    ("深汕特别合作区", None, "special_cooperation_zone", 9.61, 469.01, 2421536, 131638, 1865694, 424204),
]

CITY_TOTAL_POP_WAN = 1798.95
CITY_LAND_AREA_KM2 = 2458.85
CITY_AREA_DEFINITION = "国土调查面积（2024 年，包含深汕特别合作区）"
SOURCE_URL = (
    "https://tjj.sz.gov.cn/szstjjwzgkml/szstjjwzgkml/sjfb/tjnj/content/post_12647194.html"
)
YEARBOOK_PDF = (
    "https://tjj.sz.gov.cn/attachment/1/1753/1753070/12647194.pdf"
)

GEOLOGY_MAPS = [
    {"file": "5838562.jpg", "no": "附图 1", "title": "深圳市矿产资源分布图"},
    {"file": "5838558.jpg", "no": "附图 2", "title": "深圳市矿产资源开发利用现状图"},
    {"file": "5838554.jpg", "no": "附图 3", "title": "深圳市矿产资源调查评价和勘查规划图"},
    {"file": "5838551.jpg", "no": "附图 4", "title": "深圳市矿产资源开发利用与保护规划图"},
    {"file": "5838548.jpg", "no": "附图 5", "title": "深圳市地质环境保护与恢复治理规划图"},
]


def build() -> dict:
    facility_path = OUT / "cities_cn_shenzhen_facilities.json"
    candidate_facilities = json.loads(facility_path.read_text(encoding="utf-8"))
    facilities_by_region = {}
    key_areas_by_region = {}
    for facility in candidate_facilities:
        target = (key_areas_by_region if facility.get("kind") == "key_area"
                  else facilities_by_region)
        target.setdefault(facility["region_id"], []).append(facility)

    gdp_wan = sum(r[5] for r in REGIONS)
    sector_wan = {
        "primary": sum(r[6] for r in REGIONS),
        "secondary": sum(r[7] for r in REGIONS),
        "tertiary": sum(r[8] for r in REGIONS),
    }
    population = sum(r[3] for r in REGIONS)

    regions = []
    for (name, gb_code, region_type, pop_wan, area, gdp, primary,
         secondary, tertiary) in REGIONS:
        prefix = {
            "福田区": "futian", "罗湖区": "luohu", "盐田区": "yantian",
            "南山区": "nanshan", "宝安区": "baoan", "龙岗区": "longgang",
            "龙华区": "longhua", "坪山区": "pingshan", "光明区": "guangming",
            "大鹏新区": "dapeng", "深汕特别合作区": "shenshan",
        }[name]
        regions.append({
            "id": f"region_cn_shenzhen_{prefix}",
            "name": name,
            "category": "region",
            "gb_code": gb_code,
            "region_type": region_type,
            "map_visible": name != "深汕特别合作区",
            "population": int(round(pop_wan * 10000)),
            "land_area_km2": area,
            "gdp_cny": gdp * 10000,
            "sector_gva_cny": {
                "primary": primary * 10000,
                "secondary": secondary * 10000,
                "tertiary": tertiary * 10000,
            },
            "economic_impact_constants": {
                "gdp_share": round(gdp / gdp_wan, 6),
                "population_share": round(pop_wan / population, 6),
                "primary_share": round(primary / sector_wan["primary"], 6),
                "secondary_share": round(secondary / sector_wan["secondary"], 6),
                "tertiary_share": round(tertiary / sector_wan["tertiary"], 6),
            },
            "economic_impact_constants_role": "region_aggregate",
            "facilities": facilities_by_region.get(
                f"region_cn_shenzhen_{prefix}", []),
            "facility_status": (
                "candidate_list" if facilities_by_region.get(
                    f"region_cn_shenzhen_{prefix}") else "pending"),
            "key_areas": key_areas_by_region.get(
                f"region_cn_shenzhen_{prefix}", []),
            "key_area_status": (
                "candidate_list" if key_areas_by_region.get(
                    f"region_cn_shenzhen_{prefix}") else "pending"),
            "data_quality": {
                "population": "official",
                "land_area_km2": "official" if area is not None else "unavailable",
                "gdp": "official",
                "sector_gva": "official",
                "economic_impact_constants": "derived",
            },
        })

    city = {
        "id": "city_cn_shenzhen",
        "category": "city",
        "nation": "CN",
        "name": "深圳市",
        "name_en": "Shenzhen",
        "gb_code": "440300",
        "statistical_unit": "city",
        "reference_year": 2024,
        "currency": "CNY",
        "population": int(round(CITY_TOTAL_POP_WAN * 10000)),
        "land_area_km2": CITY_LAND_AREA_KM2,
        "area_definition": CITY_AREA_DEFINITION,
        "gdp_cny": gdp_wan * 10000,
        "sector_gva_cny": {
            "primary": sector_wan["primary"] * 10000,
            "secondary": sector_wan["secondary"] * 10000,
            "tertiary": sector_wan["tertiary"] * 10000,
        },
        "constant_definition": (
            "regions[].economic_impact_constants 是区域占深圳市对应总量的汇总份额（0-1）；"
            "gdp/population 为城市总量份额，primary/secondary/tertiary 为城市三次产业增加值份额。"
            "设施单位的常数应分配到设施层，且同一区域同一领域合计不超过区域汇总份额。"
        ),
        "hierarchy": ["city", "region", "facility_or_key_area"],
        "unit_kinds": ["facility", "key_area"],
        "unit_states": ["normal", "destroyed", "enemy_occupied"],
        "state_labels": {
            "normal": "正常",
            "destroyed": "损毁",
            "enemy_occupied": "敌方占领",
        },
        "state_effects": {
            "normal": {
                "owner_output": 1.0,
                "occupier_output": 0.0,
            },
            "destroyed": {
                "owner_output": 0.0,
                "occupier_output": 0.0,
            },
            "enemy_occupied": {
                "owner_output": 0.0,
                "occupier_output": 1.0,
            },
        },
        "facility_layer_status": "candidate_selection",
        "key_area_layer_status": "candidate_selection",
        "regions": regions,
        "sources": [
            {
                "id": "shenzhen_yearbook_2025",
                "title": "深圳统计年鉴 2025",
                "publisher": "深圳市统计局",
                "url": SOURCE_URL,
                "pdf": YEARBOOK_PDF,
                "reference_year": 2024,
                "tables": ["1-2", "2-11", "2-13", "3-4"],
                "accessed": "2026-12-30",
            },
            {
                "id": "mca_divisions",
                "title": "中华人民共和国行政区划代码（民政部）",
                "url": "https://dmfw.mca.gov.cn/",
                "note": "9 个正式行政区及代码；大鹏新区、深汕特别合作区不单列县级行政区代码。",
                "accessed": "2026-12-30",
            },
            {
                "id": "gbt2260_2007",
                "title": "GB/T 2260-2007 中华人民共和国行政区划代码（用户提供）",
                "note": "只收录 2007 年深圳 6 个旧区；现用代码以民政部/统计部门为准。",
            },
        ],
        "geology_reference": {
            "plan": "深圳市矿产资源规划（2017 年 12 月）附图 1-5",
            "publisher": "深圳市规划和国土资源委员会监制；深圳市岩土综合勘察设计有限公司编制",
            "scale": "1:100000",
            "note": "区域/矿产资源/地质环境参考；本期未把地质图换算成 GDP 常数。",
            "maps": GEOLOGY_MAPS,
        },
        "data_quality": {
            "population": "official",
            "land_area_km2": "official",
            "gdp": "official",
            "sector_gva": "official",
            "impact_constants": "derived",
        },
        "notes": [
            "层级为 城市 → 城市下属区域 → 区域内设施/重点区域；当前为官方规划图则候选名单，经济常数待分配。",
            "深圳官方全市 GDP、常住人口和国土调查面积（2024）包含深汕特别合作区；深汕在 2017 年地质规划附图中未单列。",
            "大鹏新区为功能新区，深汕特别合作区为飞地统计单元；二者无独立县级行政区划代码，gb_code 为空。",
            "2024 年分区域个别三次产业合计与 GDP 相差 1 万元，来自统计年鉴四舍五入；原始表值已保留。",
            "深圳统计年鉴 2025 的分区数据按当年价格计算，部分为初步核算数。",
        ],
        "version": "0.1",
        "status": "draft",
    }
    # 城市/区域/设施/重点区域都是地面设施防护对象。
    protection.ensure_protection(city)
    for region in city["regions"]:
        protection.ensure_protection(region)
        for unit in region["facilities"] + region["key_areas"]:
            protection.ensure_protection(unit)
    return city


def main() -> None:
    data = build()
    path = OUT / "cities_cn_shenzhen.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8", newline="\n")
    print(path)
    print("regions", len(data["regions"]), "gdp_cny", data["gdp_cny"],
          "population", data["population"])


if __name__ == "__main__":
    main()
