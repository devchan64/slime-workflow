import hashlib
import unittest
from unittest.mock import patch

from scripts import benchmark_finished_head as bench
from workflow.domains.modeling_studio import fresh_finished as finished


class FinishedHeadTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(
            patch.object(
                finished.fresh_face, "rebuild", return_value=(b"face", dict(stages=[]))
            )
        )
        self.ear = self.enterContext(
            patch.object(
                finished.fresh_ear, "apply_generated", return_value=(b"ear", {})
            )
        )
        self.rear = self.enterContext(
            patch.object(
                finished.rear_ear, "apply_generated", return_value=(b"rear", {})
            )
        )
        self.enterContext(
            patch.object(
                finished.rear_ear, "DIGEST", hashlib.sha256(b"ear").hexdigest()
            )
        )
        self.enterContext(
            patch.object(finished, "RESULT_HASH", hashlib.sha256(b"rear").hexdigest())
        )

    def test_finish_sequence(self):
        blob, report = finished.rebuild(None, None)
        self.assertEqual(blob, b"rear")
        self.ear.assert_called_once_with(b"face", (0.7, 0.85, 0.35))
        self.rear.assert_called_once_with(b"ear", 1.0)
        self.assertEqual(
            [s["stage"] for s in report["stages"]], ["freshEarRelief", "rearEar"]
        )
        self.assertEqual(report["finishParameters"]["rearSmoothing"], 1.0)

    def test_rejects_changed_ear_before_smoothing(self):
        self.ear.return_value = (b"different", {})
        with self.assertRaisesRegex(ValueError, "r27.92"):
            finished.rebuild(None, None)
        self.rear.assert_not_called()

    def test_rejects_changed_finish(self):
        self.rear.return_value = (b"different", {})
        with self.assertRaisesRegex(ValueError, "r27.93"):
            finished.rebuild(None, None)

    def test_comparison_rejects_missing_samples_and_different_png(self):
        row = dict(
            inputs={},
            sha256=finished.RESULT_HASH,
            iou=[0.97] * 8,
            comparison="png",
            motion=dict(sourceHash=finished.RESULT_HASH, samples=[]),
        )
        with self.assertRaisesRegex(ValueError, "누락"):
            bench.compare(row, row)
        with self.assertRaisesRegex(ValueError, "comparison"):
            bench.compare(row, dict(row, comparison="changed"))
