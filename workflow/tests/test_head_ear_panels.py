import unittest

import numpy as np

from scripts import head_ear_panels as panel


class PanelTest(unittest.TestCase):
    def lines(self):
        xy = np.array([[4.0, 2.0], [6.0, 4.0]])
        return [
            panel.Line(
                str(i),
                panel.UPPER,
                i,
                10.0 + 4 * i,
                xy,
                np.full(2, 12.0),
                np.full(2, 12.0),
            )
            for i in range(2)
        ]

    def test_one_height_per_connected_curve(self):
        for view, axis in ((panel.FRONT, 2), (panel.SIDE, 0)):
            result = panel.points(view, self.lines()[0], 4.3)
            np.testing.assert_array_equal(result[:, axis], [4.3, 4.3])

    def test_order_requires_slack_even_when_each_line_fits(self):
        lines = self.lines()
        pairs = panel.neighbors(lines)
        self.assertEqual(pairs, [(0, 1)])
        amount, _, _ = panel.minimum_slack(
            lines, np.array([[-1.0, 1.0]]), np.array([4.0])
        )
        self.assertAlmostEqual(amount, 0.6)
        fitted = panel.fit(lines, pairs, strict=True)
        self.assertGreaterEqual(fitted[1] - fitted[0], 1.2 - 1e-6)
        self.assertLessEqual(max(abs(fitted - 12.0)), 1.0)

    def test_impossible_contour_rejected(self):
        lines = self.lines()
        lines[1].lower[:] = 3
        lines[1].upper[:] = 4
        with self.assertRaises(ValueError):
            panel.fit(lines, panel.neighbors(lines), strict=True)
