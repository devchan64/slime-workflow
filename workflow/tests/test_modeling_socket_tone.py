import unittest
import numpy as np
from workflow.domains.modeling_studio import replay_review, socket_tone


class SocketToneTests(unittest.TestCase):
    def test_deep_nasal_wall_only(self):
        points = (
            np.array(
                [
                    [11, 826, 52],
                    [-11, 826, 52],
                    [20, 826, 67],
                    [54, 826, 52],
                    [12, 826, 66],
                    [12, 850, 52],
                ]
            )
            / 1000
        )
        colors = np.full_like(points, 0.1)
        actual = socket_tone.tint(points, colors, 1)
        np.testing.assert_allclose(actual[0] ** (1 / 2.2) * 255, [211, 139, 93])
        np.testing.assert_array_equal(actual[0], actual[1])
        np.testing.assert_array_equal(actual[2:], colors[2:])
        np.testing.assert_array_equal(socket_tone.tint(points, colors, 0), colors)
        self.assertTrue((colors == 0.1).all())

    def test_reject_invalid_source_and_options(self):
        for value in (True, -1, 1.1, float("nan")):
            with self.assertRaises(ValueError):
                socket_tone.tint(None, None, value)
        with self.assertRaisesRegex(ValueError, "기준본"):
            socket_tone.apply_generated(b"other", 1)
        with self.assertRaisesRegex(ValueError, "안와 색상"):
            replay_review.run(None, dict(stage="freshBalanced", socketToneStrength=1))
