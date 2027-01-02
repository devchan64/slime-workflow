import unittest

import numpy as np

from workflow.domains.modeling_studio import nape_review as review


class NapeReviewTest(unittest.TestCase):
    def test_width_ignores_lateral_shift_and_detects_local_expansion(self):
        edges = np.tile([80, 180], (575, 1))
        actual = edges + 4
        actual[405, 1] += 10
        result = review.compare(review.width(edges), review.width(actual), review.JOIN, .5)
        self.assertEqual(result["peakRow"], 405)
        self.assertEqual(result["maxMm"], 5)
        self.assertAlmostEqual(result["maeMm"], 5 / 60)

    def test_minimum_avoids_cut_and_contraction_keeps_direction(self):
        values = np.full(575, 100.)
        values[460:465] = 80
        values[520:] = 0
        self.assertEqual(review.minimum(values, .5, 1700), dict(row=460, widthMm=40, heightMm=1470))
        self.assertEqual(review.contraction(values, 440, 460), 20)
        self.assertEqual(review.contraction(values, 460, 480), -25)

    def test_missing_outline_does_not_become_a_width(self):
        mask = np.ones((575, 420), dtype=bool)
        mask[500] = False
        with self.assertRaises(ValueError):
            review.outline(mask)

    def test_missing_or_changed_sheet_blocks_inspection(self):
        from io import BytesIO
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from PIL import Image
        from workflow.domains.modeling_studio import head_registration as cache

        source = BytesIO()
        from unittest.mock import patch
        from workflow.domains.modeling_studio import ear_registration
        pixels = np.full((584, 440, 3), 255, np.uint8)
        pixels[3:584, 84:356] = 80
        pixels[238:374, 6:434] = 80
        Image.fromarray(pixels).save(source, format="PNG")
        with self.assertRaises(ValueError):
            ear_registration.landmarks(np.full_like(pixels, 255))
        rear = np.roll(pixels, 4, axis=0)
        rear[:4] = 255
        corrected, _ = ear_registration.register(pixels, rear)
        report = ear_registration.audit(pixels, rear, corrected)
        self.assertTrue(report["passed"])
        self.assertLess(report["afterMaePx"], report["beforeMaePx"])
        self.assertFalse(ear_registration.audit(pixels, rear, rear)["passed"])
        pair = (source.getvalue(), source.getvalue())
        mock = patch.object(cache, "images", return_value=pair)
        mock.start()
        self.addCleanup(mock.stop)
        self.addCleanup(cache.expected.cache_clear)
        self.addCleanup(cache.registered_head.cache_clear)
        source = BytesIO()
        Image.new("RGB", (2172, 724), "gray").save(source, format="PNG")
        data = source.getvalue()
        with TemporaryDirectory() as directory:
            root = Path(directory)
            self.assertFalse(cache.audit(root, data, data)[0]["verified"])
            cache.prepare(root, data, data)
            status, files = cache.audit(root, data, data)
            self.assertTrue(status["verified"])
            self.assertEqual(len(files), 10)
            self.assertFalse(cache.audit(root, data + b"changed", data)[0]["verified"])
            (root / cache.CACHE / "rear.png").write_bytes(b"broken")
            result = {}
            cache.attach(result, root, data, data, None, None, None)
            self.assertIn("rear.png", result["napeReview"]["unavailable"])
            self.assertNotIn("registeredSheets", result)
