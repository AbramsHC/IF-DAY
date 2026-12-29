#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""俄罗斯基础数据包的独立回归测试（数据包尚未接入游戏）。"""

from __future__ import annotations

import contextlib
import io
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.validate_ru_data import validate  # noqa: E402

DATA = ROOT / "data"
RU = DATA / "russia"


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


class RussiaDataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.datalinks = load(RU / "datalinks_ru.json")
        cls.weapons = load(RU / "weapons_ru.json")
        cls.sensors = load(RU / "sensors_ru.json")
        cls.units = load(RU / "units_ru.json")
        cls.bases = load(RU / "bases_ru.json")
        cls.stationing = load(RU / "stationing_ru.json")

    def test_manifest(self):
        manifest = load(RU / "manifest_ru.json")
        self.assertEqual(manifest["nation"], "RU")
        self.assertEqual(manifest["status"], "collected_not_integrated")
        self.assertEqual(manifest["counts"], {
            "datalinks": 6, "weapons": 55, "sensors": 26,
            "units": 64, "bases": 44, "stationing": 64,
        })

    def test_counts(self):
        self.assertEqual(len(self.datalinks), 6)
        self.assertEqual(len(self.weapons), 55)
        self.assertEqual(len(self.sensors), 26)
        self.assertEqual(len(self.units), 64)
        self.assertEqual(len(self.bases), 44)
        self.assertEqual(len(self.stationing), 64)

    def test_validator(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertTrue(validate())

    def test_branches_and_equipment_represented(self):
        categories = {u["category"] for u in self.units}
        for category in ("fighter", "bomber", "ground_vehicle", "sam",
                         "submarine", "carrier", "aew", "helicopter"):
            self.assertIn(category, categories)
        services = {s["service"] for s in self.stationing}
        for service in ("Russian Aerospace Forces", "Russian Navy",
                        "Russian Ground Forces", "Strategic Rocket Forces",
                        "Russian Airborne Forces"):
            self.assertIn(service, services)
        kinds = {w["kind"] for w in self.weapons}
        for kind in ("aam", "sam", "asm", "cruise_missile", "icbm", "slbm"):
            self.assertIn(kind, kinds)

    def test_all_units_stationed_once_and_bases_in_bounds(self):
        used = [s["unit"] for s in self.stationing]
        self.assertEqual(len(used), len(set(used)))
        self.assertEqual(set(used), {u["id"] for u in self.units})
        bounds = load(DATA / "maps" / "global.json")["bounds"]
        for base in self.bases:
            self.assertGreaterEqual(base["lat"], bounds["south"])
            self.assertLessEqual(base["lat"], bounds["north"])
            self.assertGreaterEqual(base["lon"], bounds["west"])
            self.assertLessEqual(base["lon"], bounds["east"])

    def test_ids_do_not_collide_with_main_dataset(self):
        main_ids = set()
        for pattern in ("sensors*.json", "weapons*.json", "units_*.json",
                        "bases_*.json"):
            for path in DATA.glob(pattern):
                for row in load(path):
                    main_ids.add(row["id"])
        for rows in (self.datalinks, self.weapons, self.sensors, self.units,
                     self.bases):
            for row in rows:
                self.assertNotIn(row["id"], main_ids)

    def test_not_loaded_by_current_top_level_game_data(self):
        self.assertFalse((DATA / "units_ru.json").exists())
        top_units = {p.name for p in DATA.glob("units_*.json")}
        self.assertNotIn("units_ru.json", top_units)


if __name__ == "__main__":
    unittest.main()
