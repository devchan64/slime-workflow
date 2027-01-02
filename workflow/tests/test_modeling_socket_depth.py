import unittest
from unittest.mock import patch

import numpy as np

from scripts import head_socket_depth as depth
from workflow.domains.modeling_studio import eye_opening as eye
from workflow.domains.modeling_studio import (
    face_motion_review,
    geometry,
)


class SocketDepthTests(unittest.TestCase):
    def test_shift_keeps_symmetry_and_axis(self):
        points = (
            np.array(
                [[34.5, 829.8, 70], [-34.5, 829.8, 70], [0, 830, 55], [30, 750, 51]]
            )
            * 0.001
        )
        moved = depth.shift(points, 1.6)
        np.testing.assert_array_equal(moved[2:], points[2:])
        np.testing.assert_allclose(moved[:2, 2], 0.0684)
        np.testing.assert_array_equal(moved[:, :2], points[:, :2])

    def test_invalid_source(self):
        with self.assertRaises(ValueError):
            depth.build(b"bad", 1.6)

    def test_closed_with_and_without_lashes(self):
        with (
            patch.object(geometry, "parse_binary_model", return_value=None),
            patch.object(
                face_motion_review, "pose", return_value=(list(range(10)), None)
            ) as pose,
            patch.object(
                eye,
                "exposure",
                side_effect=lambda parts, i, v: np.array([len(parts) == 3]),
            ),
        ):
            rows = eye.closed_exposure(b"", [])
        np.testing.assert_array_equal(pose.call_args.args[1], [0, 0, 0, 0, 1, 1, 0, 0])
        self.assertEqual(len(rows), 6)
        self.assertTrue(
            all(r["bareSamples"] == 1 and r["styledSamples"] == 0 for r in rows)
        )
