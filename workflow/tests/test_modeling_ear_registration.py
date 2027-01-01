import unittest

from scripts.register_ear_fold import fit, motion, validate_checks


class RegistrationTest(unittest.TestCase):
    def test_reject_unrelated_or_incomplete_evidence(self):
        digest = "same"
        report = {"sourceHash": digest, "samples": []}
        transfer = {
            "sourceHash": fit.SOURCE_HASH,
            "candidateHash": digest,
            "samples": [],
        }
        with self.assertRaisesRegex(ValueError, "해시"):
            validate_checks("different", report, report, transfer)
        with self.assertRaisesRegex(ValueError, "표정"):
            validate_checks(digest, report, report, transfer)
        rows = [
            {"segment": label, "step": index} for label, index, _ in motion.samples()
        ]
        transfer["samples"] = rows
        with self.assertRaisesRegex(ValueError, "시선"):
            validate_checks(digest, dict(report, samples=rows), report, transfer)
