import unittest

import numpy as np

from scripts import ear_contour_pins as pins
from scripts import ear_outer_line
from scripts import ear_outline_guard as guard
from scripts import ear_pair_surface as fit
from scripts import map_ear_pairs as pairs


class EarPairTests(unittest.TestCase):
    def test_back_camera_already_reverses_horizontal_axis(self):
        front = (np.zeros(3), np.eye(3))
        rear = (np.array([50, 4, 0]), np.diag([-2, 2, -1]))
        sample = np.array([10, 5, 3])
        back = pairs.reproject(sample, front, rear)
        np.testing.assert_allclose(back, [30, 14, -3])
        np.testing.assert_allclose(pairs.reproject(back, rear, front), sample)

    def test_drawing_interval(self):
        self.assertEqual(pairs.classify(8, 5, 9), (pairs.INSIDE, 0))
        self.assertEqual(pairs.classify(8, 5, 3), (pairs.OUTSIDE, -1))
        self.assertEqual(pairs.classify(8, 5, 10), (pairs.OUTSIDE, 1))
        self.assertEqual(pairs.classify(8, 1, 3), (pairs.HOLD, None))

    def test_no_crossing_after_gap_or_direction_mismatch(self):
        for gap in (np.nan, 10):
            self.assertFalse(pairs.crossings([0, -1, gap, 1, 4], 3))
        self.assertFalse(pairs.trace([[0, 4], [0, -4], [0, 4]])[0])

    def test_edge_offset_can_invert_inner_surface(self):
        rows = [
            {
                "samples": [
                    {"estimatedMm": 28, "meshMm": 5},
                    {"estimatedMm": 20, "meshMm": 8},
                ]
            }
        ]
        self.assertEqual(pairs.thickness_check(rows)["reversedAfterOffset"], 1)
        self.assertIsNone(pairs.thickness_check([]))

    def test_surface_limits_front_shift_and_rejects_gap(self):
        samples = [
            {"frontMm": 3, "backMm": -1, "estimatedMm": 4}
            for _ in range(pairs.BAND - pairs.INSET + 1)
        ]
        rows = [{"y": i, "gapPx": 4, "midX": 12, "samples": samples} for i in range(3)]
        edges = [{"y": i, "x": [10, 11, 10]} for i in range(3)]
        report = {
            "sourceHash": fit.DIGEST,
            "frontBack": {"rows": rows},
            "reports": [{"rows": edges}],
        }
        np.testing.assert_allclose(fit.displacement(report)[:, 2], 1)
        rows[1]["samples"] = []
        with self.assertRaises(ValueError):
            fit.displacement(report)

    def test_regression_tracks_each_row(self):
        base = [
            {
                "y": y,
                "state": pairs.INSIDE,
                "errorPx": 0,
                "pairs": [{"levelMm": 3, "direction": 1, "errorPx": 0}],
            }
            for y in range(3)
        ]
        candidate = [dict(base[0], errorPx=-1), dict(base[1], pairs=[])]
        self.assertEqual(
            pairs.regression(base, candidate),
            {"worse": [0], "missing": [2], "lostContours": [1], "worseContours": []},
        )

    def test_outer_tip_starts_both_paths(self):
        points = np.array(
            [[x, y, z] for x, z in [(4, 2), (0, 0), (5, -2)] for y in (0, 2)], float
        )
        faces = np.array([[0, 1, 2], [1, 2, 3], [2, 3, 4], [3, 4, 5]])
        edge, (front, back) = ear_outer_line.section(points, faces, 1)
        self.assertEqual(edge, (2, 3))
        np.testing.assert_allclose(front[0], back[0])
        np.testing.assert_allclose(front[-1], [4, 1, 2])
        np.testing.assert_allclose(back[-1], [5, 1, -2])
        points[:2, 0] = -1
        with self.assertRaises(ValueError):
            ear_outer_line.section(points, faces, 1)

    def test_fold_measure_is_separate_from_outer_error(self):
        line = np.array([[x, 0, 0] for x in (2, 4, 6, 5, 7)], float)
        row = {"tip": line[0], "target": 2, "back": line}
        stats = ear_outer_line.fold_metrics([row])
        self.assertEqual(stats["meanReturnPx"], 1)
        self.assertEqual(stats["outerMaePx"], 0)
        corrected = line[:, 0] - fit.fold_offsets(line)
        np.testing.assert_array_equal(corrected, [2, 4, 5, 5, 7])

    def test_raster_limit_preserves_existing_excess(self):
        low, high = guard.interval({"x": [66, 60.8, 58]})
        self.assertEqual(np.ceil(low), 58)
        self.assertEqual(np.ceil(high), 67)
        low, high = guard.interval({"x": [61, 61.8, 62]})
        self.assertEqual(np.ceil(high), 62)
        self.assertEqual(np.ceil(low), 60)

    def test_oblique_targets_only_supported_protrusions(self):
        rows = [{"y": i, "errorPx": v} for i, v in enumerate([-5, None, 2, 0, -4])]
        values = fit.oblique_request(rows, np.arange(-1, 6))
        self.assertTrue(0 < values[1] <= 5)
        self.assertTrue(0 < values[5] <= 4)
        np.testing.assert_array_equal(values[[0, 2, 3, 4, 6]], 0)

    def test_matched_contour_can_still_drift(self):
        pair = {"levelMm": 0, "direction": -1, "errorPx": 0}
        row = {"y": 185, "state": pairs.INSIDE, "errorPx": 0, "pairs": [pair]}
        changed = dict(row, pairs=[dict(pair, errorPx=3)])
        self.assertEqual(pairs.regression([row], [changed])["worseContours"], [185])

    def test_contour_protection_is_local(self):
        rows = [{"y": 10, "x": [4, 5, 6], "pairs": [{"offsetPx": [7, 8, 9]}]}]
        points = np.array([[6, 10, 0], [15, 10, 0], [38, 10, 0], [8, 27, 0]])
        np.testing.assert_allclose(fit.contour_mobility(points, rows), [0, 0, 1, 1])

    def test_pin_mask_keeps_interpolation_endpoints(self):
        rows = [{"x": [1, 2, 4], "y": 2, "pairs": [{"offsetPx": [1, 2, 4.3]}]}]
        mask = pins.sample_mask((pairs.OFFSET + 3, 12), rows)
        np.testing.assert_array_equal(np.flatnonzero(mask[-1]), np.arange(3, 10))
        with self.assertRaises(ValueError):
            pins.sample_mask((pairs.OFFSET + 3, 9), rows)

    def test_pins_leave_distant_candidate_unchanged(self):
        p = np.array([[0, 0, 0], [0.003, 0, 0], [0.009, 0, 0]])
        q = p + 0.001
        r = pins.attenuate(p, q, [0], 6)
        np.testing.assert_allclose(r[0], p[0])
        np.testing.assert_allclose(r[1], (p[1] + q[1]) / 2)
        np.testing.assert_allclose(r[2], q[2])
