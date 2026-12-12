import json
import unittest
from pathlib import Path

from iraq_workload import workload

DATA = Path(__file__).resolve().parents[1] / "data"
PROFILE = json.loads((DATA / "ai-ready/iraq-workload.json").read_bytes())
SITE = json.loads((DATA / "country-profiles/iraq-example.json").read_bytes())


class WorkloadTest(unittest.TestCase):
    def test_finite_power_and_nonrecurring_training(self):
        entry = workload(PROFILE, SITE, 1e6, 0)
        self.assertAlmostEqual(entry["gwh"], 147.25)
        self.assertAlmostEqual(entry["fx"], 65)
        self.assertAlmostEqual(entry["cost"], 65 + 180 + 80 + 147.25 * 0.12)
        self.assertEqual(workload(PROFILE, SITE, 1e6, 1e6)["training"], 0)
        self.assertAlmostEqual(workload(PROFILE, SITE, 1e8, 0)["gwh"], 850)
        self.assertEqual(workload(PROFILE, SITE, 0, 1e6)["cost"], 0)

    def test_reject_bad_units_and_profiles(self):
        for p, s in (({"pue": 0.8}, {}), ({"availability": 1.1}, {}), ({}, {"currency": "IQD"})):
            with self.assertRaises(ValueError):
                workload(PROFILE | p, SITE | s, 1e6, 0)

    def test_delivered_power_and_funded_renewal(self):
        from iraq_workload import service
        stock = {}
        zero = service(PROFILE, SITE, 1e6, 0, 0, stock, 0)
        self.assertEqual((zero["users"], zero["quality"], zero["cost"]), (0, 0, 0))
        for age in range(1, 5):
            limited = service(PROFILE, SITE, 1e6, 0, 73.625, stock, age)
            self.assertAlmostEqual(limited["users"], 500000)
            self.assertAlmostEqual(limited["quality"], 0.475)
        rebuilt = service(PROFILE, SITE, 1e6, 0, 850, stock, 5)
        self.assertAlmostEqual(rebuilt["renewal"], 44)
        self.assertAlmostEqual(rebuilt["users"], 400000)
        self.assertAlmostEqual(stock["cash"], 8.8)
