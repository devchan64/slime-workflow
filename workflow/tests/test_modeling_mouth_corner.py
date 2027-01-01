import unittest
import numpy as np
from workflow.domains.modeling_studio import (
    replay_mouth_corner as corner,
    replay_review,
)


class MouthCornerTest(unittest.TestCase):
    def test_symmetry_seam_height_and_protected_regions(self):
        sample = (
            np.array(
                [
                    [0, 769, 85],
                    [20, 769, 80],
                    [-20, 769, 80],
                    [22, 788, 82],
                    [21, 750, 81],
                    [20, 769, 47],
                    [44, 769, 60],
                ],
                float,
            )
            / 1000
        )
        original = sample.copy()
        updated = corner.shape(sample)
        np.testing.assert_array_equal(sample, original)
        np.testing.assert_array_equal(updated[:, 1], sample[:, 1])
        np.testing.assert_array_equal(updated[[0, 3, 4, 5, 6]], sample[[0, 3, 4, 5, 6]])
        np.testing.assert_array_equal(updated[1], updated[2] * [-1, 1, 1])
        self.assertLess(updated[1, 2], sample[1, 2])
        self.assertGreater(updated[1, 0], sample[1, 0])

    def test_missing_baseline_cannot_create_partial_candidate(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        self.assertIs(replay_review.RECIPES["mouthCorner"][0], corner.from_reviews)
        with TemporaryDirectory() as folder:
            root = Path(folder)
            with self.assertRaises(ValueError):
                corner.from_reviews(root)
            self.assertEqual(list(root.iterdir()), [])
