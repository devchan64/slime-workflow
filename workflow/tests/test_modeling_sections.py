"""단면 분석과 정점 순서를 보존하는 조형 검사."""

import hashlib
import unittest

import numpy as np

from workflow.domains.modeling_studio import sections, surface
from workflow.domains.modeling_studio.geometry import StudioBinaryModel, parse_binary_model
from workflow.domains.modeling_studio.modeling import append_mesh_geometry


def tube():
    angle = np.arange(16) * np.pi / 8
    ring = np.column_stack([np.cos(angle), np.sin(angle), np.zeros(16)]) * .02
    points = np.vstack([ring + [0, 0, z] for z in np.linspace(0, .1, 5)])
    a = np.arange(64)
    b = a - a % 16 + (a + 1) % 16
    return points, np.vstack([np.c_[a, b, a + 16], np.c_[b, b + 16, a + 16]])


class SectionTests(unittest.TestCase):
    def setUp(self):
        self.points, self.faces = tube()
        self.spec = dict(start=[0, 0, .01], end=[0, 0, .09], widthAxis=[1, 0, 0],
                         count=5, radius=.04, controls=[
                             [0, 1, 1, 1, 1], [.5, .8, 1, 1, 1], [1, 1, 1, 1, 1]])

    def test_nearest_closed_ring(self):
        points = np.vstack([self.points, self.points + [.1, 0, 0]])
        faces = np.vstack([self.faces, self.faces + len(self.points)])
        profile = sections.measure(points, faces, self.spec)
        self.assertLess(max(profile["turnDegrees"]), 1e-8)
        for row in profile["samples"]:
            self.assertAlmostEqual(row["width"], .04)
            self.assertAlmostEqual(row["area"], 8 * .02**2 * np.sin(np.pi / 8))

    def test_local_scale_preserves_ends_and_positive_half(self):
        result = sections.sculpt(self.points, self.spec)
        fixed = (self.points[:, 0] >= 0) | (self.points[:, 2] % .1 == 0)
        np.testing.assert_array_equal(result[fixed], self.points[fixed])
        self.assertAlmostEqual(result[40, 0], -.016)
        self.assertAlmostEqual(self.points[40, 0], -.02)

    def test_reject_invalid_axis_or_cut(self):
        for fields in [dict(widthAxis=[0, 0, 1]), dict(count=1), dict(end=[0, 0, .12])]:
            with self.assertRaises(ValueError):
                sections.measure(self.points, self.faces, self.spec | fields)
        with self.assertRaises(ValueError):
            sections.measure(self.points, self.faces[1:], self.spec)
        with self.assertRaises(ValueError):
            sections.sculpt(self.points, self.spec | dict(controls=[]))

    def test_surface_preview_and_reinspection(self):
        model = StudioBinaryModel()
        append_mesh_geometry(model, "Arm", self.points, self.faces, [1, 1, 1, 1])
        source = model.serialize_binary_model()
        view = dict(part=0, sections=self.spec)
        before = surface.inspect(model, view)
        edit = dict(self.spec, part=0, operation="sectionScale")
        result, report = surface.preview(source, dict(
            sourceHash=hashlib.sha256(source).hexdigest(), edits=[edit]
        ))
        after = surface.inspect(parse_binary_model(result), view)
        self.assertTrue(report["safeToApply"])
        self.assertAlmostEqual(before["sections"]["samples"][2]["width"], .04)
        self.assertAlmostEqual(after["sections"]["samples"][2]["width"], .036)
        self.assertEqual(before["boundary"], after["boundary"])
        self.assertEqual(model.serialize_binary_model(), source)
        for missing in ("radius", "controls"):
            with self.assertRaises(ValueError):
                sections.sculpt(self.points, {k: v for k, v in self.spec.items() if k != missing})


class ChordTest(unittest.TestCase):
    def test_excludes_second_fold(self):
        ring = [[-2,-1],[1,-1],[1,1],[3,1],[3,-1],[5,-1],[5,2],[-2,2]]
        self.assertEqual(sections.interior_chord(ring), (-2,1))
        self.assertEqual(sections.interior_chord(ring[::-1]), (-2,1))
        with self.assertRaises(ValueError):
            sections.interior_chord(np.array(ring)-[2,0])
