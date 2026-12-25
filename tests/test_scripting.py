#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""载具控制脚本（条件规则）纯逻辑测试。"""

import unittest

from sim import scripting


class ScriptConditionsTests(unittest.TestCase):
    def test_empty_conditions_never_match(self):
        self.assertFalse(scripting.conditions_match({}, {"fuel_pct": 1.0}))
        self.assertFalse(scripting.conditions_match(None, {"fuel_pct": 1.0}))

    def test_fuel_below(self):
        self.assertTrue(scripting.conditions_match(
            {"fuel_below_pct": 20}, {"fuel_pct": 20.0}))
        self.assertFalse(scripting.conditions_match(
            {"fuel_below_pct": 20}, {"fuel_pct": 20.1}))

    def test_all_conditions_are_and(self):
        when = {"fuel_below_pct": 30, "damage_above_pct": 50,
                "under_attack": True}
        self.assertTrue(scripting.conditions_match(
            when, {"fuel_pct": 20, "damage_pct": 60, "under_attack": True}))
        self.assertFalse(scripting.conditions_match(
            when, {"fuel_pct": 20, "damage_pct": 40, "under_attack": True}))
        self.assertFalse(scripting.conditions_match(
            when, {"fuel_pct": 20, "damage_pct": 60, "under_attack": False}))

    def test_contact_within_km(self):
        self.assertTrue(scripting.conditions_match(
            {"contact_within_km": 100}, {"hostile_contact_km": 80}))
        self.assertFalse(scripting.conditions_match(
            {"contact_within_km": 100}, {"hostile_contact_km": 120}))
        self.assertFalse(scripting.conditions_match(
            {"contact_within_km": 100}, {"hostile_contact_km": None}))

    def test_time_after_min(self):
        self.assertTrue(scripting.conditions_match(
            {"time_after_min": 2}, {"sim_seconds": 120}))
        self.assertFalse(scripting.conditions_match(
            {"time_after_min": 2}, {"sim_seconds": 119}))

    def test_ammo_below(self):
        self.assertTrue(scripting.conditions_match(
            {"ammo_below_pct": 10}, {"ammo_pct": 9.9}))
        self.assertFalse(scripting.conditions_match(
            {"ammo_below_pct": 10}, {"ammo_pct": 10.1}))


class ScriptSummaryTests(unittest.TestCase):
    def test_condition_and_action_summary(self):
        rule = {
            "name": "低油返航",
            "enabled": True,
            "once": True,
            "when": {"fuel_below_pct": 20, "under_attack": True},
            "action": {"type": "rtb"},
        }
        text = scripting.rule_summary(rule)
        self.assertIn("低油返航", text)
        self.assertIn("燃油≤20%", text)
        self.assertIn("受到攻击", text)
        self.assertIn("自动返航", text)

    def test_patrol_and_emcon_summary(self):
        self.assertIn(
            "当前点巡逻 40km",
            scripting.action_summary({"type": "patrol", "radius_km": 40}))
        self.assertIn(
            "雷达被动", scripting.action_summary({
                "type": "emcon", "radar": "passive",
                "sonar": "active", "oecm": "passive",
            }))


if __name__ == "__main__":
    unittest.main()
