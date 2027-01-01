import unittest
from unittest.mock import patch

import numpy as np

from workflow.domains.modeling_studio import antihelix_width as tool
from workflow.domains.modeling_studio import replay_review


class AntihelixWidthTest(unittest.TestCase):
    def test_reflection_and_protected_vertices(self):
        points = (
            np.array(
                [
                    [78, 821, -21],
                    [-78, 821, -21],
                    [76, 819, -23],
                    [75, 780, -25],
                    [78, 821, -21],
                ]
            )
            / 1000
        )
        with (
            patch.object(tool, "ANCHORS", (0,)),
            patch.object(tool, "WIDTH_MM", (1.0,)),
            patch.object(tool.replay_lashes, "SOCKET_START", 4),
            patch.object(
                tool.ridge,
                "rear_weight",
                return_value=np.array([1.0, 1.0, 0.0, 1.0, 1.0]),
            ),
        ):
            result = tool.shape(points, None, [None] * 4, 1)
            np.testing.assert_allclose(result[0] - points[0], [0.001, 0, 0])
            np.testing.assert_array_equal(result[0] * [-1, 1, 1], result[1])
            np.testing.assert_array_equal(result[2:], points[2:])
            np.testing.assert_allclose(
                tool.shape(points, None, [None] * 4, 0.5), (points + result) / 2
            )

    def test_source_and_range(self):
        self.assertIs(replay_review.RECIPES[tool.STAGE][0], tool.from_reviews)
        for value in (True, -1, 1.1, float("nan")):
            with self.assertRaises(ValueError):
                tool.shape(None, None, None, value)
        with self.assertRaises(ValueError):
            tool.apply_generated(b"other", 1, b"other")
