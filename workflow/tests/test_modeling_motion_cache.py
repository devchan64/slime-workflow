import unittest
from unittest.mock import patch

import numpy as np

from workflow.domains.modeling_studio import contacts, topology


class MotionCacheTest(unittest.TestCase):
    def setUp(self):
        self.faces = np.arange(18).reshape(6, 3)
        self.points = np.array([[0.0, 0.0, 0.0], [2.0, 0.0, 0.0], [0.0, 2.0, 0.0]])
        self.points = np.vstack([self.points + [4 * i, 0, 0] for i in range(6)])
        self.cache = topology.CleanSurface()

    def test_moving_triangle_hits_fixed_triangle_and_recovers(self):
        original = self.points.copy()
        self.assertEqual(self.cache.count(self.points, self.faces), 0)
        self.points[3:6] = [[0.4, 0.4, -1], [0.4, 0.4, 1], [0.6, 0.6, 1]]
        with patch.object(
            topology, "self_intersections", wraps=topology.self_intersections
        ) as check:
            self.assertEqual(self.cache.count(self.points, self.faces), 1)
            self.assertEqual(len(check.call_args.args[1]), 2)
        self.assertEqual(self.cache.count(original, self.faces), 0)

    def test_changed_scale_and_connectivity_force_full_check(self):
        self.cache.count(self.points, self.faces)
        self.points[-2, 0] += 1
        with patch.object(
            topology, "self_intersections", wraps=topology.self_intersections
        ) as check:
            self.assertEqual(self.cache.count(self.points, self.faces), 0)
            self.assertEqual(len(check.call_args.args[1]), 6)
            self.faces[3] = self.faces[0]
            for _ in range(2):
                self.assertEqual(self.cache.count(self.points, self.faces), 1)
                self.assertEqual(len(check.call_args.args[1]), 6)

    def test_random_motion_matches_full_count(self):
        rng = np.random.default_rng(68)
        self.cache.count(self.points, self.faces)
        for _ in range(30):
            moved = self.points.copy()
            moved[3:9] = rng.uniform([0, 0, -1], [2, 2, 1], (6, 3))
            self.assertEqual(
                self.cache.count(moved, self.faces),
                topology.self_intersections(moved, self.faces)["count"],
            )

    def test_containment_reuses_closure_only_inside_one_pose(self):
        faces = np.array([[0, 1, 2], [0, 1, 3], [0, 2, 3], [1, 2, 3]])
        points = np.vstack([np.zeros(3), np.eye(3)])
        parts = [
            (points, faces),
            (points * 0.02 + 0.1, faces),
            (points * 0.02 + 0.2, faces),
        ]
        with patch.object(contacts, "closed", wraps=contacts.closed) as closed:
            records = contacts.inspect(parts, {0}, cross_only=True)
            self.assertEqual([r["kind"] for r in records], ["contained", "contained"])
            self.assertEqual(closed.call_count, 1)
            parts[0] = (points, faces[:3])
            self.assertEqual(contacts.inspect(parts, {0}, cross_only=True), [])
            self.assertEqual(closed.call_count, 2)
