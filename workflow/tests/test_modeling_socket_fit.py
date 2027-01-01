import unittest
import numpy as np
from workflow.domains.modeling_studio import (
    replay_socket_fit as socket,
    replay_lashes as lash,
)


class SocketFitTest(unittest.TestCase):
    def test_wall_coverage_uses_interpolated_membership(self):
        a = lash.SOCKET_START
        b = lash.LID_START
        triangles = np.array([[a, b, b + 1], [b, a, a + 1], [a, a + 1, b]])
        weights = np.array([[0.1, 0.7, 0.2], [0.3, 0.3, 0.4], [0.25, 0.25, 0.5]])
        np.testing.assert_array_equal(
            socket.visible_wall(triangles, weights), [False, True, False]
        )

    def test_socket_deformation_protects_outer_corner_lid_and_surface(self):
        p = np.zeros((lash.LID_START + 1, 3))
        points = (
            np.array(
                [[8, 829.68, 46], [55, 829.68, 60], [18, 829.68, 67], [14, 829.68, 46]]
            )
            / 1000
        )
        for i, sign in enumerate((-1, 1)):
            start = lash.SOCKET_START + i * socket.WALL_COUNT
            p[start : start + 4] = points * [sign, 1, 1]
        q = socket.fit_wall(p, 0.9)
        a = lash.SOCKET_START
        b = a + socket.WALL_COUNT
        self.assertGreater(q[b, 0], p[b, 0])
        np.testing.assert_allclose(q[a : a + 4] * [-1, 1, 1], q[b : b + 4])
        np.testing.assert_allclose(q[b + 1 : b + 4], p[b + 1 : b + 4])
        np.testing.assert_array_equal(q[:a], p[:a])
        np.testing.assert_array_equal(q[lash.LID_START :], p[lash.LID_START :])
        for strength in (True, -0.01, 1.1, float("nan")):
            with self.assertRaises(ValueError):
                socket.fit_wall(p, strength)

    def test_iris_tones_are_mirrored_and_bounded(self):
        points = np.array(
            [[0.001, 0.003, 0.02], [0.006, -0.003, 0.019], [0, 0, -0.0211]]
        )
        left = socket.color(points, 1, socket.IRIS_TONES)
        right = socket.color(points * [-1, 1, 1], -1, socket.IRIS_TONES)
        np.testing.assert_allclose(left, right)
        self.assertTrue(np.all((left >= 0) & (left <= 255)))
