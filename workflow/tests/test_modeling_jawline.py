import unittest

import numpy as np

from workflow.domains.modeling_studio import jawline


class JawlineTests(unittest.TestCase):
    def setUp(self):
        self.pixels = np.array([[0, 0], [2, 0], [0, 4], [2, 2]], float)
        self.edges = np.array([[0, 1], [0, 2], [1, 3], [2, 3]])

    def test_bottom_edge_uses_vertical_endpoints_and_signed_error(self):
        result = jawline.measure(self.pixels, self.edges, [[0, 3], [2, 1]])
        self.assertAlmostEqual(result["biasPx"], 1)
        self.assertAlmostEqual(result["meanAbsPx"], 1)
        self.assertEqual(len(result["errorsPx"]), 201)

    def test_opposite_errors_do_not_cancel(self):
        result = jawline.measure(self.pixels, self.edges, [[0, 3], [2, 3]])
        self.assertAlmostEqual(result["biasPx"], 0)
        self.assertGreater(result["meanAbsPx"], .49)

    def test_invalid_or_uncovered_trace(self):
        for trace in ([[1, 0], [1, 1]], [[0, 1], [3, 1]], [[0, 1], [2, np.nan]], []):
            with self.subTest(trace=trace), self.assertRaises(ValueError):
                jawline.measure(self.pixels, self.edges, trace)
