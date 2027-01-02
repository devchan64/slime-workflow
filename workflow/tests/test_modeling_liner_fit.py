import unittest

import numpy as np

from scripts import head_liner_fit as liner


class LinerFitTests(unittest.TestCase):
    def test_mirrored_roots_and_tip(self):
        points = np.tile([0.03, 0.82, 0.07], (liner.STRIP_SIZE * 50, 1))
        result = liner.reshape(points, liner.FIT)
        mirror = np.array([-1, 1, 1])
        np.testing.assert_array_equal(
            liner.reshape(points * mirror, liner.FIT), result * mirror
        )
        for start in (0, liner.STRIP_SIZE - 1):
            np.testing.assert_array_equal(
                result[start :: liner.STRIP_SIZE], points[start :: liner.STRIP_SIZE]
            )
        self.assertGreater(np.linalg.norm(points - result), 0)

    def test_reference_matches_eye_crops(self):
        self.assertEqual(len(liner.OUTLINES), len(liner.eye.CROPS))
        for index in range(len(liner.OUTLINES)):
            ref = liner.target(index)
            self.assertTrue(ref.any())
            self.assertEqual(ref.shape, liner.eye.reference(index).shape)
            self.assertFalse(ref[[0, -1]].any())

    def test_reject_different_head(self):
        with self.assertRaises(ValueError):
            liner.build(b"other", liner.FIT)

    def test_joint_fit_protects_first_section(self):
        from unittest.mock import patch

        from scripts import head_eye_balance as balance

        data = b"fixture"
        with patch.object(
            balance, "LINER_HASH", liner.hashlib.sha256(data).hexdigest()
        ):
            for index in (24, 30, 36):
                c = liner.JOINT_FIT.copy()
                self.assertEqual(c[index], 0)
                c[index] = 0.1
                with self.assertRaisesRegex(ValueError, "첫 단면"):
                    liner.joint_build(data, c)

    def test_height_only_offsets_upper_rotation(self):
        from unittest.mock import patch

        original = liner.HEIGHT_FIT.copy()
        with patch.object(liner, "joint_build", side_effect=lambda data, c: c):
            shifted = liner.adjust_height(b"", 0.15)
            neutral = liner.adjust_height(b"", 0)
        np.testing.assert_array_equal(neutral, original)
        np.testing.assert_allclose(shifted[:5] - original[:5], 0.15)
        np.testing.assert_array_equal(shifted[5:], original[5:])
        with self.assertRaises(ValueError):
            liner.adjust_height(b"", float("nan"))
