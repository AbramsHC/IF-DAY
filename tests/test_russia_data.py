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
        cls.oob = load(RU / "oob_ru.json")

    def test_manifest(self):
        manifest = load(RU / "manifest_ru.json")
        self.assertEqual(manifest["nation"], "RU")
        self.assertEqual(manifest["status"], "integrated_three_way")
        self.assertEqual(manifest["counts"], {
            "datalinks": 6, "weapons": 55, "sensors": 26,
            "units": 74, "bases": 44, "stationing": 74, "oob": 24,
        })

    def test_counts(self):
        self.assertEqual(len(self.datalinks), 6)
        self.assertEqual(len(self.weapons), 55)
        self.assertEqual(len(self.sensors), 26)
        self.assertEqual(len(self.units), 74)
        self.assertEqual(len(self.bases), 44)
        self.assertEqual(len(self.stationing), 74)
        self.assertEqual(len(self.oob), 24)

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

    def test_loaded_by_catalog(self):
        from sim import catalog
        self.assertEqual(len(catalog.all_units()), 653)
        self.assertEqual(len(catalog.all_bases()), 212)
        self.assertEqual(len(catalog.all_stationing()), 653)
        self.assertEqual(len(catalog.all_datalinks()), 17)
        self.assertIn("ru_su57", {u["id"] for u in catalog.all_units()})
        self.assertIn("ru_base_moscow", {b["id"] for b in catalog.all_bases()})
        self.assertIn("ru_su57", {s["unit"] for s in catalog.all_stationing()})
        self.assertIn("ru_ground_dl", {d["id"] for d in catalog.all_datalinks()})

    def test_global_scenario_has_russia(self):
        scenario = load(DATA / "scenarios" / "global.json")
        self.assertEqual(len(scenario["deployments"]), 195)
        ru_units = {u["id"] for u in self.units}
        ru_deps = [d for d in scenario["deployments"] if d["unit"] in ru_units]
        self.assertEqual(len(ru_deps), 74)

    def test_all_bases_have_stationing(self):
        used = {s["base"] for s in self.stationing}
        self.assertEqual(used, {b["id"] for b in self.bases})

    def test_oob_references(self):
        unit_ids = {u["id"] for u in self.units}
        base_ids = {b["id"] for b in self.bases}
        for row in self.oob:
            if row["base"] is not None:
                self.assertIn(row["base"], base_ids)
            for template in row["equipment_templates"]:
                self.assertIn(template, unit_ids)


if __name__ == "__main__":
    unittest.main()
