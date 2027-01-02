import unittest

import numpy as np

from workflow.common.management_gateway import resolve_management_command
from workflow.domains.modeling_studio import contract, review_surface


class ReviewSurfaceTest(unittest.TestCase):
    def setUp(self):
        self.points = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 1, 0]], dtype=float)
        self.faces = np.array([[0, 1, 2], [2, 1, 3]])

    def test_plane_and_fold(self):
        moved = self.points.copy()
        moved[3, 2] = 1
        report = review_surface.compare(self.points, moved, self.faces)
        self.assertEqual(report["interiorEdges"], 1)
        self.assertEqual(report["increasedEdge"], [1, 2])
        self.assertEqual(report["maxAbsXYZ"], [0, 0, 1])
        self.assertAlmostEqual(report["beforeP95Deg"], 0)
        self.assertAlmostEqual(report["afterP95Deg"], 54.73561, places=4)
        self.assertIsNone(review_surface.compare(moved, self.points, self.faces)["increasedEdge"])

    def test_invalid_region_and_nonmanifold(self):
        for bounds in ([[0, 0, 0], [0, 0, 0]], [[2, 0, 0], [1, 1, 1]]):
            with self.assertRaises(ValueError):
                review_surface.compare(self.points, self.points, self.faces, bounds)
        with self.assertRaises(ValueError):
            review_surface.compare(self.points, self.points, self.faces[[0, 1, 0]])

    def test_route_and_reject_paths(self):
        route = resolve_management_command(contract.STUDIO_SERVICE_NAME, contract.COMPARE_REVIEW_SURFACE, {})
        self.assertEqual(route, ("POST", "/modeling-studio/studio-compare-review-surface"))
        with self.assertRaises(ValueError):
            review_surface.run(None, {"path": "/tmp/a.glb"})

    def test_changed_topology_is_rejected(self):
        from unittest.mock import patch

        original = (self.points, self.faces, "old")
        changed = (self.points, self.faces[::-1], "new")
        with patch.object(review_surface.work_review, "entries", return_value={}):
            with patch.object(review_surface, "_read", side_effect=[original, changed]):
                with self.assertRaises(ValueError):
                    review_surface.run(None, {"beforeReview": "a", "afterReview": "b"})

    def test_compression_and_opposed_normal_on_same_edge(self):
        moved = self.points.copy()
        moved[3] = [.4, .4, 0]
        result = review_surface.compare(self.points, moved, self.faces)
        self.assertEqual(result["adjacentFaces"], 2)
        self.assertEqual(result["opposedNormals"], 1)
        self.assertAlmostEqual(result["minAreaRatio"], .2)
        self.assertEqual(result["minAreaFace"], 1)
        self.assertEqual(result["maxAreaRatio"], 1)

    def test_rigid_translation_preserves_face_area(self):
        moved = self.points + 50
        result = review_surface.compare(self.points, moved, self.faces, [[0, 0, 0], [1, 1, 0]])
        self.assertEqual(result["areaRatioP01"], 1)
        self.assertEqual(result["opposedNormals"], 0)
