import unittest
import numpy as np
from workflow.domains.modeling_studio import facial_detail as fd


class FacialDetailTests(unittest.TestCase):
    def test_separate_corners(self):
        target = np.ones((4, 11), bool)
        actual = target.copy()
        actual[:, 0] = False
        self.assertAlmostEqual(fd.outer_iou(actual, target, 0), 2 / 3)
        self.assertEqual(fd.outer_iou(actual, target, 1), 1)

    def test_liner_preserves_both_roots(self):
        strip = np.arange(72, dtype=float).reshape(24, 3)
        roots = np.array([[0.0, 1, 2], [3, 4, 5]])
        change = fd.liner_shift(strip, roots).reshape(2, 12, 3)
        for i in [0, -1]:
            np.testing.assert_array_equal(change[:, i], roots)

    def test_audit_does_not_hide_smaller_losses(self):
        eyes = [
            dict(
                slot=s, centerX=x, iou=0.8, cornerIoU=0.8, outerIoU=0.8, noLashesIoU=0.8
            )
            for s, x in fd.eye.CROPS
        ]
        after = [v.copy() for v in eyes]
        after[0].update(iou=0.81, cornerIoU=0.799, outerIoU=0.78)
        result = fd.regressions(dict(eyes=eyes), dict(eyes=after))
        self.assertEqual(len(result["regressions"]), 2)
        self.assertEqual([r["count"] for r in result["sensitivity"]], [2, 1, 1, 0])
        with self.assertRaises(ValueError):
            fd.regressions(dict(eyes=eyes), dict(eyes=after[:-1]))

    def test_wrong_source(self):
        with self.assertRaises(ValueError):
            fd.apply_generated(b"invalid", 1)


class EarRegionTests(unittest.TestCase):
    def test_occlusion_is_not_perfect_fit(self):
        from scripts.review_auricle_fold import region_error

        frame = (np.zeros((5, 5)), None, np.full((5, 5, 3), 999))
        row = region_error(frame, frame, frame[0], np.ones((5, 5), bool), "helix")
        self.assertIsNone(row["after"])

    def test_form_preserves_face_and_mirrors(self):
        from workflow.domains.modeling_studio import auricle_fold

        p = (
            np.array([[75, 812, -16], [-75, 812, -16], [55, 814, -12], [71, 838, 72]])
            / 1000
        )
        q = auricle_fold.shape(p, 1)
        self.assertLess(q[0, 0], p[0, 0])
        np.testing.assert_array_equal(q[0], q[1] * [-1, 1, 1])
        np.testing.assert_array_equal(q[2:], p[2:])
