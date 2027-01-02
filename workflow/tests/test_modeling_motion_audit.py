import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts import head_motion_audit as audit


class ResumeTests(unittest.TestCase):
    def test_resume_checks_identity_and_excludes_partial(self):
        with TemporaryDirectory() as folder:
            out = Path(folder)
            report = {"reviewId": "r", "segment": "blinkClearance", "sourceHash": "abc"}
            (out / "blinkClearance.json").write_text(json.dumps(report))
            (out / "all.partial").write_text("{")
            self.assertEqual(
                audit.load_segments(out, "r", "abc"), {"blinkClearance": report}
            )
            for name, digest in [("other", "abc"), ("r", "wrong")]:
                with self.assertRaises(ValueError):
                    audit.load_segments(out, name, digest)
            (out / "all.json").write_text(json.dumps(report))
            with self.assertRaises(ValueError):
                audit.load_segments(out, "r", "abc")

    def test_completed_audit_protected(self):
        with TemporaryDirectory() as folder:
            out = Path(folder)
            (out / "summary.json").touch()
            with self.assertRaises(ValueError):
                audit.load_segments(out, "r", "abc")


class CompleteReviewTests(unittest.TestCase):
    def test_parallel_failure_keeps_completed_segments_only(self):
        from unittest.mock import patch

        with TemporaryDirectory() as folder:
            out = Path(folder)
            failed = audit.motion.ALL_SEGMENTS

            def inspect(root, request):
                key = request[audit.motion.SEGMENT]
                if key == failed:
                    raise ValueError("test")
                return {"reviewId": "r", "segment": key, "sourceHash": "abc"}

            with (
                patch.object(audit.motion, "run", side_effect=inspect),
                self.assertRaises(ValueError),
            ):
                audit.complete_segments(out, "r", out, {}, True)
            reports = audit.load_segments(out, "r", "abc")
            self.assertEqual(set(reports), set(audit.SEGMENTS) - {failed})
            with patch.object(audit.motion, "run", return_value={}) as run:
                audit.complete_segments(out, "r", out, reports, True)
                run.assert_called_once()
                self.assertEqual(run.call_args.args[1]["segment"], failed)

    def test_timing_rejects_changed_or_missing_outputs(self):
        from scripts import head_complete_review as review

        with TemporaryDirectory() as folder:
            a, b = Path(folder) / "a", Path(folder) / "b"
            for target in (a, b):
                target.mkdir()
            with self.assertRaises(ValueError):
                review.compare(a, b, 10, 5)
            for target in (a, b):
                (target / review.ASSESSMENT).write_text("{}")
            with self.assertRaises(ValueError):
                review.compare(a, b, 10, 5)
            for target in (a, b):
                for name in review.required_outputs():
                    (target / name).parent.mkdir(exist_ok=True)
                    (target / name).touch()
            self.assertEqual(review.compare(a, b, 10, 5)["reduction"], 0.5)
            (a / "image.png").write_bytes(b"original")
            with self.assertRaises(ValueError):
                review.compare(a, b, 10, 5)
            (b / "image.png").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                review.compare(a, b, 10, 5)
