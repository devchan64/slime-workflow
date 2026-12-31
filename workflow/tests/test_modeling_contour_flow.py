import unittest

import numpy as np

from workflow.domains.modeling_studio import anatomical_slices as slices, contour_flow as flow


class ContourFlowTests(unittest.TestCase):
    def test_radial_profile_keeps_partial_shoulder_without_measuring_torso(self):
        ring = np.array([[-.3, -.04], [.03, -.04], [.03, .04], [-.3, .04]])
        profile = slices.radial_profile(ring, .09)
        self.assertAlmostEqual(profile[0], 30)
        self.assertAlmostEqual(profile[16], 40)
        self.assertTrue(np.isinf(profile[32]))

    def test_polygon_moments_ignore_sampling_density(self):
        ring = np.array([[0, 0], [2, 0], [8, 0], [8, 4], [0, 4]])
        metrics = slices.polygon_metrics(ring)
        self.assertAlmostEqual(metrics["areaMm2"], 32)
        self.assertAlmostEqual(metrics["aspect"], 2)
        np.testing.assert_allclose(metrics["centerMm"], [4, 2])

    def test_compare_is_invariant_to_relative_scale_and_offset(self):
        y, x = np.mgrid[-16:17, -16:17]
        z = 40. - x*x - y*y
        rows = flow.compare_regions(z, z*3+20, np.ones_like(z, bool))
        self.assertEqual(len(rows), 3)
        for row in rows:
            self.assertEqual(row["iou"], 1.)
            self.assertEqual(row["curveGapPx"], 0.)
            self.assertIsNone(row["angleGap"])

    def test_clipped_and_protected_bumps_are_not_reported_as_defects(self):
        y, x = np.mgrid[-24:25, -24:25]
        z = 30 * np.exp(-(x*x+y*y)/60)
        full = np.ones_like(z, bool)
        for sign, shape in ((1, "ridge"), (-1, "valley")):
            result = flow.inspect(sign*z, full, full)
            self.assertTrue(result["contourAnomaly"])
            self.assertEqual(result["contourAnomaly"][0]["kind"], shape)
            self.assertEqual(result["contourAnomaly"][0]["status"], "protected")
            self.assertFalse(flow.inspect(sign*z, x > 0, full)["contourAnomaly"])

    def test_motion_compares_only_shared_directions(self):
        a = dict(rays=np.array([5., np.inf, 10.]), areaMm2=100.)
        b = dict(rays=np.array([3., 4., 11.]), areaMm2=80.)
        change = slices.motion_changes([a], [b])
        self.assertEqual(change["maxShiftMm"], 2.)
        self.assertAlmostEqual(change["minAreaRatio"], .8)

    def test_open_ridge_has_landmarks_without_closed_loops(self):
        y, x = np.mgrid[-20:21, -20:21]
        field = 10 - x*x*.2 + y*.1
        result = flow.inspect(field, np.ones_like(field, bool), np.zeros_like(field, bool))
        self.assertFalse(result["contourAnomaly"])
        samples = result["contourLandmarks"]
        self.assertGreater(len(samples), 1)
        self.assertTrue(all(p["center"][0] == 20 and p["kind"] == "ridge" for p in samples))
        self.assertEqual(len(result["contourFlow"]["tangentBins15Deg"]), 12)

    def test_relax_keeps_locks_border_and_mirrored_partner(self):
        from workflow.domains.modeling_studio import surface
        y, x = np.mgrid[-10:11, -10:11]
        half = np.column_stack((.1 + x.ravel()*.002, y.ravel()*.002,
                                .0005*np.exp(-(x*x+y*y).ravel()/8)))
        points = np.vstack((half, half * surface.REFLECTION))
        cells = np.arange(len(half)).reshape(x.shape)[:-1, :-1].ravel()
        faces = np.vstack([cells[:, None]+offset for offset in [[0, 1, 22], [0, 22, 21]]])
        faces = np.vstack((faces, faces[:, ::-1]+len(half)))
        data = surface.surface_data(points, faces)
        center = len(half)//2
        spec = dict(operation="contourRelax", center=half[center], radius=.01,
                    strength=.6, maxMove=.001, featureLimit=300, locked=[center+1+len(half)])
        result, _ = surface.patch(points, faces, spec, data)
        self.assertLess(result[center, 2], points[center, 2])
        np.testing.assert_array_equal(result[center+1], points[center+1])
        np.testing.assert_array_equal(result[data[-1]], points[data[-1]])
        np.testing.assert_allclose(result[:len(half)] * surface.REFLECTION, result[len(half):])
        with self.assertRaises(ValueError):
            surface.patch(points, faces, dict(spec, maxMove=.004), data)
