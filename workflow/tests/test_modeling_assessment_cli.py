import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch

from scripts import assess_modeling_head as audit


class HeadAuditTest(unittest.TestCase):
    def test_blind_order_and_identity(self):
        with (
            TemporaryDirectory() as directory,
            patch.object(audit.replay_review, "_fingerprints", return_value={}),
        ):
            root = Path(directory)
            (root / audit.trial_review.VIEWS).write_text("[]")
            target = dict(sha256="selected")
            key = dict(inputs={}, views=[], columns=[dict(sha256="other"), target])
            for _ in range(2):
                key["columns"].reverse()
                self.assertIs(audit.select_column(key, "selected", root), target)
            key["columns"].append(target)
            with self.assertRaises(ValueError):
                audit.select_column(key, "selected", root)
            key["columns"].pop()
            key["views"] = [1]
            with self.assertRaises(ValueError):
                audit.select_column(key, "selected", root)

    def test_full_motion_required(self):
        rows = [
            dict(
                segment=name,
                step=index,
                parameters=params.tolist(),
                pairCount=45,
                selfHitsByPart=[0] * 10,
                selfHits=0,
                contacts=[],
                clearanceMm=0.3,
                rootErrorMm=0,
            )
            for name, index, params in audit.motion.samples()
        ]
        report = dict(sourceHash="selected", samples=rows)
        self.assertEqual(audit.validate_samples(report, "selected"), 0.3)
        with self.assertRaises(ValueError):
            audit.validate_samples(report, "old")
        for change in (
            dict(contacts=[1]),
            dict(contacts=None),
            dict(selfHits=None),
            dict(pairCount=44),
            dict(selfHitsByPart=[1] * 10),
            dict(parameters=[]),
            dict(clearanceMm=0),
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                audit.validate_samples(
                    dict(report, samples=[*rows[:-1], dict(rows[-1], **change)]),
                    "selected",
                )
        rows.pop()
        with self.assertRaises(ValueError):
            audit.validate_samples(report, "selected")

    def test_gaze_requires_both_eyes_and_all_cases(self):
        import numpy as np

        pivots = np.array([[-0.032, 0.83, 0.046], [0.032, 0.83, 0.046]])
        rows = [
            dict(
                case=name,
                eyeAngles=[left, right],
                blink=blink,
                eyeErrorMm=[0.0, 0.0],
                selfHits=0,
                contacts=[],
                selfHitsByPart=[0] * 10,
                pairCount=45,
                clearanceMm=0.3,
                rootErrorMm=0,
                passed=True,
            )
            for name, (left, right, blink) in audit.motion.gaze_cases(pivots)
        ]
        report = dict(
            sourceHash="selected", segment="gazeBlink", passed=True, samples=rows
        )
        self.assertEqual(audit.validate_gaze(report, "selected", pivots), 0.3)
        for change in (
            dict(eyeErrorMm=[0]),
            dict(eyeErrorMm=[0, 1]),
            dict(eyeAngles=[[1, 1], [0, 0]]),
            dict(passed=False),
            dict(contacts=[1]),
            dict(contacts=None),
            dict(selfHits=None),
        ):
            altered = dict(report, samples=[*rows[:-1], dict(rows[-1], **change)])
            with self.assertRaises(ValueError):
                audit.validate_gaze(altered, "selected", pivots)
        with self.assertRaises(ValueError):
            audit.validate_gaze(dict(report, samples=rows[:-1]), "selected", pivots)

    def test_stress_pose_cannot_substitute_for_studio_pose(self):
        rows = [
            dict(
                segment=name,
                step=i,
                parameters=params.tolist(),
                selfHitsByPart=[0] * 10,
                selfHits=0,
                contacts=[],
                pairCount=45,
                clearanceMm=0.3,
                rootErrorMm=0,
            )
            for name, i, params in audit.motion.samples()
        ]
        report = dict(sourceHash="selected", segment="studioCycle", samples=rows)
        with self.assertRaises(ValueError):
            audit.validate_samples(report, "selected", segment="studioCycle")

    def test_coverage_includes_studio_and_gaze(self):
        row = dict(
            selfHitsByPart=[0] * 10,
            pairCount=45,
            selfHits=0,
            contacts=[],
            rootErrorMm=0,
        )
        stress = dict(samples=[row] * 28)
        gaze = dict(samples=[dict(row, rootErrorMm=0.0005)] * 10)
        basic = audit.motion_coverage(stress, None, None)
        self.assertFalse(basic["extended"])
        self.assertEqual(basic["pairChecks"], 1260)
        full = audit.motion_coverage(stress, stress, gaze)
        self.assertTrue(full["extended"])
        self.assertEqual(full["partChecks"], 660)
        self.assertEqual(full["pairChecks"], 2970)
        self.assertEqual(full["maxRootErrorMm"], 0.0005)
