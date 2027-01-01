import unittest
from unittest.mock import patch

import numpy as np

from workflow.domains.modeling_studio import contacts, shape_evidence, modeling


class ReviewPerformanceTest(unittest.TestCase):
    def test_pair_filter_matches_all_overlapping_boxes(self):
        rng = np.random.default_rng(48)
        first = rng.normal(size=(120, 3, 3))
        second = rng.normal(size=(93, 3, 3))
        first[:20] *= 1e-5
        first[-1] *= 10
        second[0] = first[0] + 1e-11
        eps = 1e-10
        overlap = (
            (first.min(1)[:, None] <= second.max(1) + eps)
            & (first.max(1)[:, None] + eps >= second.min(1))
        ).all(2)
        actual = np.zeros_like(overlap, dtype=int)
        for left, right in contacts.cross_candidates(first, second, eps):
            np.add.at(actual, (left, right - len(first)), 1)
        np.testing.assert_array_equal(actual, overlap)

    def test_contact_crossing_and_containment(self):
        points = np.array(
            [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
        )
        faces = np.array([[0, 1, 2], [1, 2, 3], [0, 2, 3], [0, 1, 3]])
        for other in (
            points + 0.15,
            points * 0.05 + 0.1,
            points + 1,
            points + [1, 0, 0],
        ):
            parts = [(points, faces), (other, faces)]
            expected = contacts.inspect(parts, {1})
            actual = contacts.inspect(parts, {1}, cross_only=True)
            for group in (expected, actual):
                for hit in group:
                    hit.pop("faces", None)
            self.assertEqual(actual, expected)

    def test_normals_reused_with_identical_projection(self):
        points = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]])
        faces = np.array([[0, 1, 2]])
        raster = (
            np.ones((1, 1)),
            np.ones((1, 1), bool),
            faces,
            np.array([[0.2, 0.3, 0.5]]),
        )
        dc = shape_evidence.depth_contours
        normals = modeling.calculate_vertex_normals(points, faces)
        with (
            patch.object(dc, "rasterize", return_value=raster),
            patch.object(dc, "project", side_effect=lambda p, *_: p),
        ):
            expected = shape_evidence.project(points, faces, 0, {})
            with patch.object(
                modeling, "calculate_vertex_normals", side_effect=AssertionError
            ):
                actual = shape_evidence.project(points, faces, 0, {}, normals=normals)
        for before, after in zip(expected, actual, strict=True):
            np.testing.assert_array_equal(before, after)
