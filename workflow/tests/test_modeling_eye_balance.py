import unittest

import numpy as np

from scripts import head_eye_balance as balance


class EyeBalanceTests(unittest.TestCase):
    def test_pivot_and_mirror(self):
        p = np.array(
            [[0.034, 0.838, 0.069], [0.046, 0.821, 0.064], [0.012, 0.735, 0.052]]
        )
        mirror = np.array([-1, 1, 1])
        q = balance.deform(p, balance.BALANCED)
        np.testing.assert_allclose(
            balance.deform(p * mirror, balance.BALANCED), q * mirror
        )
        center = np.array([0.0345, 0.8298, 0.0494])
        np.testing.assert_allclose(
            np.linalg.norm(p - center, axis=1),
            np.linalg.norm(q - center, axis=1),
            atol=1e-12,
        )
        np.testing.assert_array_equal(p[-1], q[-1])
        self.assertGreater(np.linalg.norm(p - q), 0)

    def test_source_protected(self):
        with self.assertRaises(ValueError):
            balance.build(b"bad", balance.BALANCED)

    def test_corner_depth_is_symmetric_and_local(self):
        p = np.array(
            [[0.021, 0.831, 0.067], [0.047, 0.831, 0.067], [0.0, 0.831, 0.067]]
        )
        mirror = np.array([-1, 1, 1])
        c = np.r_[np.zeros(20), np.ones(4)]
        q = balance.deform(p, c)
        np.testing.assert_allclose(balance.deform(p * mirror, c), q * mirror)
        self.assertGreater(q[0, 2], p[0, 2])
        np.testing.assert_array_equal(q[1:], p[1:])

    def test_corner_panel_mirrors_only_display(self):
        from scripts import head_corner_review as review

        target = np.zeros((240, 384), bool)
        target[60:180, 100:260] = True
        globe = target.copy()
        globe[:, 240:] = False
        actual = globe.copy()
        actual[:, 230:] = False
        left = np.asarray(review.cell(actual, target, 0, globe))
        right = np.asarray(
            review.cell(actual[:, ::-1], target[:, ::-1], 1, globe[:, ::-1])
        )
        np.testing.assert_array_equal(left, right)
        self.assertTrue((left == review.UNREACHABLE).all(2).any())
        self.assertTrue((left == review.MISSING).all(2).any())

    def test_excess_is_not_occlusion(self):
        from scripts import head_corner_review as review

        target = np.ones((1, 11), bool)
        target[0, -1] = False
        labels = np.ones_like(target, dtype=int)
        labels[0, 8] = 8
        globe = np.ones_like(target)
        globe[0, 9] = False
        labels[0, 9] = 0
        expected = {
            "matched": 0,
            "outsideGlobe": 1,
            "skin": 0,
            "lashes": 1,
            "excess": 1,
        }
        self.assertEqual(review.losses(labels, target, globe, 0), expected)
        self.assertEqual(
            review.losses(labels[:, ::-1], target[:, ::-1], globe[:, ::-1], 1), expected
        )
        labels[0, 9] = 1
        with self.assertRaises(ValueError):
            review.losses(labels, target, globe, 0)


class EyeComparisonTests(unittest.TestCase):
    def test_mixed_change_and_invalid_samples(self):
        from scripts import head_corner_review as review

        base = [
            {"slot": s, "centerX": x, "iou": 0.8, "cornerIoU": 0.7}
            for s, x in review.eye.CROPS
        ]
        after = [dict(row, iou=0.9) for row in base]
        after[2]["cornerIoU"] = 0.68
        changes = review.changes(base, after)
        self.assertEqual(changes[2]["regressed"], ["cornerIoU"])
        self.assertAlmostEqual(changes[2]["deltaPp"]["cornerIoU"], -2)
        self.assertFalse(changes[0]["regressed"])
        for invalid in (
            after[:-1],
            after[::-1],
            [dict(after[0], iou=np.nan), *after[1:]],
        ):
            with self.assertRaises(ValueError):
                review.changes(base, invalid)
