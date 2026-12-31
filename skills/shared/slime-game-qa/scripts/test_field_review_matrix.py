import csv
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from field_review_matrix import REVIEW_RECORD_COLUMNS, check_review_evidence


class FieldReviewMatrixTests(TestCase):
    def setUp(self):
        temporary_review_directory = TemporaryDirectory()
        self.addCleanup(temporary_review_directory.cleanup)
        self.review_csv_path = Path(temporary_review_directory.name) / "review.csv"
        self.sample_review_rows = [
            ("field", "sample", "hash", True, camera_angle_degrees, "1,2", "계산", "검수", "게임", "일치", "", "")
            for camera_angle_degrees in (0, 90, 180, 270)
        ]

    def find_review_issues(self, observed_review_rows):
        with self.review_csv_path.open("w", encoding="utf-8-sig", newline="") as review_output_file:
            review_csv_writer = csv.writer(review_output_file)
            review_csv_writer.writerow(REVIEW_RECORD_COLUMNS)
            review_csv_writer.writerows(observed_review_rows)
        return check_review_evidence(self.sample_review_rows, self.review_csv_path)

    def test_extra_position_cannot_replace_missing_direction(self):
        second_observation_row = list(self.sample_review_rows[0])
        second_observation_row[5] = "3,4"
        self.assertEqual(self.find_review_issues(self.sample_review_rows + [second_observation_row]), [])
        observed_review_rows = self.sample_review_rows[:-1] + [second_observation_row]
        self.assertEqual(self.find_review_issues(observed_review_rows), ["field sample 270° 행 누락"])

    def test_checks_every_observation_and_changed_ledger(self):
        extra_review_row = list(self.sample_review_rows[0])
        for changed_column_index, changed_field_value, expected_issue_text in [
            (1, "unknown", "범위 밖"), (2, "old", "원장"), (3, False, "월드맵"),
            (7, "", "검수화면근거 누락"), (8, " ", "게임화면근거 누락"),
            (9, "미판정", "미판정"), (9, "재검 대기", "재검 대기"), (9, "차이", "차이"),
        ]:
            with self.subTest(column=changed_column_index, value=changed_field_value):
                modified_review_row = extra_review_row.copy()
                modified_review_row[changed_column_index] = changed_field_value
                detected_review_issues = self.find_review_issues(self.sample_review_rows + [modified_review_row])
                self.assertEqual(len(detected_review_issues), 1)
                self.assertIn(expected_issue_text, detected_review_issues[0])

    def test_rejects_incomplete_record_shape(self):
        with self.assertRaisesRegex(ValueError, "열 수"):
            self.find_review_issues([self.sample_review_rows[0][:-1]])
