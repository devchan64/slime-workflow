import unittest

import numpy as np

from scripts import ear_warp_loft as loft


class LoftTests(unittest.TestCase):
    def test_open_rim_preserved_and_faces_oriented(self):
        angles = np.arange(64) * np.pi / 32
        rim = np.column_stack(
            (np.full(64, 65), 814 + 34 * np.cos(angles), -19 - 24 * np.sin(angles))
        )
        p = np.vstack([rim, [80, 814, -19]]) * 0.001
        faces = np.column_stack(
            (np.arange(64), np.full(64, 64), np.roll(np.arange(64), -1))
        )

        def sample(y):
            return np.full_like(y, 92), np.zeros_like(y), np.zeros_like(y)

        v, f = loft.loft(p, faces, sample)
        np.testing.assert_allclose(v[:64], p[:64])
        _, counts, wrong = loft.surface.edge_table(f)
        self.assertEqual(wrong, 0)
        self.assertEqual(int((counts == 1).sum()), 64)
        self.assertEqual(int(counts.max()), 2)
        self.assertTrue(np.isfinite(v).all())
        with self.assertRaises(ValueError):
            loft.loft(p, faces, sample, tilt=2)

    def test_missing_common_depth_rejected(self):
        grid = {
            "frontXY": np.zeros((20, 2)),
            "rearXY": np.zeros((20, 19, 2)),
            "common": np.zeros((20, 19), bool),
        }
        with self.assertRaises(ValueError):
            loft.reference(
                grid,
                [
                    {
                        "yaw": 45 * i,
                        "elevation": 0,
                        "scale": 1,
                        "offsetX": 0,
                        "offsetY": 0,
                    }
                    for i in range(8)
                ],
            )
