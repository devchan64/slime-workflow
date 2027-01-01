import unittest

import numpy as np

from workflow.common.management_gateway import resolve_management_command
from workflow.domains.modeling_studio import contour_shape as shape
from workflow.domains.modeling_studio import contract


class ContourShapeTest(unittest.TestCase):
    def setUp(self):
        self.grid = np.indices((90, 100), dtype=float)
        self.y, self.x = self.grid
        self.valid = np.ones(self.x.shape, bool)
        self.area = {"probe": np.s_[20:70, 20:80]}

    def measure(self, field):
        return shape.compare(self.x, field, self.valid, self.grid, self.area)["probe"]

    def test_direction_keeps_depth_polarity(self):
        for field, expected in ((self.x * 4 + 2, 0), (self.y, 90), (-self.x, 180)):
            self.assertAlmostEqual(self.measure(field)["meanAngleDeg"], expected)

    def test_bent_line_and_inverse_location(self):
        coords = self.grid + np.array([2, 3])[:, None, None]
        report = shape.compare(
            self.x, self.x + (self.y - 45) ** 2 / 40, self.valid, coords, self.area
        )["probe"]
        self.assertGreater(report["meanCurvatureErrorPerPx"], 0)
        np.testing.assert_allclose(
            report["worstBendModelXY"],
            np.array(report["worstBendReferenceXY"]) + [3, 2],
        )

    def test_missing_flat_and_folded(self):
        self.assertEqual(self.measure(self.x * 0)["samples"], 0)
        self.valid[:, 50] = False
        self.assertLess(self.measure(self.x)["samples"], 3000)
        with self.assertRaises(ValueError):
            shape.compare(self.x, self.y, self.valid, self.grid[:, :, ::-1], self.area)
        self.valid[:] = False
        with self.assertRaises(ValueError):
            self.measure(self.y)

    def test_route_and_no_arbitrary_source(self):
        self.assertEqual(
            resolve_management_command(
                contract.STUDIO_SERVICE_NAME, contract.COMPARE_CONTOUR_SHAPE, {}
            ),
            ("POST", "/modeling-studio/studio-compare-contour-shape"),
        )
        with self.assertRaises(ValueError):
            shape.run(
                None, {"project": "sample", "reviewId": "test", "source": "../other"}
            )
