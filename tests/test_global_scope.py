#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""全球地图与美国/中国基地扩展的回归测试。"""
from __future__ import annotations

import json
import pathlib
import unittest

from sim import geo

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


class GlobalScopeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.map = load("maps/global.json")
        cls.bases = []
        for path in sorted(DATA.glob("bases_*.json")):
            cls.bases.extend(json.loads(path.read_text(encoding="utf-8")))
        cls.units = []
        for path in sorted(DATA.glob("units_*.json")):
            cls.units.extend(json.loads(path.read_text(encoding="utf-8")))
        cls.stationing = load("stationing.json")
        cls.extra = load("stationing_global.json")
        cls.scenario = load("scenarios/global.json")

    def test_global_map_covers_world(self):
        self.assertEqual(self.map["id"], "global")
        b = self.map["bounds"]
        self.assertEqual((b["west"], b["east"]), (-180.0, 180.0))
        self.assertLessEqual(b["south"], -55.0)
        self.assertGreaterEqual(b["north"], 75.0)
        self.assertGreater(len(self.map["land"]), 30)

    def test_all_bases_are_inside_global_bounds(self):
        b = self.map["bounds"]
        for base in self.bases:
            with self.subTest(base=base["id"]):
                self.assertGreaterEqual(base["lat"], b["south"])
                self.assertLessEqual(base["lat"], b["north"])
                self.assertGreaterEqual(base["lon"], b["west"])
                self.assertLessEqual(base["lon"], b["east"])

    def test_global_us_and_cn_bases_exist(self):
        ids = {b["id"] for b in self.bases}
        for bid in ("base_pearl_harbor", "base_lakenheath", "base_rota",
                    "base_diego_garcia", "base_al_udeid", "base_tindal",
                    "base_command_west", "base_af_kashgar", "base_af_lhasa",
                    "base_djibouti"):
            self.assertIn(bid, ids)
        self.assertEqual(len(self.bases), 168)

    def test_global_forces_stationed(self):
        self.assertEqual(len(self.units), 579)
        self.assertEqual(len(self.stationing), 579)
        self.assertEqual(len(self.extra), 72)
        unit_ids = {u["id"] for u in self.units}
        base_ids = {b["id"] for b in self.bases}
        used_units = {r["unit"] for r in self.stationing}
        used_bases = {r["base"] for r in self.stationing}
        self.assertEqual(unit_ids, used_units)
        self.assertEqual(base_ids, used_bases)
        for rec in self.extra:
            self.assertIn(rec["unit"], unit_ids)
            self.assertIn(rec["base"], base_ids)
            self.assertTrue(any(r["unit"] == rec["unit"]
                                for r in self.stationing))

    def test_global_scenario_uses_global_map(self):
        self.assertEqual(self.scenario["map"], "global")
        self.assertEqual(self.scenario["id"], "global")
        self.assertGreater(len(self.scenario["deployments"]), 100)
        for dep in self.scenario["deployments"]:
            self.assertIn(dep["base"], {b["id"] for b in self.bases})

    def test_cross_pacific_coordinates_use_short_way(self):
        # 珍珠港在参考点 130E 的东侧约 72°，不能展开成 288° 的长路。
        x_pearl, _ = geo.to_xy(21.35, -157.95, 25.0, 130.0)
        x_china, _ = geo.to_xy(21.35, 120.0, 25.0, 130.0)
        span = abs(geo.wrap_pos_dx(x_pearl - x_china))
        self.assertLess(span, 9_000_000)
        self.assertGreater(span, 7_000_000)
        self.assertEqual(geo.wrap_lon(190.0), -170.0)

    def test_longitude_wrap_round_trip(self):
        x, y = geo.to_xy(21.35, -157.95, 25.0, 130.0)
        lat, lon = geo.to_latlon(x, y, 25.0, 130.0)
        self.assertAlmostEqual(lat, 21.35, places=4)
        self.assertAlmostEqual(lon, -157.95, places=4)


if __name__ == "__main__":
    unittest.main()
