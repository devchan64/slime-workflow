import unittest

import numpy as np

from scripts import head_upper_arch as lids


class ArchTests(unittest.TestCase):
    def test_radius_symmetry_and_direction(self):
        p = (
            np.array([[32, 838, 69], [49, 835, 62], [0, 838, 69], [32, 824, 69]])
            * 0.001
        )
        q = lids.arch(p, 0.6)
        mirror = np.array([-1, 1, 1])
        np.testing.assert_allclose(q * mirror, lids.arch(p * mirror, 0.6))
        self.assertGreater(q[0, 1], p[0, 1])
        self.assertLess(q[1, 1], p[1, 1])
        np.testing.assert_array_equal(p[2:], q[2:])
        center = np.array([0.0345, 0.8298, 0.051])
        np.testing.assert_allclose(
            np.linalg.norm(p - center, axis=1),
            np.linalg.norm(q - center, axis=1),
            atol=1e-12,
        )

    def test_wrong_source(self):
        with self.assertRaises(ValueError):
            lids.build(b"bad", 0.6)

    def test_root_offset_stays_constant(self):
        base = np.array([[0.032, 0.838, 0.069], [0.049, 0.835, 0.062]])
        offset = np.array([0, 0, lids.replay_lashes.ROOT_GAP_MM / 1000])
        strip = np.repeat(base + offset, 12, axis=0)
        strip[:, 1] += np.tile(np.linspace(-0.0002, 0.0002, 12), 2)
        moved = lids.shape_part(strip, 0.6, 8)
        np.testing.assert_allclose(
            (moved[::12] + moved[11::12]) / 2, lids.arch(base, 0.6) + offset, atol=1e-12
        )
