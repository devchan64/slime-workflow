import unittest
import numpy as np
from workflow.domains.modeling_studio import face_motion_review as review


class FaceMotionReviewTest(unittest.TestCase):
    def test_cycle_returns_to_neutral_without_duplicate_endpoints(self):
        sequence = list(review.samples())
        self.assertEqual(len(sequence), 28)
        self.assertEqual(len(set((k, i) for k, i, _ in sequence)), 28)
        np.testing.assert_allclose(
            sequence[-1][2], np.array(review.POSES["smileBlink"]) / 4
        )
        for count in (True, 0, 11, 2.5):
            with self.assertRaises(ValueError):
                list(review.samples(count))

    def test_rejects_contact_detachment_and_non_finite_values(self):
        valid = dict(selfHits=0, contacts=[], clearanceMm=0.3, rootErrorMm=0.0005)
        self.assertTrue(review.passed(valid))
        for change in (
            dict(selfHits=1),
            dict(contacts=[{}]),
            dict(clearanceMm=0),
            dict(clearanceMm=np.nan),
            dict(rootErrorMm=0.002),
        ):
            self.assertFalse(review.passed(valid | change))
