import unittest

import numpy as np

from scripts.review_auricle_fold import SOURCES
from workflow.domains.modeling_studio import tragus_recess as tool


class TragusRecessTest(unittest.TestCase):
    def test_local_mirrored_recess(self):
        half = (
            np.array([[70, 813, -12], [70, 819, -11], [71, 811, -9], [70, 740, 0]])
            / 1000
        )
        points = np.vstack([half, half * [-1, 1, 1]])
        faces = np.array([[0, 1, 2], [4, 6, 5]])
        result = tool.reshape(points, faces, 1)
        self.assertGreater(result[0, 2], points[0, 2])
        self.assertLess(result[1, 0], points[1, 0])
        np.testing.assert_array_equal(result[3], points[3])
        np.testing.assert_allclose(result[:4] * [-1, 1, 1], result[4:])
        np.testing.assert_allclose(
            tool.reshape(points, faces, 0.5), (points + result) / 2
        )

    def test_source_and_strength(self):
        self.assertEqual(SOURCES[tool.SOURCE], tool.DIGEST)
        for value in (True, -1, 1.1, float("nan")):
            with self.assertRaises(ValueError):
                tool.reshape(None, None, value)
        with self.assertRaises(ValueError):
            tool.apply_generated(b"wrong", 1, b"wrong")
