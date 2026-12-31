"""부품 간 관통과 실제 폐루프 보존 검증."""

import hashlib
import unittest

import numpy as np

from workflow.domains.modeling_studio import (
    anatomy,
    contacts,
    contract,
    service,
    surface,
    topology,
)
from workflow.domains.modeling_studio.geometry import StudioBinaryModel
from workflow.domains.modeling_studio.modeling import append_mesh_geometry


def tube():
    angles = np.arange(16) * np.pi / 8
    x = np.tile(np.cos(angles), 21)
    z = np.tile(np.sin(angles), 21)
    y = np.repeat(np.linspace(1, 0, 21), 16)
    a = np.arange(320)
    b = np.where(a % 16 == 15, a - 15, a + 1)
    return np.c_[x * 0.1, y, z * 0.1], np.vstack(
        [np.c_[a, b, a + 16], np.c_[b, b + 16, a + 16]]
    )


class AnatomyTests(unittest.TestCase):
    def test_crossing_contact_disjoint_and_enclosure(self):
        a = np.array([[0.0, 0, 0], [1, 0, 0], [0, 1, 0]])
        b = np.array([[0.2, 0.2, -1], [0.2, 0.2, 1], [0.7, 0.7, 0]])
        f = np.array([[0, 1, 2]])
        self.assertEqual(contacts.pair_contact((a, f), (b, f))["kind"], "crossing")
        self.assertEqual(contacts.pair_contact((a, f), (a, f))["kind"], "contact")
        self.assertIsNone(contacts.pair_contact((a, f), (b + 2, f)))
        vertices = np.vstack([a, [0, 0, 1]])
        faces = np.array([[0, 1, 2], [0, 3, 1], [0, 2, 3], [1, 3, 2]])
        self.assertEqual(
            contacts.pair_contact((a * 0.1 + 0.1, f), (vertices, faces))["kind"],
            "contained",
        )

    def test_new_penetration_blocks_apply(self):
        model = StudioBinaryModel()
        faces = np.array([[0, 1, 2]])
        horizontal = np.array([[0.001, 0, 0], [0.01, 0, 0], [0.001, 1, 0]])
        barrier = np.array([[0.011, 0.1, -1], [0.011, 0.1, 1], [0.011, 1, 0]])
        for name, v in [("side", horizontal), ("wall", barrier)]:
            append_mesh_geometry(model, name, v, faces, [1, 1, 1, 1])
        src = model.serialize_binary_model()
        request = {
            "sourceHash": hashlib.sha256(src).hexdigest(),
            "edits": [
                {
                    "part": 0,
                    "operation": "separateMidline",
                    "gap": 0.018,
                    "blend": 0.003,
                    "maxMove": 0.012,
                }
            ],
        }
        _, report = surface.preview(src, request)
        self.assertEqual(report["partContacts"]["newPenetrations"], [[0, 1]])
        request["candidateHash"] = report["candidateHash"]
        with self.assertRaisesRegex(ValueError, "관통"):
            service.prepare_project_inputs(
                contract.APPLY_GEOMETRY, request, {}, {"model": src}
            )

    def test_rings_survive_pairing(self):
        v, f = tube()
        result, faces, rings = anatomy.generate(v, f, "UpperArm_L", {})
        self.assertEqual(len(rings), 5)
        self.assertEqual(topology.self_intersections(result, faces)["count"], 0)
        lines = [r["vertices"] for r in rings]
        quads, remaining, _ = topology.pair_triangles(result, faces, 25, lines)
        visible = set()
        for loops in (quads, remaining):
            for row in loops.tolist():
                visible.update(
                    tuple(sorted(pair)) for pair in zip(row, row[1:] + row[:1])
                )
        for ring in lines:
            self.assertEqual(len(ring), len(set(ring)))
            for edge in zip(ring, ring[1:] + ring[:1]):
                self.assertIn(tuple(sorted(edge)), visible)

    def test_missing_joint_links_and_unknown_profile(self):
        v, f = tube()
        with self.assertRaises(ValueError):
            anatomy.joint_anchors(StudioBinaryModel(), "ThighJoint_L", v, {})
        with self.assertRaises(ValueError):
            anatomy.generate(v, f, "Hair", {})
