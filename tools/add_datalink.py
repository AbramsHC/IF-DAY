#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""给每个单位加 datalink 字段（数据链判定用）。

规则：
  航母/055            → cn_cec（协同交战能力）
  052D/054A/075 等新舰 → cn_navy_dl
  老舰/导弹艇          → cn_navy_dl_legacy
  现代化潜艇           → cn_sub_dl（低速、长时延）
  老旧潜艇             → null
  舰载机               → cn_afl_dl；预警机 cn_aew_dl；直升机 cn_helo_dl
  岸防                 → cn_ground_dl
  补给/保障            → cn_aux_dl
"""

import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

RULES = {
    "cn_cec": ["cv_001", "cv_002", "cv_003", "ddg_055"],
    "cn_navy_dl": [
        "ddg_052d", "ddg_052dl", "ddg_052c", "ddg_051c",
        "ffg_054a", "ffg_054b", "ffg_056a",
        "lha_075", "lha_076", "lpd_071",
        "aoe_901", "aoe_903", "aoe_903a",
        "lsd_072a", "lsd_072iii", "lsm_073a", "lc_074a", "lcac_726", "lcac_958",
    ],
    "cn_navy_dl_legacy": [
        "ddg_051b", "ddg_052b", "ddg_956e", "ddg_052", "ddg_051", "ddg_07",
        "ffg_053h3", "ffg_053h2", "ffg_65",
        "missileboat_022", "missileboat_037ii", "missileboat_021", "missileboat_024",
        "lsd_072",
    ],
    "cn_sub_dl": [
        "ssbn_094", "ssbn_094a", "ssbn_096",
        "ssn_093", "ssn_093a", "ssn_093b",
        "ssk_039a", "ssk_039b", "ssk_039c", "ssk_039", "ssk_kilo",
    ],
    "cn_afl_dl": ["j_15", "j_15t", "j_15d", "j_35"],
    "cn_aew_dl": ["kj_600"],
    "cn_helo_dl": ["z_20f", "z_18", "z_9d", "z_9c", "ka_28"],
    "cn_ground_dl": ["coastal_yj_62", "coastal_yj_12b", "coastal_yj_8", "coastal_hy_2"],
    "cn_aux_dl": ["aoe_904", "aoe_904ab", "aoe_908",
                  "hospital_peace", "hospital_920",
                  "salvage_tug", "salvage_dsr", "sub_support_926",
                  "minesweeper_082ii", "minesweeper_529", "minesweeper_082",
                  "training_zh", "training_qjg"],
}

ID_TO_DL = {}
for dl, ids in RULES.items():
    for i in ids:
        ID_TO_DL[i] = dl

# 老旧潜艇 / 其他未列出的：null
LEGACY_SUBS = {"ssb_032", "ssk_035", "ssk_033", "ssn_091", "ssbn_092"}


def main():
    total = 0
    for p in sorted(DATA.glob("units_*.json")):
        rows = json.loads(p.read_text(encoding="utf-8"))
        for u in rows:
            u["datalink"] = ID_TO_DL.get(u["id"])  # 未匹配到 → null
            total += 1
        lines = ",\n".join(
            "  " + json.dumps(u, ensure_ascii=False, separators=(",", ":")) for u in rows
        )
        p.write_text("[\n" + lines + "\n]\n", encoding="utf-8")
    print(f"已更新 {total} 个单位")
    missing = [i for i in ID_TO_DL if i not in {u["id"] for p in DATA.glob("units_*.json") for u in json.loads(p.read_text(encoding="utf-8"))}]
    print("规则里未找到的单位:", missing or "无")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
