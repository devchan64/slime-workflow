import unittest

from scripts import head_profile_register as review


class ReviewGateTests(unittest.TestCase):
    def setUp(self):
        self.report = {
            "meanIoU": 0.97,
            "views": [{"slot": i, "iou": 0.97, "closedPx": [0, 0]} for i in range(8)],
        }
        self.poses = [{"frame": i / 2, "self": 0, "contacts": []} for i in range(15)]

    def test_complete_review(self):
        self.assertAlmostEqual(review.validate(self.report, self.poses), 0.97)

    def test_missing_middle_frame(self):
        del self.poses[3]
        with self.assertRaises(ValueError):
            review.validate(self.report, self.poses)

    def test_eye_exposure(self):
        self.report["views"][1]["closedPx"][0] = 1
        with self.assertRaises(ValueError):
            review.validate(self.report, self.poses)

    def test_no_duplicate_slot(self):
        self.report["views"][1]["slot"] = 0
        with self.assertRaises(ValueError):
            review.validate(self.report, self.poses)

    def test_contact(self):
        self.poses[5]["contacts"] = [1]
        with self.assertRaises(ValueError):
            review.validate(self.report, self.poses)
