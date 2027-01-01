import unittest

import numpy as np

from workflow.common.management_gateway import resolve_management_command
from workflow.domains.modeling_studio import contour_shape, contract, surface
from workflow.tests.test_modeling_surface import sheet


class LevelBrushTest(unittest.TestCase):
    def setUp(self):
        self.p, self.f = sheet()
        self.edit = {
            "operation": "levelBrush",
            "center": [0, 0, 0],
            "radius": 0.04,
            "strength": 0.75,
            "maxMove": 0.002,
        }

    def run_patch(self, **fields):
        report = {}
        q, _ = surface.patch(
            self.p,
            self.f,
            dict(self.edit, **fields),
            surface.surface_data(self.p, self.f),
            level_report=report,
        )
        return q, report

    def test_depression_and_peak(self):
        for sign, mode, ignored in ((1, "fill", "scrape"), (-1, "scrape", "fill")):
            self.p[144, 2] = sign * -0.002
            q, r = self.run_patch(mode=mode)
            self.assertAlmostEqual(q[144, 2], sign * -0.0005)
            self.assertLess(r["afterMaeMm"], r["beforeMaeMm"])
            self.assertAlmostEqual(r["centerAfterMm"], sign * -0.5)
            self.assertAlmostEqual(
                self.run_patch(mode=ignored)[0][144, 2], sign * -0.002
            )
            self.assertAlmostEqual(
                self.run_patch(maxMove=0.0002)[0][144, 2], sign * -0.0018
            )

    def test_ring_outlier_and_locks(self):
        self.p[144, 2] = 0
        self.p[149, 2] = 0.003
        q, _ = self.run_patch(locked=[145])
        old, _ = self.run_patch(operation="match")
        self.assertLess(abs(q[144, 2]), abs(old[144, 2]))
        np.testing.assert_array_equal(q[[145, 149]], self.p[[145, 149]])

    def test_route_and_rejection(self):
        self.assertEqual(
            resolve_management_command(
                contract.STUDIO_SERVICE_NAME, contract.PREVIEW_LEVEL, {}
            ),
            ("POST", "/modeling-studio/studio-preview-level-brush"),
        )
        for edit in (
            {"radius": 0.001},
            {"maxMove": 0.005},
            {"mode": "unknown"},
            {"locked": [144]},
        ):
            with self.assertRaises(ValueError):
                self.run_patch(**edit)
        with self.assertRaises(ValueError):
            contour_shape.preview_level(None, {"project": "p", "reviewId": "id"})
