import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from scripts import review_modeling_iris as iris


class IrisReviewTest(unittest.TestCase):
    def test_width_in_reference_pixels_and_missing_region(self):
        image = np.full((276, 414, 3), 255, np.uint8)
        with self.assertRaises(ValueError):
            iris.span(image)
        image[145:161, 64:112] = 0
        image[145:161, 123:126] = 0
        image[150, 60:100] = 0
        self.assertEqual(iris.span(image), [12, 22])

    def test_camera_and_comparison_must_match_replay(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            path = root / "comparison-r27.70/replay"
            path.mkdir(parents=True)
            camera = root / "inputs/views.json"
            camera.parent.mkdir()
            camera.write_bytes(b"[]")
            item = dict(
                model=dict(path="comparison-r27.70/replay/model.glb"),
                comparison=dict(sha256="a"),
            )
            digest = iris.hashlib.sha256(b"[]").hexdigest()
            inputs = {"views.json": digest, "reference.png": iris.REFERENCE_HASH}
            (path / "report.json").write_text(
                json.dumps(dict(inputs=inputs, review=item))
            )
            with patch.object(iris, "CAMERA_HASH", digest):
                self.assertEqual(iris.fixed_views(root, item), [])
                with self.assertRaises(ValueError):
                    iris.fixed_views(root, dict(item, comparison=dict(sha256="b")))
                camera.write_bytes(b"[1]")
                with self.assertRaises(ValueError):
                    iris.fixed_views(root, item)

    def test_separate_binding_requires_matching_inputs_and_report(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            directory = root / "comparison-r27.134/inner-fold"
            directory.mkdir(parents=True)
            camera = root / "inputs/views.json"
            camera.parent.mkdir()
            camera.write_bytes(b"[]")
            digest = iris.hashlib.sha256(b"[]").hexdigest()
            item = dict(
                model=dict(path="comparison-r27.134/inner-fold/model.glb"),
                comparison=dict(sha256="a"),
            )
            inputs = {"views.json": digest, "reference.png": iris.REFERENCE_HASH}
            report = directory / "report.json"
            report.write_bytes(b"{}")
            binding = dict(
                inputs=inputs,
                review=item,
                reportHash=iris.hashlib.sha256(b"{}").hexdigest(),
            )
            with (
                patch.object(iris, "CAMERA_HASH", digest),
                patch.object(
                    iris.replay, "_fingerprints", return_value=inputs
                ) as current,
            ):
                with self.assertRaises(ValueError):
                    iris.fixed_views(root, item)
                (directory / "review-binding.json").write_text(json.dumps(binding))
                self.assertEqual(iris.fixed_views(root, item), [])
                current.return_value = {}
                with self.assertRaises(ValueError):
                    iris.fixed_views(root, item)
                current.return_value = inputs
                report.write_bytes(b"{} ")
                with self.assertRaises(ValueError):
                    iris.fixed_views(root, item)
