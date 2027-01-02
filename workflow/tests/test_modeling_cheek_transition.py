import unittest

import numpy as np

from scripts import head_cheek_transition as cheek
from scripts.head_cheek_review import contrast


class CheekTests(unittest.TestCase):
    def test_symmetric_lift_stops_at_seam(self):
        p = np.tile([0.053, 0.82, 0.067], (cheek.LID_END, 1))
        p[1, 0] *= -1
        p[2] = [0.0345, 0.820, 0.064]
        q = cheek.shape(p, 1.6)
        self.assertGreater(q[0, 2], p[0, 2])
        self.assertEqual(q[0, 2], q[1, 2])
        self.assertEqual(q[2, 2], p[2, 2])
        layers = q[cheek.LID_START :].reshape(2, 31, 112, 3)
        np.testing.assert_array_equal(layers[:, 15:17, :, 2], 0.067)
        np.testing.assert_array_equal(q[:, :2], p[:, :2])

    def test_invalid_source_and_depth(self):
        with self.assertRaises(ValueError):
            cheek.build(b"", 1.6)
        with self.assertRaises(ValueError):
            cheek.shape(None, 2.1)

    def test_contrast_is_signed(self):
        image = np.full((414, 414, 3), 120, np.uint8)
        image[205:215, :, 1] = 140
        self.assertEqual(contrast(image, 132), -20)
