# -*- coding: utf-8 -*-
"""城市内设施/重点区域的三元素防护属性校验。"""
import json
import unittest
from pathlib import Path

from sim import catalog, protection

ROOT = Path(__file__).resolve().parent.parent
CITY = ROOT / "data" / "cities" / "cities_cn_shenzhen.json"


class FacilityProtectionTest(unittest.TestCase):
    def setUp(self):
        self.city = json.loads(CITY.read_text(encoding="utf-8"))
        self.units = [
            unit for region in self.city["regions"]
            for unit in region["facilities"] + region["key_areas"]
        ]

    def test_only_city_facilities_and_key_areas_are_protected(self):
        self.assertEqual(len(self.units), 42)
        self.assertEqual(sum(1 for u in self.units
                             if u["kind"] == "facility"), 23)
        self.assertEqual(sum(1 for u in self.units
                             if u["kind"] == "key_area"), 19)
        for unit in self.units:
            p = unit.get("protection")
            self.assertIsInstance(p, list, unit["id"])
            self.assertEqual(len(p), 3, unit["id"])
            self.assertEqual(p, [0.0, 0.0, 0.0], unit["id"])
            self.assertEqual(unit["protection_type"], "ground")
            self.assertFalse(unit["underground"])

    def test_city_region_and_military_ground_facilities_are_excluded(self):
        self.assertNotIn("protection", self.city)
        for region in self.city["regions"]:
            self.assertNotIn("protection", region)
        bases = catalog.all_bases()
        self.assertEqual(len(bases), 212)
        for base in bases:
            self.assertNotIn("protection", base)
        for unit in catalog.all_units():
            self.assertNotIn("protection", unit)

    def test_facility_tag_switch_updates_shockwave(self):
        unit = self.units[0]
        protection.set_external_protection(unit, 20)
        self.assertEqual(protection.set_protection_type(unit, "地下"),
                         "underground")
        self.assertEqual(unit["protection_type"], "underground")
        self.assertEqual(protection.protection_type_label(unit), "地下")
        self.assertEqual(unit["protection"], [0.0, 20.0, 100.0])
        self.assertEqual(protection.set_protection_type(unit, "ground"),
                         "ground")
        self.assertEqual(unit["protection"], [0.0, 20.0, 0.0])
        with self.assertRaises(ValueError):
            protection.set_protection_type(unit, "space")

    def test_external_addon_is_manual_and_clamped(self):
        unit = self.units[0]
        self.assertEqual(protection.set_external_protection(unit, 25), 25.0)
        self.assertEqual(unit["protection"][1], 25.0)
        protection.ensure_protection(unit)
        self.assertEqual(unit["protection"][1], 25.0)
        self.assertEqual(protection.set_external_protection(unit, 999), 100.0)
        self.assertEqual(protection.set_external_protection(unit, -5), 0.0)

    def test_design_defaults_cover_every_facility_type(self):
        types = {u["facility_type"] for u in self.units}
        self.assertEqual(len(types), 20)
        self.assertEqual(set(protection.DESIGN_DEFAULTS), types)
        for facility_type, value in protection.DESIGN_DEFAULTS.items():
            self.assertEqual(value, 0.0, facility_type)
        unit = {"id": "test_facility", "kind": "facility",
                "facility_type": "port"}
        protection.ensure_protection(unit)
        self.assertEqual(unit["protection"], [0.0, 0.0, 0.0])


if __name__ == "__main__":
    unittest.main()
