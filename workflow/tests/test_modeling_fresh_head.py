import hashlib
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

from workflow.domains.modeling_studio import (
    fresh_head,
    replay_midline,
    replay_review,
    trial_review,
)


class FreshHeadTest(unittest.TestCase):
    def test_input_modes(self):
        self.assertNotIn("freshHead", replay_review.REVIEW_STAGES)
        self.assertIs(replay_review.RECIPES["freshHead"][0], fresh_head.rebuild)
        self.assertIn("midline", replay_review.REVIEW_STAGES)
        self.assertIs(replay_review.RECIPES["midline"][0], replay_midline.from_reviews)

    def test_unexpected_mesh_or_camera_stops_before_indexed_edit(self):
        with (
            TemporaryDirectory() as tmp,
            patch.object(fresh_head.replay_aperture, "apply_generated") as edit,
        ):
            root = Path(tmp)
            with self.assertRaisesRegex(ValueError, "두상"):
                fresh_head.finish(b"wrong", root)
            (root / trial_review.VIEWS).write_bytes(b"[]")
            with patch.object(
                fresh_head.ear_graft, "HEAD_HASH", hashlib.sha256(b"test").hexdigest()
            ):
                with self.assertRaisesRegex(ValueError, "카메라"):
                    fresh_head.finish(b"test", root)
            edit.assert_not_called()

    def test_midline_only_changes_front_skin_depth_symmetrically(self):
        x, y = np.meshgrid(np.arange(-21, 22), np.arange(797, 873))
        xyz = np.column_stack((x.ravel(), y.ravel(), np.full(x.size, 85.0))) / 1000
        points = np.vstack((xyz, [0, 0.828, -0.085], [0, 0.828, 0.085]))
        original = points.copy()
        with patch.object(
            replay_midline.replay_lashes, "SOCKET_START", len(points) - 1
        ):
            fitted = replay_midline.shape(points)
        np.testing.assert_array_equal(points, original)
        np.testing.assert_array_equal(points[:, :2], fitted[:, :2])
        np.testing.assert_array_equal(points[-2:], fitted[-2:])
        delta = (fitted[:-2, 2] - points[:-2, 2]).reshape(x.shape)
        np.testing.assert_allclose(delta, delta[:, ::-1])
        self.assertLess(delta.min(), 0)
        self.assertFalse(delta[(abs(x) >= 9) | (y <= 809) | (y >= 859)].any())

    def test_inner_brow_preserves_center_socket_and_outer_skin(self):
        from workflow.domains.modeling_studio import replay_inner_brow as brow

        points = (
            np.array(
                [
                    [0, 835, 80],
                    [-17, 835, 80],
                    [17, 835, 80],
                    [33, 835, 80],
                    [17, 835, -80],
                    [17, 835, 80],
                ]
            )
            / 1000
        )
        with patch.object(brow.replay_lashes, "SOCKET_START", 5):
            full = brow.shape(points)
            half = brow.shape(points, 0.5)
            np.testing.assert_array_equal(brow.shape(points, 0), points)
        np.testing.assert_allclose(half, (points + full) / 2)
        np.testing.assert_array_equal(full[[0, 3, 4, 5]], points[[0, 3, 4, 5]])
        np.testing.assert_array_equal(full[:, :2], points[:, :2])
        self.assertEqual(full[1, 2], full[2, 2])
        self.assertGreater(full[1, 2], points[1, 2])

    def test_orbit_preserves_center_and_socket(self):
        from workflow.domains.modeling_studio import replay_inner_brow as brow

        points = (
            np.array([[10, 838, 79], [-18, 838, 79], [18, 838, 79], [18, 838, 79]])
            / 1000
        )
        with patch.object(brow.replay_lashes, "SOCKET_START", 3):
            np.testing.assert_array_equal(brow.shape(points, 0, orbit=True), points)
            full = brow.shape(points, orbit=True)
        np.testing.assert_array_equal(full[[0, 3]], points[[0, 3]])
        self.assertEqual(full[1, 2], full[2, 2])
        self.assertNotEqual(full[1, 2], points[1, 2])

    def test_lighting_only_counts_common_pixels(self):
        from workflow.domains.modeling_studio import brow_lighting

        normals = np.array([[[0.0, 0.0, 1.0], [0.0, 0.0, -1.0]]])
        mask = np.array([[True, False]])
        image, score = brow_lighting.shade(normals, mask, mask, 0)
        self.assertEqual(image.tolist(), [[216, 255]])
        self.assertEqual(score["mean"], 216)
        with self.assertRaises(ValueError):
            brow_lighting.shade(normals, mask, mask & ~mask, 0)
