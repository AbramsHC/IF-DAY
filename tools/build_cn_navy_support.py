#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CN 海军 保障装备（补给/医院/救捞/潜艇支援/扫雷/训练）单位数据。

注意：本脚本会覆盖 data/units_cn_navy_support.json。
"""

import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
SRC = "公开资料量级估计：尺寸/排水量/航速/航程取公开数据量级"


def _roster():
    tree = json.loads((DATA / "roster.json").read_text(encoding="utf-8"))
    cn = next(n for n in tree if n["name"] == "CN")
    return next(n for n in cn["children"] if n["name"] == "PLA Navy")


NAVY = _roster()


def _path(leaf_key):
    def walk(node, path):
        if not node["children"]:
            yield path + [node["name"]]
            return
        for c in node["children"]:
            yield from walk(c, path + [node["name"]])

    cands = list(walk(NAVY, []))
    for p in cands:
        if p[-1] == leaf_key:
            return "/".join(["CN"] + p)
    for p in cands:
        if leaf_key in p[-1]:
            return "/".join(["CN"] + p)
    raise KeyError(leaf_key)


def ship(uid, leaf, name, cat, L, beam, draft, disp_t, vmax, cruise, range_m, crew,
         sensors=(), weapons=(), notes="", datalink="cn_aux_dl"):
    return {
        "id": uid, "name": name, "roster_path": _path(leaf), "category": cat,
        "dimensions_m": {"length": float(L), "beam": float(beam),
                         "draft": float(draft)},
        "displacement_kg": float(disp_t) * 1000.0,
        "performance": {"max_speed_mps": float(vmax),
                        "cruise_speed_mps": float(cruise),
                        "range_m": float(range_m), "crew": crew},
        "signatures": {"rcs_m2": None, "acoustic_db": None},
        "sensors": [{"sensor": s, "count": n} for s, n in sensors],
        "weapons": [{"weapon": w, "count": n} for w, n in weapons],
        "confidence": "estimate", "source": SRC, "notes": notes,
        "datalink": datalink, "silent": False, "state": "idle", "script": None,
        "nation": "CN",
    }


UNITS = [
    # 综合补给舰
    ship("spl_901", "901型", "901型综合补给舰", "auxiliary_supply",
         240.0, 31.0, 10.5, 45000, 12.9, 9.3, 18500000, 200,
         sensors=[("type_382", 1)], notes="大型综合补给舰"),
    ship("spl_903", "903型", "903型综合补给舰", "auxiliary_supply",
         178.5, 24.8, 8.7, 23000, 9.8, 8.2, 18500000, 130,
         sensors=[("type_382", 1)]),
    ship("spl_903a", "903A型", "903A型综合补给舰", "auxiliary_supply",
         178.5, 24.8, 8.7, 23000, 9.8, 8.2, 18500000, 130,
         sensors=[("type_382", 1)]),
    ship("spl_904", "904型", "904型补给舰", "auxiliary_supply",
         90.0, 14.0, 5.0, 2500, 9.3, 7.7, 5500000, 60),
    ship("spl_904ab", "904A/904B型", "904A/904B型补给舰", "auxiliary_supply",
         135.0, 18.0, 7.0, 15000, 9.3, 7.7, 9000000, 100),
    ship("spl_908", "908型", "908型综合补给舰", "auxiliary_supply",
         188.0, 25.0, 9.0, 37000, 8.2, 7.2, 22000000, 130,
         sensors=[("type_382", 1)]),
    # 医院船
    ship("hsp_peace", "和平方舟", "和平方舟医院船", "hospital",
         178.0, 24.0, 9.0, 14000, 9.3, 7.7, 10000000, 100,
         notes="医院船，无武装"),
    ship("hsp_920", "920型", "920型医院船", "hospital",
         178.0, 24.0, 9.0, 14000, 9.3, 7.7, 10000000, 100,
         notes="医院船，无武装"),
    # 救捞船
    ship("sal_tug", "大马力远洋拖船", "大马力远洋拖船", "salvage",
         90.0, 14.0, 6.0, 6000, 9.3, 7.7, 11000000, 50),
    ship("sal_dsrv", "深潜救生艇", "深潜救生艇", "salvage",
         13.0, 3.5, 4.0, 30, 1.5, 1.0, 50000, 4,
         notes="深潜救生艇，小排水量无武装"),
    # 潜艇支援舰
    ship("ssp_926", "926型", "926型潜艇支援舰", "submarine_support",
         156.0, 23.0, 7.5, 9500, 9.3, 7.7, 9000000, 100),
    # 扫雷舰
    ship("msv_082ii", "082II型", "082II型扫雷舰", "minesweeper",
         55.0, 9.5, 2.5, 700, 7.2, 5.7, 3000000, 30,
         sensors=[("sonar_hull_navy", 1)]),
    ship("msv_529", "529型", "529型扫雷舰", "minesweeper",
         44.0, 8.0, 2.4, 400, 7.2, 5.7, 2500000, 25,
         sensors=[("sonar_hull_navy", 1)]),
    ship("msv_082", "082型", "082型扫雷舰", "minesweeper",
         55.0, 9.5, 2.5, 600, 7.2, 5.7, 3000000, 30,
         sensors=[("sonar_hull_navy", 1)]),
    # 训练舰
    ship("trn_zhenghe", "郑和舰", "郑和舰", "training",
         132.0, 17.0, 6.0, 6000, 9.3, 7.7, 9000000, 200,
         datalink="cn_navy_dl"),
    ship("trn_qijiguang", "戚继光舰", "戚继光舰", "training",
         163.0, 22.0, 8.0, 9000, 9.3, 7.7, 10000000, 200,
         datalink="cn_navy_dl"),
]


def main():
    out = DATA / "units_cn_navy_support.json"
    out.write_text(json.dumps(UNITS, ensure_ascii=False, indent=1),
                   encoding="utf-8")
    print(f"{out.name}: {len(UNITS)}")


if __name__ == "__main__":
    main()
