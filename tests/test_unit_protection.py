# -*- coding: utf-8 -*-
"""地面单位三元素防护属性校验。"""
import unittest

from sim import catalog, protection
from sim.domains import GROUND_CATS


class UnitProtectionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.units = catalog.all_units()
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

    def test_design_default_table_is_type_based(self):
        for category in GROUND_CATS:
            self.assertEqual(protection.DESIGN_DEFAULTS.get(category), 0.0)
        u = {"id": "test_ground", "category": "ground_vehicle"}
        self.assertEqual(protection.design_default(u), 0.0)
        protection.ensure_protection(u)
        self.assertEqual(u["protection"], [0.0, 0.0, 0.0])


if __name__ == "__main__":
    unittest.main()
