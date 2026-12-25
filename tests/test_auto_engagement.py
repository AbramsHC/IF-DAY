#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""自动交战规则回归测试（不依赖 Qt）。"""

import unittest

from sim import behavior, detect, engagement


def _unit(*, roe="free", wcs=None, weapons=None, wra=None, priority_target=None):
    order = {
        "mode": "auto_engage",
        "max_range_m": 250000.0,
        "cooldown_s": 0.0,
    }
    if priority_target:
        order["priority_target"] = priority_target
    return {
        "id": "u1",
        "uid": "u1",
        "pos": [0.0, 0.0],
        "speed_mps": 250.0,
        "heading_deg": 0.0,
        "alt_m": 8000.0,
        "fuel": 1.0,
        "damage": 0.0,
        "weapons": weapons or [{"weapon": "pl_15", "count": 4}],
        "script": {"orders": [order], "index": 0},
        "roe": roe,
        "wcs": wcs or {
            "air": "free", "surface": "free", "sub": "free", "land": "free"
        },
        "wra": wra or engagement.default_wra(),
    }


def _contact(*, category="fighter", distance=50000.0,
             classification="hostile", contact_id="c1", threat=False):
    return {
        "id": contact_id,
        "pos": [distance, 0.0],
        "category": category,
        "classification": classification,
        "hostile": classification == "hostile",
        "threat": threat,
        "dead": False,
        "detected": True,
        "alt_m": 8000.0,
        "speed_mps": 220.0,
    }


class AutoEngagementTests(unittest.TestCase):
    def test_roe_hold_blocks_auto_fire(self):
        unit = _unit(roe="hold")
        events = behavior.tick(unit, 1.0, [_contact()])
        self.assertEqual(events, [])

    def test_wcs_domain_hold_blocks_matching_target(self):
        unit = _unit(wcs={
            "air": "hold", "surface": "free", "sub": "free", "land": "free"
        })
        events = behavior.tick(unit, 1.0, [_contact()])
        self.assertEqual(events, [])

    def test_wcs_allows_other_domains(self):
        unit = _unit(
            weapons=[{"weapon": "yj_18", "count": 2}],
            wcs={"air": "free", "surface": "hold", "sub": "free", "land": "free"},
        )
        events = behavior.tick(
            unit, 1.0, [_contact(category="destroyer", distance=50000.0)])
        self.assertEqual(events, [])

        unit = _unit(
            weapons=[{"weapon": "pl_15", "count": 2}],
            wcs={"air": "free", "surface": "hold", "sub": "free", "land": "free"},
        )
        events = behavior.tick(unit, 1.0, [_contact()])
        self.assertTrue(events and events[0]["type"] == "fire")

    def test_tight_roe_does_not_engage_unknown(self):
        unit = _unit(roe="tight")
        events = behavior.tick(
            unit, 1.0, [_contact(classification="unknown")])
        self.assertEqual(events, [])

    def test_free_roe_can_engage_unknown_only_when_wcs_is_free(self):
        unit = _unit(roe="free")
        events = behavior.tick(
            unit, 1.0, [_contact(classification="unknown")])
        self.assertTrue(events and events[0]["type"] == "fire")

        unit = _unit(roe="free", wcs={
            "air": "tight", "surface": "free", "sub": "free", "land": "free"
        })
        events = behavior.tick(
            unit, 1.0, [_contact(classification="unknown")])
        self.assertEqual(events, [])

    def test_wrong_weapon_domain_does_not_fallback(self):
        unit = _unit(weapons=[{"weapon": "kd_88", "count": 4}])
        events = behavior.tick(unit, 1.0, [_contact()])
        self.assertEqual(events, [])

    def test_weapon_minimum_range_is_respected(self):
        unit = _unit(weapons=[{"weapon": "df_21d", "count": 1}])
        contact = _contact(
            category="ground_vehicle", distance=30000.0)
        events = behavior.tick(unit, 1.0, [contact])
        self.assertEqual(events, [])

    def test_longest_valid_weapon_is_selected(self):
        unit = _unit(weapons=[
            {"weapon": "pl_10", "count": 2},
            {"weapon": "pl_15", "count": 2},
        ])
        events = behavior.tick(unit, 1.0, [_contact()])
        self.assertTrue(events and events[0]["type"] == "fire")
        self.assertEqual(events[0]["weapon"], "pl_15")

    def test_target_without_valid_weapon_is_skipped(self):
        unit = _unit(weapons=[{"weapon": "kd_88", "count": 2}])
        contacts = [
            _contact(category="fighter", distance=10000.0, contact_id="c1"),
            _contact(category="ground_vehicle", distance=50000.0, contact_id="c2"),
        ]
        events = behavior.tick(unit, 1.0, contacts)
        self.assertTrue(events and events[0]["type"] == "fire")
        self.assertEqual(events[0]["target"], "c2")

    def test_wra_max_range_pct_limits_auto_fire(self):
        wra = engagement.default_wra()
        wra["air"]["max_range_pct"] = 0.5
        unit = _unit(wra=wra)
        events = behavior.tick(unit, 1.0, [_contact(distance=150000.0)])
        self.assertEqual(events, [])

        unit = _unit(wra=wra)
        events = behavior.tick(unit, 1.0, [_contact(distance=50000.0)])
        self.assertTrue(events and events[0]["type"] == "fire")

    def test_wra_salvo_limits_shots_per_target(self):
        wra = engagement.default_wra()
        wra["air"]["salvo"] = 2
        unit = _unit(wra=wra)
        contact = _contact()
        self.assertTrue(behavior.tick(unit, 1.0, [contact]))
        self.assertTrue(behavior.tick(unit, 1.0, [contact]))
        self.assertEqual(behavior.tick(unit, 1.0, [contact]), [])

    def test_threat_target_is_prioritized(self):
        unit = _unit()
        contacts = [
            _contact(contact_id="c1", distance=10000.0),
            _contact(contact_id="c2", distance=50000.0, threat=True),
        ]
        events = behavior.tick(unit, 1.0, contacts)
        self.assertTrue(events and events[0]["type"] == "fire")
        self.assertEqual(events[0]["target"], "c2")

    def test_explicit_priority_target_is_prioritized(self):
        unit = _unit(priority_target="c2")
        contacts = [
            _contact(contact_id="c1", distance=10000.0),
            _contact(contact_id="c2", distance=50000.0),
        ]
        events = behavior.tick(unit, 1.0, contacts)
        self.assertTrue(events and events[0]["type"] == "fire")
        self.assertEqual(events[0]["target"], "c2")

    def test_target_priority_rank_order(self):
        self.assertEqual(
            engagement.target_priority_rank({"id": "a", "threat": True}), 1)
        self.assertEqual(
            engagement.target_priority_rank({"id": "a", "hostile": True}), 2)
        self.assertEqual(
            engagement.target_priority_rank({"id": "a", "classification": "unknown"}), 3)
        self.assertEqual(
            engagement.target_priority_rank(
                {"id": "a", "hostile": True}, priority_target="a"), 0)


