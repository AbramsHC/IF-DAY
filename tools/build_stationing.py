#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成全球正式编制表：把全部单位分配到基地（含全球扩展基地分遣队）。

输出：
    data/stationing.json
    docs/编制表.md
    docs/编制表.csv
"""

import csv
import json
import pathlib
import re
from collections import Counter, defaultdict

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
DOCS = ROOT / "docs"

SERVICE_MAP = {
    "PLA Air Force": "PLA Air Force",
    "PLA Army": "PLA Army",
    "PLA Navy": "PLA Navy",
    "PLA Rocket Force": "PLA Rocket Force",
    "US Air Force（美国空军）": "USAF",
    "US Army（美国陆军）": "USA",
    "US Navy（美国海军）": "USN",
    "US Marine Corps（美国海军陆战队）": "USMC",
    "US Space Force（美国太空军）": "USSF",
    "跨军种与联合": "Joint",
}
SERVICE_ORDER = ["PLA Navy", "PLA Air Force", "PLA Army", "PLA Rocket Force",
                 "USN", "USAF", "USMC", "USA", "USSF", "Joint"]
CAT_CN = {
    "carrier": "航母", "cruiser": "巡洋舰", "destroyer": "驱逐舰",
    "frigate": "护卫舰", "corvette": "轻型护卫舰", "missile_boat": "导弹艇",
    "amphibious": "两栖舰", "submarine": "潜艇",
    "auxiliary_supply": "综合补给舰", "hospital": "医院船",
    "salvage": "救捞船", "submarine_support": "潜艇支援舰",
    "minesweeper": "扫雷舰", "training": "训练舰",
    "fighter": "战斗机", "bomber": "轰炸机", "aew": "预警/巡逻机",
    "ew": "电子战机", "transport": "运输机", "tanker": "加油机",
    "trainer": "教练机", "uav": "无人机", "helicopter": "直升机",
    "ground_vehicle": "地面装备", "sam": "防空导弹", "coastal_battery": "岸防导弹",
}


def load_units():
    units = []
    for f in sorted(DATA.glob("units_*.json")):
        units.extend(json.loads(f.read_text(encoding="utf-8")))
    return units


def service_of(u):
    p = (u.get("roster_path") or "").split("/")
    raw = p[1] if len(p) > 1 else "?"
    return SERVICE_MAP.get(raw, raw)


COUNT_RE = re.compile(r"(\d[\d\s]*\d|\d)\s*(辆|艘|架|枚|套|门|部)")


def count_of(u):
    leaf = (u.get("roster_path") or "").split("/")[-1]
    m = COUNT_RE.search(leaf)
    if not m:
        return None
    return int(m.group(1).replace(" ", ""))


CN_NAVY = ["base_qingdao", "base_dalian", "base_zhoushan", "base_ningbo",
           "base_zhanjiang", "base_sanya", "base_woody", "base_navy_xiamen",
           "base_shantou", "base_navy_wenzhou", "base_huludao", "base_shanghai"]
CN_NAVY_AIR = ["base_qingdao", "base_sanya", "base_zhoushan", "base_zhanjiang"]
CN_AIRBASES = ["base_wuhu", "base_suixi", "base_anshan", "base_cangzhou",
               "base_anqing", "base_fuzhou", "base_shantou", "base_lingshui",
               "base_guilin", "base_af_jinan", "base_af_zhengzhou",
               "base_af_wuhan", "base_af_changsha", "base_af_guangzhou",
               "base_af_nanning", "base_af_xian", "base_af_shenyang",
               "base_af_changchun", "base_af_taiyuan", "base_af_hangzhou",
               "base_af_nanjing"]
CN_ARMY_BASES = ["base_army_71", "base_army_72", "base_army_73",
                 "base_army_74", "base_army_79", "base_army_80",
                 "base_army_81", "base_army_82", "base_army_83"]
CN_SAM_BASES = ["base_sam_shanghai", "base_sam_fuzhou", "base_sam_guangzhou",
                "base_sam_beijing", "base_sam_nanjing", "base_sam_wuhan",
                "base_sam_xian", "base_sam_dalian"]
CN_RADAR_BASES = ["base_radar_fuzhou", "base_radar_sanya", "base_radar_woody",
                  "base_radar_xiamen", "base_radar_haikou", "base_radar_zhoushan",
                  "base_radar_zhanjiang"]
CN_CMD_BASES = ["base_command_beijing", "base_command_east",
                "base_command_south", "base_command_north",
                "base_command_central"]
CN_DEPOT_BASES = ["base_depot_wuhan", "base_depot_zhengzhou",
                  "base_depot_shenyang", "base_depot_guangzhou"]
CN_RF_BASES = ["base_rf_61", "base_rf_63", "base_rf_65", "base_rf_66",
               "base_rf_67"]

US_AIRBASES = ["base_kadena", "base_misawa", "base_andersen", "base_clark",
               "base_yokota", "base_osan", "base_kunsan"]
US_NAVAL = ["base_yokosuka", "base_sasebo", "base_guam_naval", "base_subic",
            "base_white_beach"]
US_ARMY_BASES = ["base_camp_humphreys", "base_camp_zama"]
USMC_BASES = ["base_camp_butler", "base_camp_blaz"]
USMC_AIR = ["base_iwakuni", "base_futenma"]

# 个别基地的公开资料估算数量（不改变其他基地的原始大纲总数）。
KADENA_SOURCE = (
    "公开资料估算（2026-12，强敌口径）：18th Wing / 909 ARS / 961 AACS、"
    "82nd RS、353rd SOW、33rd RQS、USN 前沿与轮换单位；"
    "F-15EX 首批于 2026-11 到达，轮换数量按高档估算。"
)
YOKOSUKA_SOURCE = (
    "公开资料估算（2026-12，强敌口径）：第7舰队/第5航母打击群、"
    "DESRON 15 与横须贺母港舰艇；舰载机联队按实际驻岩国处理。"
)
IWAKUNI_SOURCE = (
    "公开资料估算（2026-12，强敌口径）：CVW-5 舰载机联队与"
    "USMC 岩国航空站单位；数量按高档估算。"
)
SASEBO_SOURCE = (
    "公开资料估算（2026-12，强敌口径）：佐世保两栖舰艇、"
    "扫雷舰艇与直升机分队；LHA/LPD/LSD 数量按高档估算。"
)
YOKOTA_SOURCE = (
    "公开资料估算（2026-12，强敌口径）：374th Airlift Wing、"
    "459th AS、21st SOS、4th RS；C-130J/CV-22B/C-12J/RQ-4 按高档估算。"
)
MISAWA_SOURCE = (
    "公开资料估算（2026-12，强敌口径）：35th Fighter Wing 常驻 F-35A；"
    "2026-03 首批永久部署，按满编约 48 架估算；F-15C/D 已不在三泽。"
)
ANDERSEN_SOURCE = (
    "公开资料估算（2026-12，强敌口径）：36th Wing、Bomber Task Force 轮换、"
    "KC-135 加油分遣、THAAD 与运输机前沿存在；B-21/民兵 III/哨兵不驻安德森。"
)
OSAN_SOURCE = (
    "公开资料估算（2026-12，强敌口径）：51st Fighter Wing F-16、5th RS U-2、"
    "F-15E 轮换、IFPC；T-38C/T-7A 暂不列为奥斯安常驻。"
)
GUAM_NAVAL_SOURCE = (
    "公开资料估算（2026-12，强敌口径）：Submarine Squadron 15 的攻击核潜艇、"
    "潜艇支援舰；航母/两栖舰/战略核潜艇不驻阿普拉港。"
)
CLARK_SOURCE = (
    "公开资料估算（2026-12，强敌口径）：克拉克轮换/演习前沿存在："
    "MQ-9、Cope Thunder 的 F-22A、Balikatan 的 C-130J、KC-135/C-17 支援分遣。"
)
FUTENMA_SOURCE = (
    "公开资料估算（2026-12，强敌口径）：1st MAW/MAG-36 的 MV-22B、CH-53E、"
    "AH-1Z/UH-1Y 与 VMU-3 MQ-9A；F-35C/AV-8B/CH-53K 不驻普天间。"
)
ZAMA_SOURCE = (
    "公开资料估算（2026-12，强敌口径）：US Army Japan/I Corps (Forward)、"
    "U.S. Army Aviation Battalion Japan 的 UH-60M/UH-72A 及运营支援 C-12J；"
    "装甲/炮兵/中程无人机不驻座间。"
)
HUMPHREYS_SOURCE = (
    "公开资料估算（2026-12，强敌口径）：8th Army/2nd Infantry Division、"
    "2nd Combat Aviation Brigade、rotational ABCT 与 210th Field Artillery Brigade；"
    "除现役 M1A2/M2A4/M109A7/M270A2/HIMARS 外，旧型装备置 0。"
)
WUHU_SOURCE = (
    "公开资料估算（2026-12，强敌口径）：9th Fighter Brigade / J-20A；"
    "J-20S、攻击-11、无侦-10 尚未确认驻芜湖，置 0；场务/发动机/伞救保障保留。"
)
SUIXI_SOURCE = (
    "公开资料估算（2026-12，强敌口径）：6th Air Brigade / J-16；"
    "苏-35SK 按全部 24 架驻遂溪估算；J-16D 按 8 架电子战型估算；重复的 j16d_ew 置 0。"
)
ANQING_SOURCE = (
    "公开资料估算（2026-12，强敌口径）：10th Bomber Division / H-6K；"
    "H-6N 当前驻桂林；H-5/H-6/H-6G/轰油-6/J-8F/无侦-5 置 0；保留高新、直-8K 与保障分队。"
)
LINGSHUI_SOURCE = (
    "公开资料估算（2026-12，强敌口径）：南海方向海军航空兵基地；"
    "H-6J 24、KJ-500 8、KJ-500A 4；兵种元数据仍按现有 PLA Air Force 归类。"
)
ARMY71_SOURCE = (
    "公开资料估算（2026-12，强敌口径）：第71集团军（东部战区，徐州）；"
    "99A/96B/04A 重装合成、PHL-191/PLZ-07 炮兵、HQ-17 防空、Z-10/GJ-2；DF-11A 转封存。"
)
ARMY75_SOURCE = (
    "公开资料估算（2026-12，强敌口径）：第75集团军（南部战区，昆明）；"
    "15/96B/04A/08 合成、PCL-181/PHL-191 炮兵、HQ-17、Z-10/Z-20、GJ-2。"
)
ARMY76_SOURCE = (
    "公开资料估算（2026-12，强敌口径）：第76集团军（西部战区，西宁）；"
    "15/96B/04A 合成、PCL-181/PHL-191/PLZ-07 炮兵、HQ-17、Z-10/Z-20、BZK-005。"
)
ARMY77_SOURCE = (
    "公开资料估算（2026-12，强敌口径）：第77集团军（西部战区，成都）；"
    "99A/96A/04A 合成、PHL-191/PLZ-05A 炮兵、HQ-17、Z-10A/Z-20、GJ-2。"
)
ARMY78_SOURCE = (
    "公开资料估算（2026-12，强敌口径）：第78集团军（北部战区，哈尔滨）；"
    "99A/96B/04A/08 合成、PHL-191/PCL-181/PLZ-05A 炮兵、HQ-17、Z-10/Z-20、GJ-2。"
)
BASE_SOURCES = {
    "base_kadena": KADENA_SOURCE,
    "base_yokosuka": YOKOSUKA_SOURCE,
    "base_iwakuni": IWAKUNI_SOURCE,
    "base_sasebo": SASEBO_SOURCE,
    "base_yokota": YOKOTA_SOURCE,
    "base_misawa": MISAWA_SOURCE,
    "base_andersen": ANDERSEN_SOURCE,
    "base_osan": OSAN_SOURCE,
    "base_guam_naval": GUAM_NAVAL_SOURCE,
    "base_clark": CLARK_SOURCE,
    "base_futenma": FUTENMA_SOURCE,
    "base_camp_zama": ZAMA_SOURCE,
    "base_camp_humphreys": HUMPHREYS_SOURCE,
    "base_wuhu": WUHU_SOURCE,
    "base_suixi": SUIXI_SOURCE,
    "base_anqing": ANQING_SOURCE,
    "base_lingshui": LINGSHUI_SOURCE,
    "base_army_71": ARMY71_SOURCE,
    "base_army_75": ARMY75_SOURCE,
    "base_army_76": ARMY76_SOURCE,
    "base_army_77": ARMY77_SOURCE,
    "base_army_78": ARMY78_SOURCE,
}

BASE_COUNT_OVERRIDES = {
    ("base_kadena", "f15ex"): 4,
    ("base_kadena", "f22a"): 24,
    ("base_kadena", "f35a"): 24,
    ("base_kadena", "f15e_kadena"): 12,
    ("base_kadena", "f16cd_kadena"): 12,
    ("base_kadena", "kc135rt"): 18,
    ("base_kadena", "e3"): 5,
    ("base_kadena", "rc135"): 5,
    ("base_kadena", "e7"): 2,
    ("base_kadena", "ac130j"): 4,
    ("base_kadena", "p8a"): 6,
    ("base_kadena", "mq4c"): 4,
    ("base_kadena", "hh60w"): 8,
    # Yokosuka: surface force, CVW-5 is based at Iwakuni.
    ("base_yokosuka", "cvn68"): 1,
    ("base_yokosuka", "cg47"): 1,
    ("base_yokosuka", "ddg_flight1"): 1,
    ("base_yokosuka", "ddg_flight2a_yokosuka"): 10,
    ("base_yokosuka", "ddg1000"): 0,
    # Iwakuni: CVW-5 + USMC fixed wing / transports.
    ("base_iwakuni", "f18e"): 24,
    ("base_iwakuni", "ea18g"): 6,
    ("base_iwakuni", "f35c"): 12,
    ("base_iwakuni", "e2d"): 5,
    ("base_iwakuni", "cmv22b"): 4,
    ("base_iwakuni", "mh60r"): 6,
    ("base_iwakuni", "mh60s_iwakuni"): 4,
    ("base_iwakuni", "f35b"): 16,
    ("base_iwakuni", "kc130j_usmc"): 12,
    # Sasebo: amphibious ships, MCM and helicopter detachments.
    ("base_sasebo", "lha6"): 1,
    ("base_sasebo", "lhd1"): 0,
    ("base_sasebo", "lpd17_sasebo"): 2,
    ("base_sasebo", "lsd41_sasebo"): 2,
    ("base_sasebo", "ddg_flight2a"): 2,
    ("base_sasebo", "mcm_avenger"): 4,
    ("base_sasebo", "mh53e"): 4,
    ("base_sasebo", "mh60s"): 4,
    # Yokota: airlift, special operations tiltrotor, OSA transport and RQ-4.
    ("base_yokota", "c130j"): 16,
    ("base_yokota", "cv22b"): 8,
    ("base_yokota", "c12j"): 4,
    ("base_yokota", "rq4"): 4,
    ("base_yokota", "kc46a"): 0,
    ("base_yokota", "mc130j"): 0,
    ("base_yokota", "t6a"): 0,
    # Misawa: F-35A permanent fleet; F-15C/D no longer based there.
    ("base_misawa", "f35a_misawa"): 48,
    ("base_misawa", "f15cd"): 0,
    # Andersen: bomber/tanker rotations and THAAD; no ICBMs or B-21.
    ("base_andersen", "b1b"): 4,
    ("base_andersen", "b2a"): 2,
    ("base_andersen", "b52h"): 6,
    ("base_andersen", "b21"): 0,
    ("base_andersen", "c17a"): 4,
    ("base_andersen", "c5m"): 2,
    ("base_andersen", "kc135rt_andersen"): 4,
    ("base_andersen", "minuteman3"): 0,
    ("base_andersen", "sentinel"): 0,
    ("base_andersen", "thaad"): 1,
    # Osan: F-16 wing, U-2 detachment, F-15E rotation, IFPC; no T-38/T-7A.
    ("base_osan", "f15e"): 24,
    ("base_osan", "f16cd_osan"): 24,
    ("base_osan", "u2"): 4,
    ("base_osan", "t38c"): 0,
    ("base_osan", "t7a"): 0,
    ("base_osan", "ifpc"): 1,
    # Guam naval: Submarine Squadron 15 and tender; no carrier/amphib/SSBN/SSGN.
    ("base_guam_naval", "cvn78"): 0,
    ("base_guam_naval", "ddg_flight3"): 0,
    ("base_guam_naval", "lcs_independence"): 0,
    ("base_guam_naval", "lpd17"): 0,
    ("base_guam_naval", "lsd41"): 0,
    ("base_guam_naval", "ssbn726"): 0,
    ("base_guam_naval", "ssgn726"): 0,
    ("base_guam_naval", "ssn21"): 0,
    ("base_guam_naval", "ssn688"): 4,
    ("base_guam_naval", "ssn774"): 2,
    ("base_guam_naval", "ssn774_b3"): 1,
    ("base_guam_naval", "sub_tender_land"): 2,
    # Clark: rotational/exercise presence.
    ("base_clark", "mq9"): 4,
    ("base_clark", "f22a_clark"): 4,
    ("base_clark", "c130j_clark"): 4,
    ("base_clark", "kc135rt_clark"): 2,
    ("base_clark", "c17a_clark"): 2,
    # Futenma: MAG-36 tiltrotor/helicopter/UAV; no F-35C/AV-8B/CH-53K.
    ("base_futenma", "mv22b"): 24,
    ("base_futenma", "ch53e"): 12,
    ("base_futenma", "ah1z"): 12,
    ("base_futenma", "uh1y"): 12,
    ("base_futenma", "mq9a"): 8,
    ("base_futenma", "f35c_usmc"): 0,
    ("base_futenma", "av8b"): 0,
    ("base_futenma", "ch53k"): 0,
    # Camp Zama: USARJ HQ / aviation battalion; no armor/artillery/medium UAV.
    ("base_camp_zama", "uh60m_zama"): 8,
    ("base_camp_zama", "uh72a"): 4,
    ("base_camp_zama", "c12j_zama"): 2,
    ("base_camp_zama", "avenger"): 1,
    ("base_camp_zama", "ampv"): 0,
    ("base_camp_zama", "m1a1_a2_reserve"): 0,
    ("base_camp_zama", "m1a2_sepv2"): 0,
    ("base_camp_zama", "m2a3"): 0,
    ("base_camp_zama", "m3a2_a3"): 0,
    ("base_camp_zama", "switchblade"): 0,
    ("base_camp_zama", "tow"): 0,
    # Camp Humphreys: 2ID/2CAB/rotational ABCT/210th FA Bde; strong posture.
    ("base_camp_humphreys", "ah64e"): 24,
    ("base_camp_humphreys", "uh60m"): 30,
    ("base_camp_humphreys", "ch47f"): 12,
    ("base_camp_humphreys", "mq1c"): 12,
    ("base_camp_humphreys", "rq20"): 18,
    ("base_camp_humphreys", "rq11"): 18,
    ("base_camp_humphreys", "m1a2_sepv3"): 58,
    ("base_camp_humphreys", "m2a4"): 87,
    ("base_camp_humphreys", "stryker_m1126"): 100,
    ("base_camp_humphreys", "m1127"): 30,
    ("base_camp_humphreys", "m1134"): 27,
    ("base_camp_humphreys", "m113a3"): 30,
    ("base_camp_humphreys", "m109a7"): 18,
    ("base_camp_humphreys", "m270a2"): 18,
    ("base_camp_humphreys", "m142_himars"): 18,
    ("base_camp_humphreys", "m777"): 18,
    ("base_camp_humphreys", "m119"): 18,
    ("base_camp_humphreys", "m120_m121"): 18,
    ("base_camp_humphreys", "javelin_atgm"): 24,
    ("base_camp_humphreys", "stinger_manpads"): 24,
    ("base_camp_humphreys", "hellfire_team"): 0,
    ("base_camp_humphreys", "m109a6"): 0,
    ("base_camp_humphreys", "m1128"): 0,
    ("base_camp_humphreys", "m1135"): 0,
    ("base_camp_humphreys", "m1a1_sa"): 0,
    ("base_camp_humphreys", "m2a2_ods"): 0,
    ("base_camp_humphreys", "mh60_sof"): 0,
    ("base_camp_humphreys", "tow"): 0,
    # Wuhu: 9th Fighter Brigade J-20A; future/other aircraft not based there.
    ("base_wuhu", "j20_late"): 0,
    ("base_wuhu", "j20a_wuhu"): 32,
    ("base_wuhu", "j20s"): 0,
    ("base_wuhu", "gj11"): 0,
    ("base_wuhu", "wz10"): 0,
    ("base_wuhu", "z20_af"): 0,
    ("base_wuhu", "af_airfield_service"): 1,
    ("base_wuhu", "af_engine_repair"): 1,
    ("base_wuhu", "af_para_rescue"): 1,
    # Suixi: 6th Air Brigade J-16/Su-35SK/J-16D; duplicate EW template zeroed.
    ("base_suixi", "j16"): 32,
    ("base_suixi", "su35sk"): 24,
    ("base_suixi", "j16d"): 8,
    ("base_suixi", "j16d_ew"): 0,
    # Anqing: 10th Bomber Division H-6K; old bomber types and H-6N (Guilin) zeroed.
    ("base_anqing", "h6k"): 32,
    ("base_anqing", "h6n"): 0,
    ("base_anqing", "h6"): 0,
    ("base_anqing", "h6g"): 0,
    ("base_anqing", "h5"): 0,
    ("base_anqing", "hy6"): 0,
    ("base_anqing", "j8f"): 0,
    ("base_anqing", "wz5"): 0,
    ("base_anqing", "gaoxin"): 1,
    ("base_anqing", "z8k"): 2,
    ("base_anqing", "af_aviation_supply"): 1,
    ("base_anqing", "af_runway_repair"): 1,
    # Lingshui: PLANAF H-6J/KJ-500/KJ-500A; strong posture.
    ("base_lingshui", "h6j"): 24,
    ("base_lingshui", "kj500"): 8,
    ("base_lingshui", "kj500a"): 4,
    # 71st Group Army rewrite: modern heavy combined arms, no DF-11A.
    ("base_army_71", "a_99a_71"): 56,
    ("base_army_71", "a_96b"): 84,
    ("base_army_71", "a_04a"): 168,
    ("base_army_71", "a_phl191_370"): 24,
    ("base_army_71", "a_phl191_750_71"): 12,
    ("base_army_71", "a_plz07"): 36,
    ("base_army_71", "a_hq17_71"): 24,
    ("base_army_71", "a_z10"): 24,
    ("base_army_71", "a_gj2"): 12,
    ("base_army_71", "a_comm_jammer"): 8,
    ("base_depot_wuhan", "a_df11a"): 0,
}

EXPLICIT = {
    # ---------- CN Navy ----------
    "cv_001": "base_qingdao", "cv_002": "base_sanya", "cv_003": "base_zhoushan",
    "ddg_055": "base_qingdao", "ddg_055_b1": "base_zhoushan",
    "ddg_055_b2": "base_sanya", "ddg_052d": "base_zhoushan",
    "ddg_052dl": "base_zhanjiang", "ddg_052c": "base_ningbo",
    "ddg_051c": "base_qingdao", "ddg_051b": "base_zhanjiang",
    "ddg_052b": "base_zhanjiang", "ddg_956e": "base_ningbo",
    "ddg_052": "base_zhanjiang", "ddg_051": "base_qingdao",
    "ddg_07": "base_dalian",
    "ffg_054a": "base_zhoushan", "ffg_054a_b1": "base_zhoushan",
    "ffg_054a_b2": "base_zhanjiang", "ffg_054a_b3": "base_navy_shanghai",
    "ffg_054a_b4": "base_shantou", "ffg_054b": "base_zhoushan",
    "ffg_056a": "base_navy_xiamen", "ffg_053h3": "base_navy_wenzhou",
    "ffg_053h2": "base_shantou", "ffg_65": "base_qingdao",
    "lha_075": "base_zhanjiang", "lha_075_b1": "base_zhanjiang",
    "lha_075_b2": "base_sanya", "lha_076": "base_zhoushan",
    "lpd_071": "base_sanya", "lsd_072a": "base_zhanjiang",
    "lsd_072iii": "base_zhanjiang", "lsd_072": "base_qingdao",
    "lsm_073a": "base_mischief", "lc_074a": "base_fiery_cross",
    "lcac_726": "base_zhanjiang", "lcac_958": "base_zhanjiang",
    "ssbn_094": "base_sanya", "ssbn_094a": "base_sanya",
    "ssbn_096": "base_sanya", "ssn_093": "base_sanya",
    "ssn_093a": "base_sanya", "ssn_093b": "base_sanya",
    "ssn_091": "base_qingdao", "ssbn_092": "base_sanya",
    "ssb_032": "base_dalian", "ssk_039a": "base_zhoushan",
    "ssk_039b": "base_zhanjiang", "ssk_039c": "base_woody",
    "ssk_039": "base_dalian", "ssk_kilo": "base_qingdao",
    "ssk_035": "base_dalian", "ssk_033": "base_navy_huludao",
    "j_15": "base_qingdao", "j_15t": "base_sanya", "j_15d": "base_zhoushan",
    "j_35": "base_zhoushan", "kj_600": "base_zhoushan",
    "z_20f": "base_sanya", "z_18": "base_zhanjiang",
    "z_9d": "base_qingdao", "z_9c": "base_sanya", "ka_28": "base_qingdao",
    "spl_901": "base_qingdao", "spl_903": "base_zhoushan",
    "spl_903a": "base_zhanjiang", "spl_904": "base_navy_xiamen",
    "spl_904ab": "base_navy_xiamen", "spl_908": "base_zhanjiang",
    "hsp_peace": "base_zhoushan", "hsp_920": "base_zhanjiang",
    "sal_tug": "base_zhanjiang", "sal_dsrv": "base_sanya",
    "ssp_926": "base_sanya", "msv_082ii": "base_zhoushan",
    "msv_529": "base_navy_xiamen", "msv_082": "base_shantou",
    "trn_zhenghe": "base_dalian", "trn_qijiguang": "base_qingdao",
    "coastal_yj_62": "base_navy_xiamen", "coastal_yj_12b": "base_navy_shantou",
    "coastal_yj_8": "base_navy_wenzhou", "coastal_hy_2": "base_qingdao",
    "n_radar_346": "base_zhoushan", "n_radar_346a": "base_qingdao",
    "n_radar_346b": "base_sanya", "n_combat_system": "base_qingdao",
    "n_all_force_dl": "base_zhoushan", "n_cec": "base_qingdao",
    "n_esm": "base_zhoushan", "n_ecm": "base_qingdao",
    "n_chaff": "base_zhanjiang", "n_hull_sonar": "base_zhoushan",
    "n_towed_sonar": "base_sanya", "n_yaogan": "base_zhoushan",
    "n_haiyang": "base_sanya",
    "missileboat_022": "base_navy_shantou", "missileboat_037ii": "base_navy_xiamen",
    "missileboat_021": "base_navy_wenzhou", "missileboat_024": "base_navy_xiamen",
    # ---------- CN Air Force ----------
    "j20_early": "base_anshan", "j20_late": "base_wuhu",
    "j20a": "base_anshan", "j20a_wuhu": "base_wuhu", "j20s": "base_wuhu",
    "j35a": "base_fuzhou",
    "j16": "base_suixi", "j10c": "base_fuzhou", "j10b": "base_af_changsha",
    "j10a": "base_af_wuhan", "j10s": "base_af_wuhan", "j11b": "base_af_shenyang",
    "j11bs": "base_af_shenyang", "j11bg": "base_af_jinan",
    "j11a": "base_af_changchun", "su35sk": "base_suixi",
    "su30mkk": "base_guilin", "jh7a": "base_shantou",
    "jh7aii": "base_shantou", "j8f": "base_anqing", "j7g": "base_af_hangzhou",
    "jh7": "base_af_xian", "q5": "base_guilin", "j7e": "base_af_nanning",
    "j7": "base_af_nanning", "j8b": "base_af_nanjing", "j8": "base_af_guangzhou",
    "j6": "base_af_taiyuan", "j5": "base_af_taiyuan",
    "j16d": "base_suixi", "j16d_ew": "base_suixi", "y9g": "base_guilin",
    "y9_ew": "base_guilin", "gaoxin": "base_anqing",
    "h6k": "base_anqing", "h6n": "base_guilin", "h6j": "base_lingshui",
    "h6g": "base_anqing", "h6": "base_anqing", "h5": "base_anqing",
    "y20_base": "base_af_wuhan", "y20a": "base_af_wuhan",
    "y9": "base_af_zhengzhou", "y8": "base_af_wuhan",
    "il76": "base_af_zhengzhou", "y7": "base_af_taiyuan",
    "y5": "base_af_taiyuan", "yy20": "base_af_wuhan", "hy6": "base_anqing",
    "kj500": "base_lingshui", "kj500a": "base_lingshui",
    "kj2000": "base_cangzhou", "kj200": "base_af_zhengzhou",
    "cj6": "base_af_changchun", "jj8": "base_af_changchun",
    "jj10": "base_af_shenyang", "jj9": "base_af_jinan",
    "jj7": "base_af_zhengzhou", "jj6": "base_af_taiyuan",
    "wz7": "base_guilin", "wz10": "base_wuhu", "wz8": "base_guilin",
    "gj11": "base_wuhu", "gj2": "base_shantou", "wz5": "base_anqing",
    "z8k": "base_anqing", "z20_af": "base_wuhu", "mi171": "base_guilin",
    "af_sar_helo": "base_fuzhou",
    "sam_hq9b": "base_sam_fuzhou", "sam_s400": "base_sam_beijing",
    "sam_hq22": "base_sam_guangzhou", "sam_hq12": "base_sam_shanghai",
    "sam_hq9": "base_sam_nanjing", "sam_hq6a": "base_sam_wuhan",
    "sam_s300": "base_sam_xian", "sam_hq2": "base_sam_dalian",
    "zbd03": "base_af_wuhan", "airborne_assault": "base_af_zhengzhou",
    "af_runway_repair": "base_anqing", "af_airfield_service": "base_wuhu",
    "af_aviation_supply": "base_anqing", "af_engine_repair": "base_wuhu",
    "af_radar_fixed": "base_radar_fuzhou",
    "af_radar_mobile": "base_radar_sanya",
    "af_weather_radar": "base_radar_xiamen",
    "af_weather_sat": "base_radar_haikou",
    "af_para_rescue": "base_wuhu", "af_ylc8b": "base_radar_fuzhou",
    "af_jy27a": "base_radar_sanya", "af_ylc2v": "base_radar_woody",
    "af_command_post": "base_command_east",
    "af_satcom": "base_command_north", "af_datalink": "base_command_central",
    "af_ground_jam": "base_radar_zhoushan",
    "af_ground_esm": "base_radar_zhanjiang",
    # ---------- CN Army ----------
    "a_99a": "base_army_81", "a_99a2": "base_army_82", "a_99": "base_army_81",
    "a_99b": "base_army_82", "a_100": "base_army_79", "a_96b": "base_army_71",
    "a_99a_71": "base_army_71",
    "a_96a": "base_army_72", "a_96": "base_army_73", "a_15": "base_army_74",
    "a_88": "base_army_80", "a_59": "base_army_83", "a_79": "base_army_79",
    "a_69": "base_army_83", "a_62": "base_army_73", "a_63": "base_army_73",
    "a_04a": "base_army_71", "a_04": "base_army_72", "a_08": "base_army_83",
    "a_89ifv": "base_army_79", "a_86": "base_army_80",
    "a_89apc": "base_army_81", "a_92": "base_army_74",
    "a_63apc": "base_army_83", "a_plz05": "base_army_82",
    "a_plz05a": "base_army_81", "a_plz07": "base_army_71",
    "a_plz89": "base_army_72", "a_plz83": "base_army_83",
    "a_pcl181": "base_army_74", "a_pll09": "base_army_73",
    "a_pll05": "base_army_80", "a_66_152": "base_army_83",
    "a_59_130": "base_army_80", "a_83_122": "base_army_82",
    "a_54_122": "base_army_81", "a_phl191_370": "base_army_71",
    "a_phl191_750": "base_army_72", "a_phl191_750_71": "base_army_71",
    "a_phl03": "base_army_73",
    "a_phl11": "base_army_74", "a_89_122_rocket": "base_army_83",
    "a_81_122_rocket": "base_army_80", "a_63_107_rocket": "base_army_81",
    "a_df11a": "base_depot_wuhan", "a_df15b": "base_army_72",
    "a_df16": "base_army_73", "a_df16a": "base_army_74",
    "a_df11": "base_army_79", "a_hj10": "base_army_81",
    "a_hj12": "base_army_82", "a_hj9": "base_army_83", "a_hj8": "base_army_80",
    "a_hj73": "base_army_79", "a_hq17": "base_sam_beijing",
    "a_hq17_71": "base_army_71",
    "a_hq17a": "base_sam_nanjing", "a_hq16a": "base_sam_fuzhou",
    "a_hq16b": "base_sam_shanghai", "a_hq7b": "base_sam_guangzhou",
    "a_pgz09": "base_sam_wuhan", "a_pgz95": "base_sam_xian",
    "a_hq2": "base_sam_dalian", "a_hq61": "base_sam_wuhan",
    "a_z10": "base_army_71", "a_z10a": "base_army_72", "a_z19": "base_army_73",
    "a_z20": "base_army_74", "a_z8g": "base_army_79", "a_z8l": "base_army_80",
    "a_z9wz": "base_army_81", "a_mi171": "base_army_82",
    "a_mi8": "base_army_83", "a_z5": "base_army_83",
    "a_gj2": "base_army_71", "a_ch4": "base_army_72", "a_ch5": "base_army_73",
    "a_bzk005": "base_army_74",
    # ---------- CN Rocket Force ----------
    "rf_df41": "base_rf_65", "rf_df31ag": "base_rf_65",
    "rf_df31a": "base_rf_66", "rf_df31": "base_rf_66",
    "rf_df5b": "base_rf_66", "rf_df5c": "base_rf_66",
    "rf_df5a": "base_rf_66", "rf_df5": "base_rf_66",
    "rf_df4": "base_rf_67", "rf_df3": "base_rf_67", "rf_df2": "base_rf_67",
    "rf_df26": "base_rf_61", "rf_df26b": "base_rf_63",
    "rf_df17": "base_rf_61", "rf_df21d": "base_rf_61",
    "rf_df21c": "base_rf_63", "rf_df21": "base_rf_63",
    "rf_df16": "base_rf_61", "rf_df16a": "base_rf_63",
    "rf_df15b": "base_rf_61", "rf_df11a": "base_rf_63",
    "rf_df15": "base_rf_66", "rf_df11": "base_rf_66",
    "rf_cj10": "base_rf_61", "rf_cj10a": "base_rf_63",
    "rf_cj100": "base_rf_63", "rf_cj20": "base_rf_66",
    "rf_command_post": "base_command_beijing", "rf_command_net": "base_rf_66",
    "rf_silo": "base_rf_67", "rf_road_mobile": "base_rf_61",
    "rf_rail_mobile": "base_rf_66", "rf_tel": "base_rf_63",
    "rf_loader": "base_rf_65", "rf_nuke_storage": "base_rf_67",
    "rf_conv_warhead": "base_rf_66", "rf_ttc": "base_rf_61",
    # ---------- US Air Force ----------
    "f22a": "base_kadena", "f35a": "base_kadena", "f15e": "base_osan",
    "f15ex": "base_kadena", "f15cd": "base_misawa", "f16cd": "base_kunsan",
    "f16cd_osan": "base_osan",
    "f35a_misawa": "base_misawa",
    "f15e_kadena": "base_kadena", "f16cd_kadena": "base_kadena",
    "b52h": "base_andersen", "b1b": "base_andersen", "b2a": "base_andersen",
    "b21": "base_andersen", "ac130j": "base_kadena",
    "c17a": "base_andersen", "c5m": "base_andersen", "c130j": "base_yokota",
    "c12j": "base_yokota", "c12j_zama": "base_camp_zama",
    "mc130j": "base_yokota", "cv22b": "base_yokota",
    "kc46a": "base_yokota", "kc135rt": "base_kadena",
    "kc135rt_andersen": "base_andersen",
    "e3": "base_kadena", "e7": "base_kadena", "rc135": "base_kadena",
    "hh60w": "base_kadena",
    "u2": "base_osan", "mq9": "base_clark", "rq4": "base_yokota",
    "f22a_clark": "base_clark", "c130j_clark": "base_clark",
    "kc135rt_clark": "base_clark", "c17a_clark": "base_clark",
    "t6a": "base_yokota", "t38c": "base_osan", "t7a": "base_osan",
    "minuteman3": "base_andersen", "sentinel": "base_andersen",
    # ---------- US Army ----------
    "patriot_pac3": "base_usfk_hq", "thaad": "base_andersen",
    "ifpc": "base_osan", "stinger_manpads": "base_camp_humphreys",
    "avenger": "base_camp_zama", "ah64e": "base_camp_humphreys",
    "uh60m": "base_camp_humphreys", "uh60m_zama": "base_camp_zama",
    "ch47f": "base_camp_humphreys",
    "uh72a": "base_camp_zama", "mh60_sof": "base_camp_humphreys",
    "mq1c": "base_camp_humphreys", "rq11": "base_camp_humphreys",
    "rq20": "base_camp_humphreys", "switchblade": "base_camp_zama",
    "m109a7": "base_camp_humphreys", "m1127": "base_camp_humphreys",
    "m1134": "base_camp_humphreys", "m120_m121": "base_camp_humphreys",
    "m142_himars": "base_camp_humphreys", "m777": "base_camp_humphreys",
    "m109a6": "base_camp_humphreys", "m1128": "base_camp_humphreys",
    "m270a2": "base_camp_humphreys",
    "m1a2_sepv3": "base_camp_humphreys", "m2a4": "base_camp_humphreys",
    "stryker_m1126": "base_camp_humphreys", "m113a3": "base_camp_humphreys",
    "m119": "base_camp_humphreys", "javelin_atgm": "base_camp_humphreys",
    "m1135": "base_camp_humphreys", "tow": "base_camp_humphreys",
    "hellfire_team": "base_camp_humphreys", "m1a1_sa": "base_camp_humphreys",
    "m2a2_ods": "base_camp_humphreys",
    "m1a2_sepv2": "base_camp_zama", "m1a1_a2_reserve": "base_camp_zama",
    "m2a3": "base_camp_zama", "m3a2_a3": "base_camp_zama",
    "ampv": "base_camp_zama",
    # ---------- US Navy ----------
    "cvn68": "base_yokosuka", "cvn78": "base_guam_naval",
    "ddg_flight1": "base_yokosuka", "ddg_flight2a": "base_sasebo",
    "ddg_flight2a_yokosuka": "base_yokosuka",
    "ddg_flight3": "base_guam_naval", "ddg1000": "base_yokosuka",
    "cg47": "base_yokosuka", "ffg62": "base_subic",
    "lcs_freedom": "base_white_beach", "lcs_independence": "base_guam_naval",
    "ssn774": "base_guam_naval", "ssn774_b3": "base_guam_naval",
    "ssn688": "base_guam_naval", "ssn21": "base_guam_naval",
    "sub_tender_land": "base_guam_naval",
    "ssbn726": "base_guam_naval", "ssgn726": "base_guam_naval",
    "lha6": "base_sasebo", "lhd1": "base_sasebo",
    "lpd17": "base_guam_naval", "lsd41": "base_guam_naval",
    "lpd17_sasebo": "base_sasebo", "lsd41_sasebo": "base_sasebo",
    "mcm_avenger": "base_sasebo",
    "f18e": "base_iwakuni", "ea18g": "base_iwakuni",
    "f35c": "base_iwakuni", "e2d": "base_iwakuni",
    "mh60r": "base_iwakuni", "mh60s": "base_sasebo",
    "mh60s_iwakuni": "base_iwakuni", "cmv22b": "base_iwakuni",
    "p8a": "base_kadena",
    "mq4c": "base_kadena", "mh53e": "base_sasebo",
    # ---------- USMC ----------
    "f35b": "base_iwakuni", "f35c_usmc": "base_futenma",
    "av8b": "base_futenma", "mv22b": "base_futenma",
    "ch53k": "base_futenma", "ch53e": "base_futenma",
    "ah1z": "base_futenma", "uh1y": "base_futenma",
    "kc130j_usmc": "base_iwakuni", "mq9a": "base_futenma",
    "acv": "base_camp_butler", "lav25": "base_camp_butler",
    "aav7": "base_camp_butler", "javelin_usmc": "base_camp_butler",
    "m777_usmc": "base_camp_blaz", "m120_usmc": "base_camp_blaz",
    "himars_usmc": "base_camp_blaz",
    "a_hf_radio": "base_command_beijing", "a_vhf_radio": "base_command_south",
    "a_sat_terminal": "base_command_south", "a_bn_datalink": "base_command_east",
    "a_bde_c2": "base_command_central",
    "a_armor_recovery": "base_depot_shenyang", "a_tank_tractor": "base_depot_shenyang",
    "a_bulldozer": "base_depot_guangzhou", "a_excavator": "base_depot_wuhan",
    "a_bridge_layer": "base_depot_zhengzhou", "a_pontoon": "base_depot_guangzhou",
    "a_tactical_truck": "base_depot_zhengzhou", "a_fuel_truck": "base_depot_wuhan",
    "a_field_kitchen": "base_depot_wuhan", "a_ambulance": "base_depot_guangzhou",
}

# 第75-78集团军：基地与本集团军专用模板一一对应，避免重复分配 military equipment。
ARMY_GROUP_OOB = {
    "base_army_75": {
        "a_15_75": 84, "a_96b_75": 56, "a_04a_75": 112, "a_08_75": 168,
        "a_pcl181_75": 36, "a_phl191_750_75": 12, "a_hq17_75": 24,
        "a_z10_75": 24, "a_z20_75": 12, "a_gj2_75": 12,
    },
    "base_army_76": {
        "a_15_76": 84, "a_96b_76": 84, "a_04a_76": 112,
        "a_pcl181_76": 36, "a_phl191_750_76": 12, "a_plz07_76": 24,
        "a_hq17_76": 24, "a_z10_76": 24, "a_z20_76": 12, "a_bzk005_76": 12,
    },
    "base_army_77": {
        "a_99a_77": 56, "a_96a_77": 84, "a_04a_77": 168,
        "a_phl191_370_77": 24, "a_phl191_750_77": 12, "a_plz05a_77": 36,
        "a_hq17_77": 24, "a_z10a_77": 24, "a_z20_77": 12, "a_gj2_77": 12,
    },
    "base_army_78": {
        "a_99a_78": 84, "a_96b_78": 84, "a_04a_78": 168, "a_08_78": 112,
        "a_phl191_370_78": 24, "a_pcl181_78": 36, "a_plz05a_78": 36,
        "a_hq17_78": 24, "a_z10_78": 24, "a_z20_78": 12, "a_gj2_78": 12,
    },
}
for _base, _units in ARMY_GROUP_OOB.items():
    for _unit, _count in _units.items():
        EXPLICIT[_unit] = _base
        BASE_COUNT_OVERRIDES[(_base, _unit)] = _count

# 陆军剩余数量估算：老型号置 0，现役型号按强敌口径；指挥/防空/仓库也补到数量。
ARMY_COUNT_FILL = {
    "base_army_72": {
        "a_04": 168, "a_96a": 84, "a_ch4": 12, "a_df15b": 0,
        "a_phl191_750": 12, "a_plz89": 0, "a_radar_jammer": 8, "a_z10a": 24,
    },
    "base_army_73": {
        "a_62": 0, "a_63": 0, "a_96": 84, "a_ch5": 12,
        "a_cuas_radar": 8, "a_df16": 0, "a_phl03": 24, "a_pll09": 36, "a_z19": 24,
    },
    "base_army_74": {
        "a_15": 84, "a_92": 0, "a_bzk005": 12, "a_cuas_jammer": 8,
        "a_df16a": 0, "a_pcl181": 36, "a_phl11": 24, "a_z20": 12,
    },
    "base_army_79": {
        "a_100": 84, "a_79": 0, "a_89ifv": 0, "a_df11": 0,
        "a_hj73": 0, "a_z8g": 12,
    },
    "base_army_80": {
        "a_59_130": 0, "a_81_122_rocket": 0, "a_86": 0, "a_88": 0,
        "a_hj8": 0, "a_pll05": 36, "a_z8l": 12,
    },
    "base_army_81": {
        "a_54_122": 0, "a_63_107_rocket": 0, "a_89apc": 0, "a_99": 56,
        "a_99a": 56, "a_hj10": 24, "a_plz05a": 36, "a_z9wz": 12,
    },
    "base_army_82": {
        "a_83_122": 0, "a_99a2": 56, "a_99b": 0, "a_hj12": 24,
        "a_mi171": 12, "a_plz05": 36,
    },
    "base_army_83": {
        "a_08": 168, "a_59": 0, "a_63apc": 0, "a_66_152": 0, "a_69": 0,
        "a_89_122_rocket": 0, "a_hj9": 0, "a_plz83": 0, "a_mi8": 0, "a_z5": 0,
    },
    "base_command_beijing": {"a_hf_radio": 1},
    "base_command_central": {"a_bde_c2": 1},
    "base_command_east": {"a_bn_datalink": 1},
    "base_command_south": {"a_sat_terminal": 1, "a_vhf_radio": 1},
    "base_sam_beijing": {"a_hq17": 1},
    "base_sam_nanjing": {"a_hq17a": 1},
    "base_sam_fuzhou": {"a_hq16a": 1},
    "base_sam_shanghai": {"a_hq16b": 1, "a_cuas_gun": 1},
    "base_sam_wuhan": {"a_hq61": 0, "a_pgz09": 1},
    "base_sam_xian": {"a_pgz95": 1},
    "base_sam_dalian": {"a_hq2": 0},
    "base_sam_guangzhou": {"a_hq7b": 0},
    "base_depot_guangzhou": {"a_ambulance": 1, "a_bulldozer": 1, "a_pontoon": 1},
    "base_depot_shenyang": {"a_armor_recovery": 1, "a_tank_tractor": 1},
    "base_depot_wuhan": {"a_excavator": 1, "a_field_kitchen": 1, "a_fuel_truck": 1},
    "base_depot_zhengzhou": {"a_bridge_layer": 1, "a_tactical_truck": 1},
}
for _base, _units in ARMY_COUNT_FILL.items():
    for _unit, _count in _units.items():
        BASE_COUNT_OVERRIDES[(_base, _unit)] = _count

# 兜底池：按类别轮转
FALLBACK = {
    ("PLA Navy", "carrier"): ["base_qingdao", "base_sanya", "base_zhoushan"],
    ("PLA Navy", "cruiser"): ["base_qingdao", "base_zhoushan"],
    ("PLA Navy", "destroyer"): ["base_qingdao", "base_zhoushan", "base_zhanjiang"],
    ("PLA Navy", "frigate"): ["base_zhoushan", "base_zhanjiang", "base_navy_xiamen"],
    ("PLA Navy", "corvette"): ["base_navy_xiamen", "base_shantou", "base_navy_wenzhou"],
    ("PLA Navy", "missile_boat"): ["base_shantou", "base_navy_xiamen", "base_navy_wenzhou"],
    ("PLA Navy", "amphibious"): ["base_zhanjiang", "base_sanya", "base_zhoushan"],
    ("PLA Navy", "submarine"): ["base_sanya", "base_zhoushan", "base_zhanjiang"],
    ("PLA Navy", "coastal_battery"): ["base_navy_xiamen", "base_navy_shantou"],
    ("PLA Air Force", "fighter"): ["base_wuhu", "base_suixi", "base_fuzhou",
                                   "base_anshan", "base_anqing", "base_guilin"],
    ("PLA Air Force", "bomber"): ["base_anqing", "base_guilin"],
    ("PLA Air Force", "transport"): ["base_af_wuhan", "base_af_zhengzhou",
                                     "base_cangzhou"],
    ("PLA Air Force", "tanker"): ["base_af_wuhan", "base_anqing"],
    ("PLA Air Force", "aew"): ["base_lingshui", "base_cangzhou", "base_guilin"],
    ("PLA Air Force", "ew"): ["base_lingshui", "base_cangzhou", "base_guilin"],
    ("PLA Air Force", "trainer"): ["base_af_changchun", "base_af_shenyang",
                                   "base_af_jinan"],
    ("PLA Air Force", "uav"): ["base_guilin", "base_wuhu", "base_anqing"],
    ("PLA Air Force", "helicopter"): ["base_wuhu", "base_anqing", "base_guilin"],
    ("PLA Air Force", "sam"): CN_SAM_BASES,
    ("PLA Air Force", "ground_vehicle"): ["base_wuhu", "base_anqing", "base_fuzhou"],
    ("PLA Army", "ground_vehicle"): CN_ARMY_BASES,
    ("PLA Army", "sam"): CN_SAM_BASES,
    ("PLA Army", "helicopter"): CN_ARMY_BASES,
    ("PLA Army", "uav"): CN_ARMY_BASES,
    ("PLA Rocket Force", "ground_vehicle"): CN_RF_BASES,
    ("USAF", "*"): US_AIRBASES,
    ("USN", "carrier"): ["base_yokosuka", "base_guam_naval"],
    ("USN", "destroyer"): US_NAVAL[:4],
    ("USN", "cruiser"): US_NAVAL[:2],
    ("USN", "frigate"): ["base_subic", "base_sasebo"],
    ("USN", "corvette"): ["base_sasebo", "base_guam_naval"],
    ("USN", "submarine"): ["base_guam_naval", "base_yokosuka"],
    ("USN", "amphibious"): ["base_sasebo", "base_yokosuka",
                                           "base_guam_naval"],
    ("USN", "fighter"): ["base_yokosuka"],
    ("USN", "aew"): ["base_yokosuka", "base_kadena"],
    ("USN", "ew"): ["base_yokosuka"],
    ("USN", "helicopter"): ["base_yokosuka", "base_sasebo"],
    ("USN", "uav"): ["base_kadena"],
    ("USMC", "*"): USMC_AIR + ["base_camp_butler"],
    ("USA", "*"): US_ARMY_BASES,
}


def assign(units, extra=None):
    extra = extra or {}
    result = {}
    rr = Counter()
    unassigned = []
    for u in units:
        uid = u["id"]
        svc_raw = service_of(u)
        if uid in extra:
            result[uid] = extra[uid]["base"]
            continue
        if uid in EXPLICIT:
            result[uid] = EXPLICIT[uid]
            continue
        pool = FALLBACK.get((svc_raw, u.get("category")))
        if pool is None:
            pool = FALLBACK.get((svc_raw, "*"))
        if not pool:
            unassigned.append(uid)
            continue
        key = (svc_raw, u.get("category"), tuple(pool))
        idx = rr[key] % len(pool)
        rr[key] += 1
        result[uid] = pool[idx]
    return result, unassigned


def main():
    units = load_units()
    bases = []
    for p in sorted(DATA.glob("bases_*.json")):
        bases.extend(json.loads(p.read_text(encoding="utf-8")))
    base_by_id = {b["id"]: b for b in bases}
    extra_path = DATA / "stationing_global.json"
    extra_rows = (json.loads(extra_path.read_text(encoding="utf-8"))
                  if extra_path.exists() else [])
    extra = {r["unit"]: r for r in extra_rows}
    assignment, unassigned = assign(units, extra)
    if unassigned:
        print("UNASSIGNED:", len(unassigned), unassigned[:40])
        return
    missing_units = [u["id"] for u in units if u["id"] not in assignment]
    if missing_units:
        print("MISSING:", missing_units[:20])
        return

    records = []
    for u in units:
        bid = assignment[u["id"]]
        if bid not in base_by_id:
            print("BAD BASE", u["id"], bid)
            return
        ex = extra.get(u["id"])
        rec = {
            "unit": u["id"], "base": bid, "service": service_of(u),
            "count": (ex.get("count") if ex is not None else
                      BASE_COUNT_OVERRIDES.get((bid, u["id"]), count_of(u))),
        }
        if ex is not None:
            rec["confidence"] = ex.get("confidence", "estimate")
            rec["source"] = ex.get("source", "")
        elif bid in BASE_SOURCES:
            rec["confidence"] = "estimate"
            rec["source"] = BASE_SOURCES[bid]
        records.append(rec)
    records.sort(key=lambda r: (SERVICE_ORDER.index(r["service"])
                                if r["service"] in SERVICE_ORDER else 99,
                                base_by_id[r["base"]]["name"], r["unit"]))
    out = DATA / "stationing.json"
    out.write_text(json.dumps(records, ensure_ascii=False, indent=1),
                   encoding="utf-8", newline="\n")
    print("stationing.json:", len(records))
    by_service = Counter(r["service"] for r in records)
    print("by service:", dict(by_service))
    by_base = Counter(r["base"] for r in records)
    print("bases used:", len(by_base), "max per base:", by_base.most_common(3))

    unit_by_id = {u["id"]: u for u in units}
    # Markdown
    lines = ["# 全球 · 正式编制表", "",
             "由 `tools/build_stationing.py` 生成；单位→基地；数量取自大纲条目"
             "（括注中的辆/艘/架数，无括注的记为 —）；"
             "新增全球基地分遣队的数量来自公开估算。", "",
             "本表是 CN/US 579 单位表；俄罗斯 74 单位表见"
             " [俄罗斯编制.md](俄罗斯编制.md)，游戏内通过 `sim/catalog.py` 合并为 653。", "",
             "## 汇总", "", "| 军种 | 单位数 |", "|---|---:|"]
    for svc in SERVICE_ORDER:
        if by_service.get(svc):
            lines.append(f"| {svc} | {by_service[svc]} |")
    lines.append(f"| **合计** | **{len(records)}** |")
    lines.append("")
    for svc in SERVICE_ORDER:
        svc_recs = [r for r in records if r["service"] == svc]
        if not svc_recs:
            continue
        lines.append(f"## {svc}")
        lines.append("")
        by_base_recs = defaultdict(list)
        for r in svc_recs:
            by_base_recs[r["base"]].append(r)
        for bid in sorted(by_base_recs,
                          key=lambda x: base_by_id[x]["name"]):
            b = base_by_id[bid]
            lines.append(f"### {b['name']}（{b.get('category')} · "
                         f"{b.get('service', '')}）")
            lines.append("")
            lines.append("| 单位 | 类别 | 数量 |")
            lines.append("|---|---|---:|")
            for r in by_base_recs[bid]:
                u = unit_by_id[r["unit"]]
                cat = CAT_CN.get(u.get("category"), u.get("category"))
                cnt = "—" if r["count"] is None else str(r["count"])
                lines.append(f"| {u['name']} | {cat} | {cnt} |")
            lines.append("")
    (DOCS / "编制表.md").write_text("\n".join(lines) + "\n", encoding="utf-8",
                                     newline="\n")
    print("docs/编制表.md written")

    # CSV
    with (DOCS / "编制表.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["军种", "基地", "基地类别", "单位ID", "单位名称", "类别", "数量"])
        for r in records:
            u = unit_by_id[r["unit"]]
            b = base_by_id[r["base"]]
            w.writerow([r["service"], b["name"], b.get("category", ""),
                        r["unit"], u["name"],
                        CAT_CN.get(u.get("category"), u.get("category")),
                        "" if r["count"] is None else r["count"]])
    print("docs/编制表.csv written")


if __name__ == "__main__":
    main()
