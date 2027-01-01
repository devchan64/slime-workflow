import unittest
import numpy as np
from scripts.ear_profile_loss import SectionEnvelope


class EnvelopeTest(unittest.TestCase):
    def test_translation_and_gradient(self):
        xy = [[1000, 0], [1001, 2], [1000, 4], [1002, 0], [1002, 4]]
        section = SectionEnvelope(xy, [[0, 1], [2, 1], [3, 4], [0, 3]], [0, 1, 2, 3])
        np.testing.assert_allclose(section.displacement(np.ones(5))[0], 1)
        shift = np.arange(5) * 0.25
        _, matrix = section.displacement(shift)
        for j, step in enumerate(np.eye(5) * 1e-4):
            diff = (
                section.displacement(shift + step)[0]
                - section.displacement(shift - step)[0]
            )
            np.testing.assert_allclose(diff / 2e-4, matrix.toarray()[:, j], atol=1e-8)

    def test_missing_row(self):
        with self.assertRaises(ValueError):
            SectionEnvelope([[1, 0], [2, 1]], [[0, 1]], [0, 1])
