import unittest
from unittest.mock import patch

import numpy as np

from workflow.domains.modeling_studio import topology


class PartitionTests(unittest.TestCase):
    def pairs(self, triangles, size):
        with patch.object(topology, "PARTITION_SIZE", size):
            result = [
                tuple(sorted((int(i), int(j))))
                for left, right in topology.candidates(triangles, 1e-8)
                for i, j in zip(left, right)
            ]
        self.assertEqual(len(result), len(set(result)))
        return set(result)

    def test_spanning_boundary_ties_and_tolerance(self):
        triangles = np.random.default_rng(432).random((60, 3, 3))
        triangles[:8, :, 0] = 0.5
        triangles[8, :, 0] = 0.5 - 1e-9
        triangles[9, :, 0] = [-2, 3, 1]
        expected = self.pairs(triangles, 100)
        self.assertIn((0, 8), expected)
        self.assertIn((0, 9), expected)
        for size in (5, 15, 30):
            self.assertEqual(self.pairs(triangles, size), expected)

    def test_intersection_count_preserved(self):
        points = np.random.default_rng(53).random((120, 3))
        faces = np.arange(120).reshape(-1, 3)
        expected = topology.self_intersections(points, faces)
        with patch.object(topology, "PARTITION_SIZE", 7):
            actual = topology.self_intersections(points, faces)
        self.assertGreater(expected["count"], 0)
        self.assertEqual(expected["count"], actual["count"])
