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

    def test_parallel_reports_match_serial_with_shared_vertices(self):
        points = np.random.default_rng(203).random((42, 3))
        faces = np.array([[i, i + 1, i + 2] for i in range(40)])
        with patch.object(topology, "PARTITION_SIZE", 8):
            with patch.object(topology, "PARTITION_WORKERS", 1):
                serial = topology.self_intersections(points, faces)
            with patch.object(topology, "BATCH", 7):
                parallel = topology.self_intersections(points, faces)
                self.assertEqual(parallel, topology.self_intersections(points, faces))
        self.assertGreater(serial["count"], 12)
        self.assertEqual(serial["count"], parallel["count"])
        self.assertEqual(len(parallel["examples"]), 12)
        self.assertEqual(
            len({tuple(sorted(e["faces"])) for e in parallel["examples"]}), 12
        )

    def test_partition_failure_aborts_report(self):
        points = np.random.default_rng(138).random((60, 3))
        with (
            patch.object(topology, "PARTITION_SIZE", 5),
            patch.object(topology, "PAIR_LIMIT", 1),
            self.assertRaises(ValueError),
        ):
            topology.self_intersections(points, np.arange(60).reshape(-1, 3))
