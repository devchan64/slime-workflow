import unittest

import numpy as np

from workflow.domains.modeling_studio import head_silhouette as head, side_profile


class HeadSilhouetteTests(unittest.TestCase):
    def setUp(self):
        self.target = np.zeros((575, 430), bool)
        self.target[30:450, 40:390] = True
        self.reference = np.pad(self.target, head.PADDING)

    def compare(self, mask):
        return head.compare(self.reference, np.pad(mask, head.PADDING), .5, preview=True)

    def test_neck_and_torso_are_excluded(self):
        model = self.target.copy()
        model[430:, 100:180] = True
        model[540:, :] = True
        result = self.compare(model)
        self.assertEqual(result["iou"], 1)
        self.assertTrue(result["differencePng"])
        self.assertEqual(set(result["maxDistanceMm"].values()), {0})

    def test_rear_and_crown_change_score_even_when_face_is_identical(self):
        model = self.target.copy()
        model[160:300, 40:50] = False
        model[24:30, 120:270] = True
        result = self.compare(model)
        self.assertEqual(result["missingPixels"], 1400)
        self.assertEqual(result["excessPixels"], 900)
        self.assertLess(result["iou"], 1)
        self.assertEqual(result["maxDistanceMm"], dict(rear=5, crown=3, face=0, jaw=0))

    def test_projection_uses_fixed_world_alignment(self):
        calibration = side_profile.CALIBRATION
        body, fit = calibration["bodyFit"], calibration["headFit"]
        unit = body["metresPerPixel"]
        points = np.array([[0, body["height"] - (fit["top"] + y * fit["scale"] - body["top"]) * unit,
                            (fit["left"] + x * fit["scale"] - body["originX"]) * unit]
                           for x, y in [(100, 100), (160, 100), (100, 160)]])
        mask = head.project_mask(points, np.array([[0, 1, 2]]), self.target.shape, calibration)
        self.assertTrue(mask[head.PADDING + 110, head.PADDING + 110])
        self.assertFalse(mask[head.PADDING + 150, head.PADDING + 150])
        with self.assertRaises(ValueError):
            head.project_mask(points + [0, 0, 1], np.array([[0, 1, 2]]), self.target.shape, calibration)

    def test_crown_review_blocks_local_regression_and_missing_regions(self):
        prior = dict(iou=.97, maxDistanceMm=dict(crown=5, rear=9, face=2, jaw=4))
        current = dict(iou=.99, mmPerPixel=.58, maxDistanceMm=dict(crown=.58, rear=.58, face=2, jaw=4))
        self.assertTrue(head.compare_crown_rear(current, prior, "base")["passed"])
        for key, value in (("face", 2.1), ("jaw", None), ("rear", .6), ("crown", .9)):
            modified = dict(current, maxDistanceMm=current["maxDistanceMm"] | {key: value})
            result = head.compare_crown_rear(modified, prior, "base")
            self.assertFalse(result["checks"][key])
            self.assertFalse(result["passed"])
        self.assertFalse(head.compare_crown_rear(dict(current, iou=.97), prior, "base")["passed"])

    def test_retention_accepts_ties_but_not_hidden_regression(self):
        baseline = side_profile.CALIBRATION["retention"]
        report = dict(iou=baseline["minimumIoU"], maxDistanceMm=baseline["maxDistanceMm"].copy())
        self.assertTrue(head.check_retention(report, baseline)["passed"])
        report["iou"] -= 1e-7
        self.assertFalse(head.check_retention(report, baseline)["passed"])
        report["iou"] = 1
        for key, limit in baseline["maxDistanceMm"].items():
            for value in (None, limit + 1e-6):
                report["maxDistanceMm"][key] = value
                result = head.check_retention(report, baseline)
                self.assertFalse(result["passed"])
                self.assertFalse(result["checks"][key])
            report["maxDistanceMm"][key] = limit
