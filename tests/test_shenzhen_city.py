# -*- coding: utf-8 -*-
"""深圳城市区域首版数据校验。"""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CITY = ROOT / "data" / "cities" / "cities_cn_shenzhen.json"


class ShenzhenCityDataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(CITY.read_text(encoding="utf-8"))
        cls.regions = cls.data["regions"]

    def test_city_scope_and_regions(self):
        self.assertEqual(self.data["id"], "city_cn_shenzhen")
        self.assertEqual(self.data["category"], "city")
        self.assertEqual(self.data["gb_code"], "440300")
        self.assertEqual(len(self.regions), 11)
        names = {r["name"] for r in self.regions}
        self.assertIn("福田区", names)
        self.assertIn("大鹏新区", names)
        self.assertIn("深汕特别合作区", names)
        self.assertEqual([r["gb_code"] for r in self.regions].count(None), 2)
        self.assertEqual(self.data["hierarchy"],
                         ["city", "region", "facility_or_key_area"])
        self.assertEqual(self.data["unit_kinds"], ["facility", "key_area"])
        self.assertEqual(self.data["facility_layer_status"],
                         "candidate_selection")
        self.assertEqual(self.data["key_area_layer_status"],
                         "candidate_selection")
        facilities = [f for r in self.regions for f in r["facilities"]]
        key_areas = [a for r in self.regions for a in r["key_areas"]]
        self.assertEqual(len(facilities), 23)
        self.assertEqual(len(key_areas), 19)
        self.assertEqual(len(facilities) + len(key_areas), 42)
        for region in self.regions:
            self.assertTrue(region["facilities"], region["name"])
            self.assertTrue(region["key_areas"], region["name"])
            self.assertEqual(region["facility_status"], "candidate_list")
            self.assertEqual(region["key_area_status"], "candidate_list")
        for unit in facilities + key_areas:
            self.assertIn("source_plan_url", unit)
            self.assertTrue(unit["source_plan_url"].startswith("https://"))
            self.assertIsNone(unit["economic_impact_constants"])
        self.assertIn("深圳市人民政府（市民中心）",
                      {f["name"] for f in facilities})
        self.assertTrue(all(f["kind"] == "facility" for f in facilities))
        self.assertTrue(all(a["kind"] == "key_area" for a in key_areas))
        self.assertEqual(self.data["unit_states"],
                         ["normal", "destroyed", "enemy_occupied"])
        self.assertEqual(self.data["state_labels"], {
            "normal": "正常",
            "destroyed": "损毁",
            "enemy_occupied": "敌方占领",
        })
        for unit in facilities + key_areas:
            self.assertEqual(unit["state"], "normal")
            self.assertEqual(unit["owner_nation"], "CN")
            self.assertIsNone(unit["occupier"])
            self.assertEqual(unit["state_history"], [])
        effects = self.data["state_effects"]
        self.assertEqual(effects["normal"]["owner_output"], 1.0)
        self.assertEqual(effects["destroyed"]["owner_output"], 0.0)
        self.assertEqual(effects["enemy_occupied"]["owner_output"], 0.0)
        self.assertEqual(effects["enemy_occupied"]["occupier_output"], 1.0)

    def test_totals_match_regions(self):
        self.assertEqual(sum(r["gdp_cny"] for r in self.regions),
                         self.data["gdp_cny"])
        self.assertEqual(sum(r["population"] for r in self.regions),
                         self.data["population"])
        self.assertAlmostEqual(
            sum(r["land_area_km2"] for r in self.regions),
            self.data["land_area_km2"], places=2)
        self.assertEqual(self.data["reference_year"], 2024)

    def test_impact_constants_sum_to_one(self):
        for key in ("gdp_share", "population_share", "primary_share",
                    "secondary_share", "tertiary_share"):
            total = sum(r["economic_impact_constants"][key]
                        for r in self.regions)
            self.assertAlmostEqual(total, 1.0, places=5, msg=key)

    def test_sources_and_sectors(self):
        source = self.data["sources"][0]
        self.assertEqual(source["id"], "shenzhen_yearbook_2025")
        self.assertEqual(source["reference_year"], 2024)
        for r in self.regions:
            for key in ("primary", "secondary", "tertiary"):
                self.assertGreaterEqual(r["sector_gva_cny"][key], 0)
            self.assertIn("data_quality", r)


if __name__ == "__main__":
    unittest.main()
