# -*- coding: utf-8 -*-
"""地面单位/地面设施三元素防护属性校验。"""
import json
import unittest
from pathlib import Path

from sim import catalog, protection
from sim.domains import GROUND_CATS

ROOT = Path(__file__).resolve().parent.parent
CITY = ROOT / "data" / "cities" / "cities_cn_shenzhen.json"


class UnitProtectionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.units = catalog.all_units()
        cls.bases = catalog.all_bases()
        cls.city = json.loads(CITY.read_text(encoding="utf-8"))
        cls.ground = [u for u in cls.units
                      if u.get("category") in GROUND_CATS]

    def test_ground_units_have_three_part_protection(self):
        self.assertEqual(len(self.ground), 275)
        self.assertEqual(
            {u.get("category") for u in self.ground},
            {"ground_vehicle", "sam", "coastal_battery"})
        for u in self.ground:
            p = u.get("protection")
            self.assertIsInstance(p, list, u["id"])
            self.assertEqual(len(p), 3, u["id"])
            self.assertEqual(p[0], 0.0, u["id"])
            self.assertEqual(p[1], 0.0, u["id"])
            self.assertIn(p[2], (0.0, 100.0), u["id"])
            self.assertIn(u.get("protection_type"), ("ground", "underground"))
            self.assertEqual(protection.protection_type_label(u),
                             "地下" if p[2] == 100.0 else "地上")
            self.assertEqual(u.get("underground"), p[2] == 100.0)

    def test_non_ground_units_have_no_ground_protection(self):
        for u in self.units:
            if u.get("category") not in GROUND_CATS:
                self.assertNotIn("protection", u, u["id"])

    def test_shockwave_ground_and_underground(self):
        underground = {u["id"] for u in self.ground
                       if u.get("protection", [0, 0, 0])[2] == 100.0}
        self.assertEqual(len(underground), 13)
        for uid in ("rf_silo", "rf_command_post", "ru_command_post",
                    "rf_df4", "rf_df5", "minuteman3", "ru_sarmat"):
            self.assertIn(uid, underground)
        for u in self.ground:
            expected = 100.0 if u["id"] in underground else 0.0
            self.assertEqual(u["protection"][2], expected, u["id"])

    def test_external_addon_is_manual_and_clamped(self):
        u = next(x for x in self.ground if x["id"] == "a_99a")
        self.assertEqual(protection.set_external_protection(u, 25), 25.0)
        self.assertEqual(u["protection"][1], 25.0)
        protection.ensure_protection(u)
        self.assertEqual(u["protection"][1], 25.0)
        self.assertEqual(protection.set_external_protection(u, 999), 100.0)
        self.assertEqual(protection.set_external_protection(u, -5), 0.0)

    def test_underground_toggle_updates_shockwave(self):
        u = next(x for x in self.ground if x["id"] == "a_99a")
        protection.set_underground(u, True)
        self.assertEqual(u["protection_type"], "underground")
        self.assertEqual(protection.protection_type_label(u), "地下")
        self.assertEqual(u["protection"][2], 100.0)
        protection.set_underground(u, False)
        self.assertEqual(u["protection_type"], "ground")
        self.assertEqual(protection.protection_type_label(u), "地上")
        self.assertEqual(u["protection"][2], 0.0)

    def test_set_protection_type_moves_ground_and_underground(self):
        u = next(x for x in self.ground if x["id"] == "a_99a")
        protection.set_external_protection(u, 20)
        self.assertEqual(protection.set_protection_type(u, "地下"), "underground")
        self.assertEqual(u["protection_type"], "underground")
        self.assertEqual(u["protection"], [0.0, 20.0, 100.0])
        self.assertEqual(protection.set_protection_type(u, "ground"), "ground")
        self.assertEqual(u["protection"], [0.0, 20.0, 0.0])
        self.assertEqual(protection.set_protection_type(u, "地上"), "ground")
        with self.assertRaises(ValueError):
            protection.set_protection_type(u, "space")

    def test_military_bases_are_ground_facilities(self):
        self.assertEqual(len(self.bases), 212)
        for base in self.bases:
            self.assertTrue(protection.is_ground_facility(base), base["id"])
            self.assertIsInstance(base.get("protection"), list, base["id"])
            self.assertEqual(len(base["protection"]), 3, base["id"])
            self.assertEqual(base["protection"][0], 0.0, base["id"])
            self.assertEqual(base["protection"][1], 0.0, base["id"])
            self.assertIn(base["protection"][2], (0.0, 100.0), base["id"])
            self.assertIn(base.get("protection_type"), ("ground", "underground"))
        underground = [b for b in self.bases
                       if b.get("protection_type") == "underground"]
        self.assertEqual(len(underground), 18)
        self.assertEqual(
            {b["category"] for b in underground},
            {"missile_site", "command_post"})

    def test_city_region_facilities_and_key_areas_are_protected(self):
        self.assertEqual(self.city["category"], "city")
        self.assertEqual(self.city["protection"], [0.0, 0.0, 0.0])
        self.assertEqual(self.city["protection_type"], "ground")
        self.assertEqual(len(self.city["regions"]), 11)
        units = []
        for region in self.city["regions"]:
            self.assertEqual(region.get("category"), "region")
            self.assertTrue(protection.is_ground_facility(region), region["id"])
            self.assertEqual(region["protection"], [0.0, 0.0, 0.0])
            self.assertEqual(region["protection_type"], "ground")
            for unit in region["facilities"] + region["key_areas"]:
                units.append(unit)
                self.assertTrue(protection.is_ground_facility(unit), unit["id"])
                self.assertEqual(unit["protection"], [0.0, 0.0, 0.0])
                self.assertEqual(unit["protection_type"], "ground")
        self.assertEqual(len(units), 42)
        self.assertEqual(
            sum(1 for u in units if u.get("kind") == "facility"), 23)
        self.assertEqual(
            sum(1 for u in units if u.get("kind") == "key_area"), 19)

    def test_design_default_table_is_type_based(self):
        for category in GROUND_CATS:
            self.assertEqual(protection.DESIGN_DEFAULTS.get(category), 0.0)
        u = {"id": "test_ground", "category": "ground_vehicle"}
        self.assertEqual(protection.design_default(u), 0.0)
        protection.ensure_protection(u)
        self.assertEqual(u["protection"], [0.0, 0.0, 0.0])


if __name__ == "__main__":
    unittest.main()
