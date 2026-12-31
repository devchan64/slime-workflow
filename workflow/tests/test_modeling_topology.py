"""삼각형 교차와 사각형 원본의 연결·저장 회귀 검사."""

import hashlib
import unittest

import numpy as np

from workflow.domains.modeling_studio import surface, topology
from workflow.domains.modeling_studio.geometry import (
    StudioBinaryModel,
    parse_binary_model,
)
from workflow.domains.modeling_studio.modeling import append_mesh_geometry


class TopologyTests(unittest.TestCase):
    def setUp(self):
        self.points = np.array([[0.0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]])
        self.faces = np.array([[0, 1, 2], [0, 2, 3]])

    def test_crossing_and_coplanar_overlap(self):
        for triangle, expected in [
            ([[0.6, 0.2, -1], [0.6, 0.2, 1], [0.8, 0.2, 0]], 1),
            ([[0.7, 0.1, 0], [0.8, 0.1, 0], [0.8, 0.2, 0]], 1),
            ([[0.1, 0.8, 0], [0.2, 0.8, 0], [0.1, 0.9, 0]], 0),
            ([[0.6, 0.2, 0.001], [0.7, 0.2, 0.001], [0.8, 0.3, 0.001]], 0),
        ]:
            vertices = np.vstack([self.points[:3], triangle])
            result = topology.self_intersections(vertices, np.arange(6).reshape(2, 3))
            self.assertEqual(result["count"], expected)
            self.assertEqual(len(result["examples"]), expected)

    def test_shared_edge_overlap(self):
        self.assertEqual(
            topology.self_intersections(self.points, self.faces)["count"], 0
        )
        self.points[3] = [0.5, 0.1, 0]
        self.assertEqual(
            topology.self_intersections(self.points, self.faces)["count"], 1
        )

    def test_square_and_fold(self):
        loops, left, pairs = topology.pair_triangles(self.points, self.faces, 25)
        self.assertEqual(len(left), 0)
        self.assertEqual(set(loops[0]), set(range(4)))
        self.assertEqual(set(pairs[0]), {0, 1})
        self.points[3, 2] = 1
        self.assertEqual(
            len(topology.pair_triangles(self.points, self.faces, 25)[0]), 0
        )

    def test_full_shares_edge_and_keeps_open_border(self):
        vertices, loops = topology.divide_triangles(self.points, self.faces)
        self.assertEqual((len(vertices), len(loops)), (11, 6))
        self.assertEqual(np.count_nonzero(np.all(vertices == [0.5, 0.5, 0], axis=1)), 1)
        model = StudioBinaryModel()
        append_mesh_geometry(model, "Body", self.points, self.faces, [1, 1, 1, 1])
        src = model.serialize_binary_model()
        out, report = surface.preview(
            src,
            {
                "sourceHash": hashlib.sha256(src).hexdigest(),
                "edits": [{"operation": "quadRetopo", "mode": "full", "part": 0}],
            },
        )
        self.assertTrue(report["safeToApply"])
        _, primitive, _, faces, _ = surface.read_part(parse_binary_model(out), 0)
        np.testing.assert_equal(
            primitive["extras"]["studioQuadTopology"]["quads"], loops
        )
        self.assertEqual(len(faces), 12)

    def test_changed_intersecting_surface_is_blocked(self):
        model = StudioBinaryModel()
        vertices = np.vstack(
            [self.points[:3], [[0.6, 0.2, -1], [0.6, 0.2, 1], [0.8, 0.2, 0]]]
        )
        append_mesh_geometry(
            model, "Body", vertices, np.arange(6).reshape(2, 3), [1, 1, 1, 1]
        )
        src = model.serialize_binary_model()
        _, report = surface.preview(
            src,
            {
                "sourceHash": hashlib.sha256(src).hexdigest(),
                "edits": [{"operation": "quadRetopo", "mode": "full", "part": 0}],
            },
        )
        self.assertFalse(report["safeToApply"])
        from workflow.domains.modeling_studio import contract, service

        with self.assertRaisesRegex(ValueError, "자기 교차"):
            service.prepare_project_inputs(
                contract.APPLY_GEOMETRY,
                {
                    "sourceHash": hashlib.sha256(src).hexdigest(),
                    "edits": [{"operation": "quadRetopo", "mode": "full", "part": 0}],
                    "candidateHash": report["candidateHash"],
                },
                {},
                {"model": src},
            )

    def test_thin_neighboring_triangles_are_not_an_overlap(self):
        # 실제 위팔에서 공유 변보다 현저히 작은 폭에 전역 허용치를 적용하면 오탐한다.
        points = np.array(
            [
                [0.0, 0, 0],
                [0.001, 0, 0],
                [0.0004, 0.0000005, 0],
                [0.0004, -0.0000005, 0],
                [1.0, 0, 0],
            ]
        )
        self.assertEqual(
            topology.self_intersections(points, np.array([[0, 1, 2], [1, 0, 3]]))[
                "count"
            ],
            0,
        )
