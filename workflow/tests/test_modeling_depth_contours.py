import base64
import unittest

import cv2
import numpy as np

from workflow.domains.modeling_studio import depth_contours as contours


class DepthContoursTests(unittest.TestCase):
    def test_holdout_does_not_fit_its_own_defect(self):
        relative = np.tile(np.arange(40, dtype=float), (40, 1))
        actual = 3 * relative + 40
        calibration = np.indices(actual.shape)[0] < 20
        actual[25:30, 10:15] += 15
        actual[25:30, 25:30] -= 15
        for local in (False, True):
            result = contours.compare(relative, actual, np.ones_like(calibration), calibration, 5, local)
            self.assertAlmostEqual(result["scale"], 3)
            self.assertAlmostEqual(result["offset"], 40)
            image = cv2.imdecode(np.frombuffer(base64.b64decode(result["heatmap"]), np.uint8), 1)
            self.assertGreater(image[27, 12, 2], image[27, 12, 0])
            self.assertGreater(image[27, 27, 0], image[27, 27, 2])

    def test_no_lines_across_missing_pixels(self):
        values = np.array([[0, 5, 12, 18, 30]])
        mask = np.array([[True, True, False, True, True]])
        np.testing.assert_array_equal(contours.contour_lines(values, mask, 10),
                                      [[False, False, False, False, True]])

    def test_camera_scale_changes_pixels_but_not_physical_depth(self):
        vertices = np.array([[.2, .5, .09]])
        view = dict(yaw=0, elevation=0, offsetX=0, offsetY=0)
        first = contours.project(vertices, 0, dict(view, scale=1))
        second = contours.project(vertices, 0, dict(view, scale=2))
        self.assertAlmostEqual(first[0, 2], second[0, 2])
        self.assertNotEqual(first[0, 0], second[0, 0])

    def test_invalid_calibration_and_view(self):
        plane = np.arange(200.)
        for estimate in [plane * 0, -plane, plane * np.nan]:
            with self.assertRaises(ValueError):
                contours.fit_relative_depth(estimate, plane, plane >= 0)
        for request in [dict(view=True), dict(view=8), dict(view=1, stepMm=0)]:
            with self.assertRaises(ValueError):
                contours.inspect(None, None, request, None)
