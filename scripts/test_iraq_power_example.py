"""Regression checks for the worked example in data/ai-ready/README.md."""

import unittest
from importlib.util import find_spec

from iraq_power_example import simulate


@unittest.skipUnless(find_spec("physical"), "Set PYTHONPATH to EcoCollect/national")
class JointServiceTest(unittest.TestCase):
    def test_monthly_dispatch_reconciles_with_annual_service(self):
        slots, rows = simulate()
        for process, percent in (
            ("water", 84.94),
            ("repair", 54.81),
            ("digital", 24.68),
            ("ordinary", 24.68),
            ("computing", 32.21),
        ):
            self.assertEqual(round(100 * slots[process], 2), percent)
        ordinary = slots["ordinary"] * (100 - slots["essential_gwh"])
        self.assertAlmostEqual(slots["allocated_gwh"] + ordinary, 60)
        process_gwh = 2 * sum(slots[k] for k in ("water", "repair", "digital"))
        available = 60 - slots["essential_gwh"] - ordinary - process_gwh
        self.assertAlmostEqual(12 * available, rows[0]["used_gwh"])

    def test_power_recovery_still_needs_funded_equipment(self):
        slots, rows = simulate()
        self.assertAlmostEqual(slots["essential_gwh"], 37.28)
        self.assertAlmostEqual(slots["computing"], 0.3221146854954678)
        first, last = rows[0], rows[-1]
        self.assertAlmostEqual(first["offered_gwh"], 47.43138743920763)
        self.assertAlmostEqual(first["active_seats"], 322114.6854954678)
        self.assertAlmostEqual(first["training_m"], 57.98064338918421)
        self.assertAlmostEqual(first["cost_m"], 117.46556235963226)
        self.assertAlmostEqual(first["quality"], 0.3060089512206944)
        self.assertEqual(last["year"], 2032)
        self.assertAlmostEqual(last["offered_gwh"], 147.25)
        self.assertAlmostEqual(last["used_gwh"], first["used_gwh"])
        self.assertAlmostEqual(last["cost_m"], first["cost_m"] - first["training_m"])
        self.assertAlmostEqual(last["renewal_m"], 35.43261540450146)
        self.assertAlmostEqual(last["closing_fund_m"], first["levy_m"])
        for i, r in enumerate(rows):
            self.assertAlmostEqual(r["training_m"], first["training_m"] if i == 0 else 0)
            self.assertLessEqual(r["renewal_m"], r["opening_fund_m"])
            self.assertAlmostEqual(
                r["opening_fund_m"] - r["renewal_m"] + r["levy_m"], r["closing_fund_m"]
            )

    def test_zero_work_before_renewal_and_higher_supply(self):
        _, outage = simulate(0)
        self.assertGreater(outage[-1]["offered_gwh"], 0)
        self.assertTrue(all(r["active_seats"] == r["cost_m"] == 0 for r in outage))
        self.assertGreater(simulate(90)[1][-1]["active_seats"], simulate(60)[1][-1]["active_seats"])
        for invalid in (-1, 101, float("nan")):
            with self.assertRaises(ValueError):
                simulate(invalid)
