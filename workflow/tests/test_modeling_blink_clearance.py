import unittest
from unittest.mock import patch

import numpy as np

from workflow.domains.modeling_studio import (
    blink_clearance as blink,
    face_motion_review as motion,
    work_review,
)


class BlinkClearanceTests(unittest.TestCase):
    def setUp(self):
        self.face = np.array(
            [[[0.002, -0.001, -0.001], [0.002, 0.001, -0.001], [0.002, 0, 0.001]]]
        )
        self.zero = np.zeros_like(self.face)

    def test_safe_endpoints_can_cross_between_frames(self):
        shift = self.zero.copy()
        shift[:, :, 0] = -0.004
        for face in (self.face, self.face + shift):
            bound, pending = blink.separation(face, self.zero, self.zero, 0.001)
            self.assertFalse(pending)
            self.assertGreater(bound, 0)
        _, pending = blink.separation(self.face, shift, self.zero, 0.001)
        self.assertGreater(pending, 0)

    def test_synchronous_blink_can_hide_independent_contact(self):
        shift = self.zero.copy()
        shift[:, :, 0] = -0.0015
        _, pending = blink.separation(self.face, shift, -shift, 0.001)
        self.assertGreater(pending, 0)

    def test_stationary_face_can_cover_sphere_with_all_vertices_outside(self):
        face = self.face.copy()
        face[:, :, 0] = 0.0005
        self.assertTrue((np.linalg.norm(face, axis=2) > 0.001).all())
        _, pending = blink.separation(face, self.zero, self.zero, 0.001)
        self.assertEqual(pending, 1)

    def test_bound_is_conservative_across_both_weights(self):
        rng = np.random.default_rng(88)
        triangles = np.repeat(self.face, 80, axis=0)
        left, right = rng.uniform(-0.00025, 0.00025, (2, *triangles.shape))
        low, pending = blink.separation(triangles, left, right, 0.001)
        self.assertEqual(pending, 0)
        self.assertGreater(low, 0)
        for a, b in rng.random((10, 2)):
            positions = triangles + a * left + b * right
            samples = np.einsum(
                "ij,ijk->ik", rng.dirichlet(np.ones(3), len(triangles)), positions
            )
            self.assertLessEqual(
                low + blink.RESERVE, np.linalg.norm(samples, axis=1).min() - 0.001
            )

    def test_fixed_segment_refuses_sample_options(self):
        with patch.object(work_review, "entries", return_value={"head": {}}):
            for options in (dict(steps=2), dict(fullHead=True)):
                with self.assertRaisesRegex(ValueError, "연속 폐안"):
                    motion.run(
                        None, dict(reviewId="head", segment="blinkClearance", **options)
                    )
