import unittest

import numpy as np

from scripts import head_oral_preview as oral


class OralPreviewTests(unittest.TestCase):
    def test_cut_reuses_outer_border_and_caps_throat(self):
        angle = np.arange(48) * np.pi / 24
        ring = np.c_[
            26 * np.cos(angle), oral.CENTER + 8 * np.sin(angle), np.full(48, 83)
        ]
        points = np.vstack([ring, [0, oral.CENTER, 85]])
        ids = np.arange(48)
        faces = np.c_[ids, np.roll(ids, -1), np.full(48, 48)]
        p, f, weights, used = oral.cavity(points, faces)
        self.assertNotIn(48, used)
        np.testing.assert_allclose(p[:48] * 1000, ring)
        self.assertTrue(((0 <= weights) & (weights <= 1)).all())
        edges = f[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2)
        unique, counts = np.unique(np.sort(edges, axis=1), axis=0, return_counts=True)
        self.assertEqual((counts == 1).sum(), 48)
        self.assertTrue((unique[counts == 1] < 48).all())
        self.assertEqual(len(np.unique(edges, axis=0)), len(edges))
        self.assertEqual(len(p) - len(unique) + len(f), 1)
