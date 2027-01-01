import unittest
from unittest.mock import patch
import numpy as np
from scripts.ear_batch_frames import frames
from scripts.review_auricle_fold import visible
from workflow.domains.modeling_studio import depth_contours as dc, head_sheet


class BatchFramesTest(unittest.TestCase):
    def test_reveal_background_and_compare_depth_before_rounding(self):
        h = (dc.FRAME_IMAGE_SHAPE[0] - head_sheet.SIZE) // 2 + 20
        triangle = np.array([[20, h, 2], [26, h, 2], [20, h + 6, 2]], float)
        points = np.vstack([triangle, triangle])
        faces = np.arange(6).reshape(2, 3)
        models = []
        for dz in (1, 0, -1, -1e-9):
            other = points.copy()
            other[3:, 2] += dz
            models.append(other)
        shifted = points.copy()
        shifted[3:, 0] += 10
        models.append(shifted)
        with patch.object(dc, "project", side_effect=lambda p, i, v: p):
            for batch in (models, models[:1], [points, points + 1]):
                for p, result in zip(batch, frames(batch, faces, 0, {}), strict=True):
                    for expected, actual in zip(
                        visible(p, faces, 0, {}), result, strict=True
                    ):
                        np.testing.assert_array_equal(actual, expected)

    def test_invalid_shape(self):
        with self.assertRaises(ValueError):
            next(
                frames(
                    [np.zeros((3, 3)), np.zeros((2, 3))], np.array([[0, 1, 2]]), 0, {}
                )
            )
