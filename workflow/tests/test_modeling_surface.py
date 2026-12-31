"""표면 편집의 좌표, 연결성, 후보 저장 계약을 독립 검사한다."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from workflow.domains.modeling_studio import contract, service, surface
from workflow.domains.modeling_studio.geometry import StudioBinaryModel
from workflow.domains.modeling_studio.modeling import append_mesh_geometry


def sheet():
    x, y = np.meshgrid(np.arange(-8, 9), np.arange(-8, 9))
    points = np.column_stack([x.ravel(), y.ravel(), np.zeros(x.size)]) * 0.01
    points[144, 2] = -0.002
    a = np.arange(x.size).reshape(x.shape)[:-1, :-1].ravel()
    return points, np.vstack([np.c_[a, a + 1, a + 18], np.c_[a, a + 18, a + 17]])


class SurfaceTests(unittest.TestCase):
    def test_fill_and_scrape_respect_direction_and_cap(self):
        v, f = sheet()
        data = surface.surface_data(v, f)
        for operation, expected in [
            ("fill", -0.0015),
            ("scrape", -0.002),
            ("match", -0.0015),
        ]:
            result, _ = surface.patch(
                v,
                f,
                {
                    "operation": operation,
                    "center": [0, 0, 0],
                    "radius": 0.04,
                    "maxMove": 0.0005,
                    "locked": [145],
                },
                data,
            )
            self.assertAlmostEqual(result[144, 2], expected)
            np.testing.assert_equal(result[145], v[145])
            np.testing.assert_equal(result[data[-1]], v[data[-1]])

    def test_zoom_clips_triangles_at_screen_boundary(self):
        v, f = sheet()
        model = StudioBinaryModel()
        append_mesh_geometry(model, "Patch", v, f, [1, 1, 1, 1])
        view = surface.inspect(
            model, {"part": 0, "center": [0, 0, 0], "radius": 0.018, "yaw": 0}
        )
        self.assertTrue(view["png"].startswith("iVBOR"))

    def test_rebuild_and_cleanup(self):
        v, f = sheet()
        np.testing.assert_equal(
            surface.clean_faces(v, np.vstack([f, f[0], [1, 1, 2]])), f
        )
        data = surface.surface_data(v, f)
        for operation, sign in [("split", 1), ("collapse", -1)]:
            points, faces = surface.patch(
                v,
                f,
                {
                    "operation": operation,
                    "center": [0, 0, 0],
                    "radius": 0.04,
                    "edgeLength": 0.011,
                },
                data,
            )
            report = surface.surface_data(points, faces)[0]
            self.assertGreater(sign * (len(faces) - len(f)), 0)
            self.assertEqual(report["boundary"], 64)
            self.assertEqual(
                report["nonManifold"] + report["badFaces"] + report["winding"], 0
            )

    def test_world_pair_and_hair(self):
        model = StudioBinaryModel()
        v, f = sheet()
        for name, x in [("L", 1), ("R", -1), ("Hair", 1)]:
            node = append_mesh_geometry(model, name, v, f, [1, 1, 1, 1])
            model.nodes[node]["translation"] = [x, 0, 0]
        surface.apply_step(model, {"operation": "mirrorPair", "part": 0, "pair": 1})
        self.assertEqual(surface.inspect(model, {"part": 0, "pair": 1})["mirrorMax"], 0)
        np.testing.assert_equal(surface.read_part(model, 1)[3], f[:, ::-1])
        with self.assertRaises(ValueError):
            surface.apply_step(model, {"operation": "mirrorPair", "part": 2, "pair": 1})

    def test_preview_hash_conflict_and_idempotency(self):
        with (
            tempfile.TemporaryDirectory() as root,
            patch.object(contract, "STUDIO_PROJECT_ROOT", Path(root)),
        ):

            def call(command, **payload):
                return service.execute_studio_command(
                    command, dict(project="검사", **payload)
                )

            call("studio-create")
            info = call("studio-inspect-surface", part=0, yaw=0)
            self.assertTrue(info["png"].startswith("iVBOR"))
            edits = [{"operation": "clean", "part": 0}]
            with self.assertRaises(ValueError):
                call("studio-preview-geometry", sourceHash="old", edits=edits)
            args = {"sourceHash": info["sourceHash"], "edits": edits}
            preview = call("studio-preview-geometry", revision=1, **args)
            args.update(base=1, requestId="test", candidateHash="wrong")
            with self.assertRaises(ValueError):
                call("studio-apply-geometry", **args)
            self.assertEqual(call("studio-read")["revision"], 1)
            args.update(candidateHash=preview["candidateHash"])
            saved = call("studio-apply-geometry", **args)
            self.assertEqual(saved["files"]["model"], preview["modelHash"])
            self.assertEqual(saved, call("studio-apply-geometry", **args))
            args.update(base=2)
            with self.assertRaises(ValueError):
                call("studio-apply-geometry", **args)
