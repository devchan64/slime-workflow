import hashlib
import unittest

import numpy as np

from workflow.common.management_gateway import resolve_management_command
from workflow.domains.modeling_studio import (
    contour_shape,
    contract,
    region_tools,
    surface,
)
from workflow.domains.modeling_studio.geometry import StudioBinaryModel
from workflow.domains.modeling_studio.modeling import append_mesh_geometry
from workflow.tests.test_modeling_surface import sheet


class PathHeightTest(unittest.TestCase):
    def setUp(self):
        self.points, self.faces = sheet()
        self.data = surface.surface_data(self.points, self.faces)
        self.solver = region_tools.DeformationBatch(self.points, self.data)
        self.edit = {
            "operation": "pathHeight",
            "part": 0,
            "featureCurve": [106, 110, 114],
            "heights": [0, 0.001, 0],
            "radii": [0.01, 0.03, 0.01],
        }

    def test_signed_and_cache(self):
        up = self.solver.deform(self.edit)
        down = self.solver.deform(dict(self.edit, heights=[0, -0.001, 0]))
        self.assertEqual(self.solver.preparations, 1)
        np.testing.assert_allclose(up + down, 2 * self.points, atol=1e-14)
        self.assertAlmostEqual(up[110, 2], 0.001)
        self.assertGreater(up[127, 2], 0)
        np.testing.assert_array_equal(up[[106, 114, 0]], self.points[[106, 114, 0]])
        narrow = self.solver.deform(dict(self.edit, radii=[0.01] * 3))
        self.assertEqual(self.solver.preparations, 2)
        self.assertEqual(narrow[127, 2], 0)

    def test_invalid(self):
        for change in (
            {"heights": [0]},
            {"featureCurve": [106, 114, 110]},
            {"radii": [0] * 3},
            {"heights": [np.nan] * 3},
        ):
            with self.assertRaises(ValueError):
                self.solver.deform(dict(self.edit, **change))
        with self.assertRaises(ValueError):
            contour_shape.preview(None, {"project": "x", "reviewId": "r"})

    def test_preview(self):
        self.assertEqual(
            resolve_management_command(
                contract.STUDIO_SERVICE_NAME, contract.PREVIEW_PATH_HEIGHT, {}
            ),
            ("POST", "/modeling-studio/studio-preview-path-height"),
        )
        model = StudioBinaryModel()
        append_mesh_geometry(model, "Face", self.points, self.faces, [1] * 4)
        source = model.serialize_binary_model()
        result, report = surface.preview(
            source,
            {"edits": [self.edit], "sourceHash": hashlib.sha256(source).hexdigest()},
        )
        self.assertNotEqual(result, source)
        self.assertTrue(report["safeToApply"])

    def test_batch_matches_independent_strokes(self):
        first = {
            "featureCurve": [148, 149, 150],
            "heights": [0, 0.001, 0],
            "radii": [0.015] * 3,
        }
        edits = [
            first,
            dict(first, heights=[0, -0.001, 0]),
            dict(first, radii=[0.02] * 3),
        ]
        skin = self.points, self.faces
        for edit, (result, _) in zip(
            edits, contour_shape.preview_strokes(skin, edits), strict=True
        ):
            np.testing.assert_array_equal(
                result, contour_shape.preview_stroke(skin, edit)[0]
            )

    def test_feather_only_changes_displacement(self):
        base = self.solver.stroke(self.edit)
        softened = self.solver.stroke(dict(self.edit, featherSteps=16))
        self.assertEqual(self.solver.preparations, 1)
        self.assertGreater(softened[110, 2], 0)
        self.assertLess(softened[110, 2], base[110, 2])
        fixed = np.all(self.points == base, axis=1)
        np.testing.assert_array_equal(softened[fixed], self.points[fixed])
        np.testing.assert_array_equal(
            self.solver.stroke(dict(self.edit, featherSteps=0)), base
        )
        for invalid in (-1, True, 2.5, 129):
            with self.assertRaises(ValueError):
                self.solver.stroke(dict(self.edit, featherSteps=invalid))

    def test_feather_in_contour_preview(self):
        edit = {
            "featureCurve": [148, 149, 150],
            "heights": [0, 0.001, 0],
            "radii": [0.015] * 3,
            "featherSteps": 8,
        }
        result, _ = contour_shape.preview_stroke((self.points, self.faces), edit)
        self.assertGreater(result[149, 2], 0)
        self.assertAlmostEqual(result[149, 2], result[139, 2])
