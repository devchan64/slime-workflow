import unittest

import numpy as np

from workflow.domains.modeling_studio import head_review as review


class HeadReviewTests(unittest.TestCase):
    def setUp(self):
        y, x = np.indices((100, 100))
        self.mask = (x-50)**2 + (y-50)**2 < 44**2
        self.depth = x * .25
        self.ear = (x > 85) & (abs(y-50) < 10)

    def test_missing_ear_is_visible_despite_high_overlap(self):
        result = review.measure_view(self.mask, self.mask & ~self.ear, 88, {"ear": self.ear})
        self.assertGreater(result["iou"], .95)
        region = result["regions"]["ear"]
        self.assertIsNone(region["boundary"]["error"])
        self.assertGreater(region["boundary"]["referenceSamples"], 0)
        self.assertEqual(region["coverage"], 0)
        self.assertIn("ear 외곽 누락", review.review_flags(result))

    def test_same_silhouette_with_displaced_levels(self):
        result = review.measure_view(self.mask, self.mask, 100, {}, calibrated=self.depth,
                                     actual=self.depth+1, landmarks={"nose": ((0, 0), (3, 4))})
        self.assertEqual(result["iou"], 1)
        self.assertEqual(result["landmarkErrorPct"]["nose"], 5)
        for level in result["regions"]["whole"]["depth"]["contours"]:
            self.assertEqual(level["error"]["p95Pct"], 4)

    def test_missing_lines_are_not_perfect_matches(self):
        result = review.measure_view(self.mask, self.mask, 100, {}, calibrated=self.depth,
                                     actual=self.depth*0)
        for level in result["regions"]["whole"]["depth"]["contours"]:
            self.assertIsNone(level["error"])
            self.assertEqual(level["missingRatio"], 1)

    def test_incomplete_input(self):
        with self.assertRaises(ValueError):
            review.review_mesh(None, 0, [], [])
        with self.assertRaises(ValueError):
            review.measure_view(self.mask, self.mask, 0, {})

    def test_identical_view_has_no_warning(self):
        result = review.measure_view(self.mask, self.mask, 88, {}, calibrated=self.depth,
                                     actual=self.depth, landmarks={"nose": ((1, 2), (1, 2))})
        self.assertEqual(review.review_flags(result), [])


class EyeInkTests(unittest.TestCase):
    def test_empty_windows_are_unmeasured_and_gray_panel_is_ignored(self):
        from workflow.domains.modeling_studio.head_review import eye_ink_overlap

        sheet = np.full((3312, 1242, 3), 255, dtype=np.uint8)
        sheet[:, 414:828] = 0
        sheet[180, 130:134, 0] = 100
        sheet[180, 958:960, 0] = 100
        measurements = eye_ink_overlap(sheet)
        self.assertEqual(measurements[0]["inkIoU"], 0.5)
        self.assertIsNone(measurements[1]["inkIoU"])


class SectionDentTests(unittest.TestCase):
    def test_sloped_surface_and_occlusion(self):
        depth = np.indices((21, 21))[1].astype(float)
        region = np.zeros_like(depth, dtype=bool)
        region[10, 10] = True
        valid = np.ones_like(region)
        self.assertEqual(review.section_dents(depth, valid, region)["maximum"], 0)
        depth[10, 10] -= 3
        self.assertEqual(review.section_dents(depth, valid, region)["p95"], 3)
        valid[10, 13] = False
        self.assertEqual(review.section_dents(depth, valid, region)["samples"], 3)
        valid[10, 10] = False
        self.assertIsNone(review.section_dents(depth, valid, region))


class ProfileEyeTests(unittest.TestCase):
    def test_missing_profile_is_not_a_pass(self):
        reference = np.full((414, 414, 3), 255, dtype=np.uint8)
        actual = reference.copy()
        self.assertIsNone(review.profile_eye_overlap(reference, actual, 6))
        reference[186:204, 106:110] = 50
        self.assertEqual(review.profile_eye_overlap(reference, actual, 6)["overlap"], 0)
        actual[186:204, 106:108] = 50
        measured = review.profile_eye_overlap(reference, actual, 6)
        self.assertEqual(measured["widthMaePx"], 2)
        self.assertEqual(measured["overlap"], .5)
        with self.assertRaises(ValueError):
            review.profile_eye_overlap(reference, actual, 7)


class EyeBandTests(unittest.TestCase):
    def test_mirrored_profile_windows_and_missing_reference(self):
        empty = np.full((414, 414, 3), [215, 143, 82], dtype=np.uint8)
        reference = empty.copy()
        reference[173:179, 280:296] = 42
        reference[185:204, 277:290] = 220
        result = review.eye_band_errors(reference, empty, 2)
        self.assertEqual(result["upperLineMaePx"], 6)
        self.assertEqual(result["scleraMaePx"], 13)
        other = empty.copy()
        other[:, 68:148] = reference[:, 262:342][:, ::-1]
        self.assertEqual(result, review.eye_band_errors(other, empty, 6))
        self.assertIsNone(review.eye_band_errors(empty, empty, 6))
        with self.assertRaises(ValueError):
            review.eye_band_errors(reference, empty, 4)


class EarSpacingTests(unittest.TestCase):
    def test_two_lines_are_required_for_a_gap(self):
        from workflow.domains.modeling_studio.head_review import rear_ear_spacing

        frame = np.full((414, 414, 3), 160, dtype=np.uint8)
        for y in range(195, 241):
            first = round(80 + .28 * (y - 220))
            frame[y, [first, first + 14, 413 - first]] = 85
        self.assertEqual(rear_ear_spacing(frame), [
            {"rows": 46, "medianPx": 14.0},
            {"rows": 0, "medianPx": None},
        ])
