import unittest

import numpy as np

from scripts import head_contour_passes as tool


class ContourTest(unittest.TestCase):
    def setUp(self):
        sheet = np.array([[0, 0, 1.9], [1, 0, 2.1], [0, 1, 1.8], [1, 1, 2.3]], float)
        self.p = np.vstack((sheet, sheet + [4, 0, 0]))
        f = np.array([[0, 1, 2], [2, 1, 3]])
        self.f = np.vstack((f, f + 4))
        self.stroke = tool.Stroke("독립선", tool.Z_AXIS, 2, 1, 0.1)

    def test_selected_line(self):
        result, groups = tool.move(self.p, self.f, self.stroke, [0])
        self.assertEqual(len(groups), 1)
        self.assertEqual(len(groups[0]), 3)
        np.testing.assert_allclose(result[:4, 2], self.p[:4, 2] + 0.1)
        np.testing.assert_array_equal(result[4:], self.p[4:])
        tool.verify(self.p, result, groups, self.stroke)
        result[0, 2] += 0.1
        with self.assertRaises(ValueError):
            tool.verify(self.p, result, groups, self.stroke)

    def test_reject_inversion(self):
        with self.assertRaises(ValueError):
            tool.move(self.p, self.f, tool.Stroke("과도한 이동", tool.Z_AXIS, 2, 1, 2))

    def test_mirrored_motion(self):
        p = self.p[:, ::-1].copy()
        p[4:, 0] *= -1
        result, groups = tool.move(
            p, self.f, tool.Stroke("대칭", tool.X_AXIS, 2, 1, 0.1)
        )
        self.assertEqual(len(groups), 2)
        np.testing.assert_allclose(result[:4, 0], -result[4:, 0])
