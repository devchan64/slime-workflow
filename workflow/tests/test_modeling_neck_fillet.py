import unittest

import numpy as np

from workflow.domains.modeling_studio import neck_fillet


class NeckFilletTests(unittest.TestCase):
    def test_reject_unrelated_mesh_before_parsing(self):
        with self.assertRaisesRegex(ValueError, "기준본"):
            neck_fillet.apply_generated(b"unrelated", 1)

    def test_strength_and_identity(self):
        points = np.zeros((1, 3))
        for value in (True, -1, 1.1, float("nan")):
            with self.assertRaises(ValueError):
                neck_fillet.shape(points, [], value)
        result = neck_fillet.shape(points, [], 0)
        np.testing.assert_array_equal(result, points)
        self.assertFalse(np.shares_memory(result, points))

    def test_flat_patch_preserves_plane_and_rejects_missing_partner(self):
        points = (
            np.array(
                [[x, 735, z] for x in range(-10, 11) for z in range(20, 41)],
                dtype=float,
            )
            / 1000
        )
        faces = np.array(
            [
                triangle
                for i in range(420)
                if i % 21 != 20
                for triangle in ((i, i + 1, i + 21), (i + 1, i + 22, i + 21))
            ]
        )
        np.testing.assert_allclose(neck_fillet.shape(points, faces, 1), points)
        points[0, 0] -= 0.0001
        with self.assertRaisesRegex(ValueError, "좌우"):
            neck_fillet.neck_shift(points, faces)
