import unittest

import numpy as np

from workflow.domains.modeling_studio.canthus_review import review_arc


class CanthusReviewTests(unittest.TestCase):
    def setUp(self):
        self.points = np.array([[0.0, 0.0, 0.0], [0.001, 0.0, 0.0], [0.0, 0.001, 0.0]])
        self.faces = np.array([[0, 1, 2]])
        self.skin = (self.points, self.faces)

    def test_front_and_side(self):
        for shift, expected in ((-0.002, False), (0.002, True)):
            globe = (self.points + [0, 0, shift], self.faces)
            result = review_arc(
                self.skin, globe, [0, 1, 2], np.eye(3), expect_hidden=expected
            )
            self.assertTrue(result["passed"])
            self.assertEqual(result["counts"]["globe"], 3 if expected else 0)

    def test_skin_is_not_globe(self):
        skin = (
            np.vstack([self.points, self.points + [0, 0, 0.004]]),
            np.vstack([self.faces, self.faces + 3]),
        )
        globe = (self.points + [0, 0, 0.002], self.faces)
        result = review_arc(skin, globe, [0, 1], np.eye(3), expect_hidden=True)
        self.assertFalse(result["passed"])
        self.assertEqual(result["counts"]["skin"], 2)

    def test_empty_or_repeated_sample(self):
        for ids in ([], [0, 0], [-1]):
            with self.assertRaises(ValueError):
                review_arc(self.skin, self.skin, ids, np.eye(3), expect_hidden=True)

    def test_outer_corner_uses_same_vertex_in_profile(self):
        from workflow.domains.modeling_studio.canthus_review import review_outer_corner

        points = np.array([[0.01, 0.02, 0.03], [0.04, 0.01, 0.02], [-0.05, 0.02, 0.01]])
        camera = (np.zeros(3), np.eye(3))
        front = review_outer_corner(points, [0, 1, 2], 1, camera, [40, 10])
        side = review_outer_corner(
            points, [0, 1, 2], 1, (camera[0], camera[1][::-1]), [19, 12]
        )
        self.assertEqual(front["errorPx"], 0)
        self.assertEqual(side["vertex"], front["vertex"])
        self.assertEqual(side["deltaPx"], [1, -2])
        with self.assertRaises(ValueError):
            review_outer_corner(points, [0, 1], -1, camera, [40, 10])


class GlobeExposureTests(unittest.TestCase):
    def test_occlusion_and_invalid_crop(self):
        from workflow.domains.modeling_studio.canthus_review import globe_exposure

        points = np.array([[0, 0, 0], [0.003, 0, 0], [0, 0.003, 0]])
        faces = np.array([[0, 1, 2]])
        eye = (points, faces)
        for depth, visible in ((0.001, False), (-0.001, True)):
            skin = (points + [0, 0, depth], faces)
            count = globe_exposure(skin, eye, np.eye(3), np.zeros(3), zoom=2)
            self.assertEqual(count > 0, visible)
        for zoom in (0, 500, np.nan):
            with self.assertRaises(ValueError):
                globe_exposure(skin, eye, np.eye(3), np.zeros(3), zoom=zoom)
