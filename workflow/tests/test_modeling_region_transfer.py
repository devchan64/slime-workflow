import hashlib
import unittest

import numpy as np

from workflow.domains.modeling_studio import surface, region_transfer
from workflow.domains.modeling_studio.geometry import StudioBinaryModel
from workflow.domains.modeling_studio.modeling import append_mesh_geometry
from workflow.tests.test_modeling_surface import sheet


class RegionTransferTest(unittest.TestCase):
    def setUp(self):
        self.points, self.faces = sheet()
        self.box = [[-0.005] * 3, [0.005] * 3]
        model = StudioBinaryModel()
        append_mesh_geometry(model, "Face", self.points, self.faces, [1] * 4)
        self.source = model.serialize_binary_model()
        self.points[144, 2] = 0
        donor = StudioBinaryModel()
        append_mesh_geometry(donor, "Face", self.points, self.faces, [1] * 4)
        report = surface.inspect(donor, dict(part=0, regionSnapshot=self.box))
        self.edit = dict(
            operation="regionTransfer", part=0, regionSnapshot=report["regionSnapshot"]
        )

    def preview(self):
        return surface.preview(
            self.source,
            dict(sourceHash=hashlib.sha256(self.source).hexdigest(), edits=[self.edit]),
        )

    def test_restore_and_project(self):
        for mode in ("restore", "project"):
            self.edit["mode"] = mode
            output, report = self.preview()
            self.assertTrue(report["safeToApply"])
            p = surface.read_part(surface.parse_binary_model(output), 0)[2]
            np.testing.assert_allclose(p, self.points, atol=1e-7)
            self.assertEqual(report["steps"][0]["moved"], 1)

    def test_protection_and_integrity(self):
        self.edit["regionLocks"] = [self.box]
        with self.assertRaisesRegex(ValueError, "잠긴"):
            self.preview()
        self.edit["regionLocks"] = []
        self.edit["regionSnapshot"]["positions"][0][2] = 0.001
        with self.assertRaisesRegex(ValueError, "해시"):
            self.preview()

    def test_wrong_topology_or_orientation(self):
        for mode in ("restore", "project"):
            self.edit["mode"] = mode
            with self.assertRaises(ValueError):
                region_transfer.transfer(self.points, self.faces[:, ::-1], self.edit)

    def test_chart_and_triangle_projection(self):
        donor = self.points.copy()
        box = [[-0.015] * 3, [0.015] * 3]
        snap = region_transfer.snapshot(donor, self.faces, box)
        self.edit.update(
            regionSnapshot=snap,
            mode="parametric",
            regionChart=dict(
                sourceTopology=snap["topology"],
                targetTopology=snap["topology"],
                targets=[144],
                grid=[[126, 127], [143, 144]],
                samples=[[0.5, 0.5]],
                box=box,
            ),
        )
        result, _ = region_transfer.transfer(donor, self.faces, self.edit)
        np.testing.assert_allclose(result[144], [-0.005, -0.005, 0])
        self.edit["regionChart"]["samples"] = [[0.5, 1.1]]
        with self.assertRaises(ValueError):
            self.preview()
        self.edit["mode"] = "surfaceProject"
        output, report = self.preview()
        self.assertAlmostEqual(
            surface.read_part(surface.parse_binary_model(output), 0)[2][144, 2], 0
        )
        self.assertIn(
            144, report["steps"][0]["topology"]["transferConfidence"]["indices"]
        )

    def test_surface_paths_handles_and_pinned_boundary(self):
        model = surface.parse_binary_model(self.source)
        view = surface.inspect(
            model,
            dict(
                part=0,
                featureCurve=[143, 145],
                geodesicMask=dict(seeds=[144], radius=0.012),
                regionCorrespondence=[144],
            ),
        )
        self.assertEqual(view["featureCurve"]["indices"], [143, 144, 145])
        self.assertEqual(len(view["geodesicMask"]["indices"]), 5)
        for op in ("arapDeform", "boundaryBlend"):
            self.edit = dict(
                part=0,
                operation=op,
                radius=0.035,
                regionCorrespondence=dict(indices=[144], positions=[[0, 0, 0.001]]),
            )
            output, report = self.preview()
            p = surface.read_part(surface.parse_binary_model(output), 0)[2]
            np.testing.assert_allclose(p[144], [0, 0, 0.001], atol=1e-8)
            np.testing.assert_allclose(p[0], self.points[0], atol=1e-8)
            self.assertTrue(report["safeToApply"])

    def test_command_preview_preserves_project(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from workflow.domains.modeling_studio import contract, service

        with (
            tempfile.TemporaryDirectory() as root,
            patch.object(contract, "STUDIO_PROJECT_ROOT", Path(root)),
        ):

            def call(name, **payload):
                return service.execute_studio_command(
                    name, dict(project="구조선검사", **payload)
                )

            call("studio-create")
            info = call(
                "studio-inspect-surface",
                part=0,
                regionCorrespondence=[0],
                featureCurve=[0, 1],
                geodesicMask=dict(seeds=[0], radius=0.1),
            )
            self.assertIn(0, info["geodesicMask"]["indices"])
            self.assertEqual(info["featureCurve"]["indices"][-1], 1)
            edit = dict(
                part=0,
                operation="boundaryBlend",
                radius=0.1,
                regionCorrespondence=info["regionCorrespondence"],
            )
            report = call(
                "studio-preview-geometry", sourceHash=info["sourceHash"], edits=[edit]
            )
            self.assertEqual(report["steps"][0]["moved"], 0)
            self.assertEqual(call("studio-read")["revision"], 1)