class DetectionTests(unittest.TestCase):
    RING = {"kind": "radar", "range_m": 200000.0}
    TARGET = {"pos": [50000.0, 0.0], "alt_m": 8000.0}

    def test_radar_passive_does_not_detect(self):
        unit = {
            "category": "destroyer",
            "alt_m": None,
            "emcon": {"radar": "passive"},
        }
        self.assertFalse(detect.sensor_detects(
            unit, self.TARGET, self.RING, 50000.0))

    def test_radar_active_detects(self):
        unit = {
            "category": "destroyer",
            "alt_m": None,
            "emcon": {"radar": "active"},
        }
        self.assertTrue(detect.sensor_detects(
            unit, self.TARGET, self.RING, 50000.0))

    def test_silent_unit_does_not_radiate(self):
        unit = {
            "category": "destroyer",
            "alt_m": None,
            "silent": True,
            "emcon": {"radar": "active"},
        }
        self.assertFalse(detect.sensor_detects(
            unit, self.TARGET, self.RING, 50000.0))


class WithdrawTests(unittest.TestCase):
    def test_low_fuel(self):
        self.assertEqual(
            engagement.withdraw_reason({"fuel": 0.19, "damage": 0.0}),
            "low_fuel")

    def test_heavy_damage(self):
        self.assertEqual(
            engagement.withdraw_reason({"fuel": 1.0, "damage": 0.75}),
            "heavy_damage")

    def test_normal_state(self):
        self.assertIsNone(
            engagement.withdraw_reason({"fuel": 0.8, "damage": 0.1}))

    def test_ammo_exhaustion(self):
        self.assertTrue(engagement.ammo_exhausted({
            "weapons": [{"weapon": "pl_15", "count": 0}]
        }))
        self.assertFalse(engagement.ammo_exhausted({
            "weapons": [{"weapon": "pl_15", "count": 1}]
        }))


if __name__ == "__main__":
    unittest.main()
