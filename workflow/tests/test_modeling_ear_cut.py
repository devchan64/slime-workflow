import unittest
from unittest.mock import patch

import numpy as np

from workflow.common.management_gateway import resolve_management_command
from workflow.domains.modeling_studio import contract, ear_cut


class EarCutTest(unittest.TestCase):
    def test_edge_table_matches_pair_sort_for_large_indices_and_winding(self):
        faces = np.random.default_rng(137).integers(0, 48, (300, 3))
        for offset in (0, 2**32 - 48, 2**32, -2):
            triangles = faces + offset
            directed = np.concatenate(
                [triangles[:, [i, (i + 1) % 3]] for i in range(3)]
            )
            expected, inverse, counts = np.unique(
                np.sort(directed, axis=1),
                axis=0,
                return_inverse=True,
                return_counts=True,
            )
            balance = np.bincount(
                inverse.ravel(), weights=np.sign(directed[:, 1] - directed[:, 0])
            )
            actual, totals, wrong = ear_cut.surface.edge_table(triangles)
            np.testing.assert_array_equal(actual, expected)
            np.testing.assert_array_equal(totals, counts)
            self.assertEqual(wrong, np.sum((counts == 2) & (balance != 0)))

    def test_command_and_source_guard(self):
        self.assertEqual(
            resolve_management_command("modeling-studio", contract.CUT_EARS, {}),
            ("POST", "/modeling-studio/studio-cut-ears"),
        )
        with self.assertRaises(ValueError):
            ear_cut.build(b"wrong", 74.5)
        with self.assertRaises(ValueError):
            ear_cut.run(None, {"reviewId": "unknown"})

    def test_preview_cannot_register_or_accept_numeric_flags(self):
        for options in (
            {"rimOnly": True, "reviewRevision": "r27.137"},
            {"rimOnly": 1},
            {"tidyRim": 1},
        ):
            with self.assertRaises(ValueError):
                ear_cut.run(None, {"reviewId": ear_cut.SOURCE, **options})

    def test_open_loops_share_edge_intersections(self):
        points = np.array(
            [[0, 1, 0], [0, 0, 1], [0, -1, 0], [0, 0, -1], [2, 0, 0], [-2, 0, 0]], float
        )
        faces = np.array(
            [[i, (i + 1) % 4, 4] for i in range(4)]
            + [[(i + 1) % 4, i, 5] for i in range(4)]
        )
        with patch.object(
            ear_cut, "root_distance", side_effect=lambda p, d: abs(p[:, 0]) - d
        ):
            a, g, keep, edges, weights = ear_cut.clip(points, faces, 1)
            _, _, donor, pairs, _ = ear_cut.clip(points, faces, 1, exterior=True)
            np.testing.assert_array_equal(donor, ~keep)
            self.assertEqual(set(map(tuple, edges)), set(map(tuple, pairs[:, ::-1])))
            report = ear_cut.inspect(a, g, 1)
            tidy = ear_cut.ear_rim.relax(a, g)
            np.testing.assert_array_equal(tidy[:4], a[:4])
            self.assertFalse(np.array_equal(tidy[4:], a[4:]))
            self.assertEqual(ear_cut.inspect(tidy, g, 1)["boundaryLoops"], 2)
            self.assertEqual(report["verticesPerLoop"], 4)
            self.assertEqual(report["boundaryLoops"], 2)
            np.testing.assert_array_equal(a[:4], points[keep])
            np.testing.assert_array_equal(
                a[4:], np.einsum("ij,ijk->ik", weights, points[edges])
            )
            with self.assertRaises(ValueError):
                ear_cut.inspect(a, g[1:], 1)

    def test_unsigned_glb_winding_matches_signed_indices(self):
        for dtype in (np.uint16, np.uint32, np.int64):
            faces = np.array([[0, 1, 2], [2, 1, 3]], dtype=dtype)
            self.assertEqual(ear_cut.surface.edge_table(faces)[2], 0)
            faces[1] = faces[1, ::-1]
            self.assertEqual(ear_cut.surface.edge_table(faces)[2], 1)
