import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from workflow.domains.modeling_studio import trial_review, work_review


class TrialReviewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_failed_second_review_leaves_catalog_intact(self):
        with patch.object(
            trial_review, "prepare", side_effect=[{}, ValueError("관통")]
        ):
            with self.assertRaisesRegex(ValueError, "관통"):
                trial_review.publish(self.root, {}, "r27.7", ["low", "high"])
        self.assertFalse((self.root / work_review.INDEX).exists())

    def test_identical_retries_only(self):
        path = self.root / "comparison-r27.7" / "low" / "model.glb"
        asset = trial_review.store_file(self.root, path, b"first")
        self.assertEqual(asset, trial_review.store_file(self.root, path, b"first"))
        with self.assertRaises(ValueError):
            trial_review.store_file(self.root, path, b"second")
        self.assertEqual(path.read_bytes(), b"first")

    def test_no_link_or_external_paths(self):
        (self.root / "link").symlink_to(self.root.parent)
        with self.assertRaises(ValueError):
            trial_review.store_file(self.root, self.root / "link" / "asset", b"x")
        for rev, name in [("r27.01", "low"), ("r27.2", "../outside")]:
            with self.assertRaises(ValueError):
                trial_review.prepare(self.root, {}, rev, name)
