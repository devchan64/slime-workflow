import unittest

import numpy as np

from workflow.domains.modeling_studio import section_review, surface


class SectionReviewTests(unittest.TestCase):
    def test_diagonal_switch_is_distinct_from_missing_or_reversed_faces(self):
        half = np.array([[1., 0, 0], [2., 0, 0], [2., 1, 0], [1., 1, 0]])
        points = np.vstack([half, half * surface.REFLECTION])
        faces = np.array([[0, 1, 2], [0, 2, 3], [4, 7, 5], [5, 7, 6]])
        def report(triangles):
            return section_review.symmetry(points, triangles, surface.REFLECTION, surface.PAIR_TOLERANCE)
        switched = report(faces)
        self.assertEqual(switched["diagonalFaces"], 4)
        self.assertEqual(switched["otherFaces"], 0)
        self.assertEqual(switched["unmatchedVertices"], 0)
        self.assertGreater(report(faces[:-1])["otherFaces"], 0)
        reflected = np.vstack([faces[:2], faces[:2, ::-1] + 4])
        self.assertEqual(report(reflected)["missingReflectedFaces"], 0)
        reflected[-1] = reflected[-1, ::-1]
        self.assertEqual(report(reflected)["otherFaces"], 2)
        points[0, 0] += .01
        self.assertEqual(report(faces)["unmatchedVertices"], 2)

    def test_patch_selection_preserves_open_boundaries_and_rejects_entire_shell(self):
        points = np.array([[0., 0., 0.], [1., 0., 0.], [0., 1., 0.], [0., 0., 1.]])
        faces = np.array([[0, 1, 2], [1, 0, 3], [2, 1, 3], [0, 2, 3]])
        request = dict(center=points[faces[0]].mean(0), radius=.1)
        sample = section_review.patch_boundary(points, faces, request)
        self.assertEqual(sample["selectedFaces"], 1)
        self.assertEqual(sample["boundaryEdges"], 3)
        self.assertTrue(sample["diskCandidate"])
        self.assertFalse(section_review.patch_boundary(points, faces[:-1], request)["diskCandidate"])
        whole = section_review.patch_boundary(points, faces, dict(request, radius=4))
        self.assertFalse(whole["diskCandidate"])
        for bad in (0, np.nan, -1):
            with self.assertRaises(ValueError):
                section_review.patch_boundary(points, faces, dict(request, radius=bad))

    def test_align_repairs_diagonals_and_reversed_winding_without_editing_source(self):
        half = np.array([[1., 0, 0], [2., 0, 0], [2., 1, 0], [1., 1, 0]])
        points = np.vstack([half, half * surface.REFLECTION])
        faces = np.array([[0, 1, 2], [0, 2, 3], [4, 7, 5], [5, 7, 6]])
        original = faces.copy()
        def align():
            return section_review.align_faces(points, faces, surface.REFLECTION, 1e-6, 1)
        corrected, report = align()
        self.assertEqual(report["diagonalFaces"], 2)
        np.testing.assert_array_equal(original, faces)
        faces[:] = corrected
        faces[-1] = faces[-1, ::-1]
        result, report = align()
        self.assertEqual(report["reversedFaces"], 1)
        np.testing.assert_array_equal(corrected, result)
        points[0, 0] += .1
        with self.assertRaises(ValueError):
            align()

    def test_patch_uses_existing_rim_and_rejects_open_or_stale_boundary(self):
        from workflow.domains.modeling_studio import patch_rebuild as patch
        points = np.array([[0., 0., 0.], [1., 0., 0.], [0., 1., 0.], [0., 0., 1.]])
        faces = np.array([[0, 1, 2], [1, 0, 3], [2, 1, 3], [0, 2, 3]])
        draft = patch.refined_draft(faces, np.array([0]), 0)
        def rebuild(triangles, edit):
            return patch.rebuild(None, (0, {"attributes": {}}, points, triangles, None), edit, 100)
        vertices, triangles, _ = rebuild(faces, draft)
        np.testing.assert_array_equal(vertices[:4], points)
        np.testing.assert_allclose(vertices[-1], points[:3].mean(0))
        self.assertEqual(surface.surface_data(vertices, triangles)[0]["boundary"], 0)
        for invalid in (dict(draft, rim=[1, 2, 0]), dict(draft, barycentric=[[1, 1, 1]])):
            with self.assertRaises(ValueError):
                rebuild(faces, invalid)
        with self.assertRaises(ValueError):
            rebuild(faces[:-1], draft)

    def test_skin_interpolation_combines_bones_and_refuses_loss(self):
        from workflow.domains.modeling_studio.patch_rebuild import transfer_skin
        joints = np.arange(12).reshape(3, 4)
        weights = np.full((3, 4), .25)
        anchors = np.array([[0, 1, 2]])
        factors = np.array([[.5, .5, 0]])
        with self.assertRaises(ValueError):
            transfer_skin(joints, weights, anchors, factors)
        joints[1] = joints[0, ::-1]
        ids, values = transfer_skin(joints, weights, anchors, factors)
        np.testing.assert_array_equal(ids[0], joints[0])
        np.testing.assert_allclose(values[0], weights[0])

    def test_skin_diffusion_keeps_distant_vertices_and_normalizes_both_sides(self):
        from workflow.domains.modeling_studio import patch_rebuild as patch
        from unittest.mock import Mock
        model = Mock()
        model.nodes = [{"skin": 0}]
        joints = np.tile([0, 1, 0, 0], (6, 1))
        weights = np.eye(4)[[0, 1, 1, 0, 1, 1]]
        model.read_accessor_values.side_effect = [joints, weights]
        primitive = {"attributes": {"JOINTS_0": 0, "WEIGHTS_0": 1}}
        half = np.array([[.2, 0, 0], [.3, 0, 0], [.2, .1, 0]])
        points = np.vstack([half, half * surface.REFLECTION])
        faces = np.arange(6).reshape(2, 3)
        part = (0, primitive, points, faces, None)
        request = dict(center=[.2, 0, 0], radius=.05, iterations=1)
        with self.assertRaises(ValueError):
            patch.smooth_skin(model, part, dict(request, iterations=0))
        patch.smooth_skin(model, part, request)
        result = model.append_accessor_values.call_args.args[0]
        np.testing.assert_allclose(result.sum(axis=1), 1)
        np.testing.assert_array_equal(result[[1, 2, 4, 5]], weights[[1, 2, 4, 5]])
        np.testing.assert_allclose(result[[0, 3], :2], .5)
