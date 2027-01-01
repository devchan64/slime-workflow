import unittest
from copy import deepcopy

from scripts.check_jaw_transition import compare


class JawTransitionTest(unittest.TestCase):
    def setUp(self):
        self.before = {
            "jaw": [
                {
                    "slot": i,
                    "startX": 156,
                    "target": [332, 329, 330],
                    "actual": [337, 334, 335],
                }
                for i in (0, 1, 7, 2, 6)
            ],
            "p95Mm": {"underChin": 0.015},
        }
        self.after = deepcopy(self.before)
        self.report = {"before": self.before, "after": self.after}

    def test_peak_despite_mean_gain(self):
        self.after["jaw"][-1]["actual"] = [338, 335, 330]
        result = compare(self.report)
        self.assertFalse(result["passed"])
        last = result["views"][-1]
        self.assertLess(last["meanDeltaPx"], 0)
        self.assertEqual(last["peakDeltaPx"], 1)
        self.assertEqual([v["x"] for v in last["exceeded"]], [156, 157])

    def test_surface_alone(self):
        self.assertTrue(compare(self.report)["passed"])
        self.after["p95Mm"]["underChin"] = 0.019
        self.assertFalse(compare(self.report)["passed"])

    def test_unmatched_traces(self):
        self.after["jaw"][0]["startX"] += 1
        with self.assertRaises(ValueError):
            compare(self.report)
        self.after["jaw"].pop(0)
        with self.assertRaises(ValueError):
            compare(self.report)
