import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

from workflow.domains.modeling_studio import service, side_profile as profile, work_review


class SideProfileTests(unittest.TestCase):
    def test_options(self):
        result = service.studio_capabilities()
        self.assertTrue(result["faceInspection"]["sideProfile"]["readOnly"])
        for options in (True, {"settings": {"scale": 0}}, {"settings": {"head": True}},
                        {"offset": 2}, {"includeSamples": 1}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                profile.parse_options(options)

    def test_outermost_edge_and_missing_slice(self):
        points = np.array([[0, 0, 0], [0, 2, 4], [1, 2, 2]])
        faces = np.array([[0, 1, 2]])
        self.assertEqual(profile.outer_depths(points, faces, np.array([1])).tolist(), [2])
        with self.assertRaises(ValueError):
            profile.outer_depths(points, faces, np.array([3]))

    def test_reference_controls_and_model_comparison(self):
        image = BytesIO()
        Image.new("RGB", (2172, 724), "black").save(image, format="PNG")
        defaults = profile.parse_options({})
        _, y, z, _ = profile.reference_rows(image.getvalue(), defaults)
        _, new_y, new_z, _ = profile.reference_rows(image.getvalue(), dict(defaults, horizontal=-3, vertical=4))
        np.testing.assert_allclose(new_y, y + 4)
        np.testing.assert_allclose(new_z, z - 3)
        item = {key: dict(sha256=value) for key, value in profile.CALIBRATION["hashes"].items()}
        item["model"] = dict(sha256="test")
        payload = dict(reviewId="current", sideProfile=dict(compareReviewId="before", includeSamples=True))
        with patch.object(work_review, "entries", return_value={"current": item, "before": item}), \
             patch.object(work_review, "read_asset", return_value=image.getvalue()), \
             patch.object(profile, "parse_binary_model"), \
             patch.object(profile, "collect_world_geometry", return_value=(np.zeros(3), [], [])), \
             patch.object(profile.head_silhouette, "inspect", side_effect=[dict(iou=.97, mmPerPixel=1, maxDistanceMm=dict.fromkeys(("crown","rear","face","jaw"), 1)), dict(iou=.94, maxDistanceMm=dict.fromkeys(("crown","rear","face","jaw"), 2))]), \
             patch.object(profile, "outer_depths", side_effect=[z + 1, z + 5]):
            result = profile.run(Path("project"), payload)
        self.assertAlmostEqual(result["improvementMm"], 4)
        self.assertAlmostEqual(result["headIoUChange"], .03)
        self.assertEqual(result["current"]["guideRows"]["noseTip"]["moveZMm"], -1)
        self.assertEqual(len(result["current"]["samples"]), 253)
        self.assertIn("sideProfile=current", result["current"]["viewPath"])

    def test_unregistered_or_unmatched_reference_is_rejected(self):
        with patch.object(work_review, "entries", return_value={"wrong": {}}):
            for key in ["wrong", "missing"]:
                with self.assertRaises(ValueError):
                    profile.run(Path("project"), dict(reviewId=key, sideProfile={}))
