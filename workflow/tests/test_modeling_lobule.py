import unittest
import numpy as np
from workflow.domains.modeling_studio import replay_lobule as lobule, replay_review


class LobuleTest(unittest.TestCase):
    def test_both_surfaces_share_displacement_and_root_is_fixed(self):
        points = (
            np.array(
                [[76, 781, -3], [76, 781, 3], [76, 781, 0], [76, 801, 0], [60, 781, 0]],
                float,
            )
            / 1000
        )
        moved = lobule.sculpt_side(points, np.array([40, 56, 0, 47, 40]))
        np.testing.assert_array_equal(moved[2:], points[2:])
        np.testing.assert_allclose(
            moved[:2] - points[:2], np.tile([-0.00275, -0.00175, 0.0], (2, 1))
        )
        np.testing.assert_array_equal(moved[:, 2], points[:, 2])

    def test_replay_rejects_unpaired_ear(self):
        from unittest.mock import patch

        with (
            patch.object(lobule.ear, "EAR_START", 0),
            patch.object(lobule.ear, "EAR_END", 2),
        ):
            with self.assertRaises(ValueError):
                lobule.shape(
                    np.array(
                        [[-0.075, 0.781, 0], [-0.075, 0.781, 0], [0.075, 0.781, 0]]
                    )
                )
        self.assertIs(replay_review.RECIPES["lobule"][0], lobule.from_reviews)
