import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from workflow.domains.modeling_studio import service, contract, work_review


class WorkReviewTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        storage = Path(temp.name)
        self.enterContext(patch.object(contract, "STUDIO_PROJECT_ROOT", storage))
        self.project = "검수"
        self.call("studio-create")
        self.root = storage / self.project
        self.folder = self.root / "comparison-r27.5"
        self.folder.mkdir()
        self.binary = service.read_baseline_model(self.root, 1)

        def record(name, content):
            path = self.folder / name
            path.write_bytes(content)
            return dict(
                path=str(path.relative_to(self.root)),
                sha256=hashlib.sha256(content).hexdigest(),
            )

        self.item = dict(
            model=record("head.glb", self.binary),
            comparison=record("views.png", b"png"),
            label="귀",
            meanIoU=0.97,
        )
        self.index = self.root / work_review.INDEX
        self.index.write_text(json.dumps(dict(ear=self.item)))

    def call(self, name, **fields):
        return service.execute_studio_command(
            name, dict(project=self.project, **fields)
        )

    def test_view_without_revision_write(self):
        self.assertEqual(
            self.call("studio-read")["workReviews"], [dict(id="ear", label="귀")]
        )
        response = self.call("studio-file", kind="model", reviewId="ear")
        self.assertEqual(response["meanIoU"], 0.97)
        self.assertEqual(self.call("studio-read")["revisions"], [1])
        self.assertEqual(service.read_baseline_model(self.root, 1), self.binary)
        self.index.unlink()
        self.assertNotIn("workReviews", self.call("studio-read"))

    def test_unknown_changed_and_linked_assets(self):
        with self.assertRaises(ValueError):
            self.call("studio-file", kind="model", reviewId="../")
        model = self.folder / "head.glb"
        model.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            self.call("studio-file", kind="model", reviewId="ear")
        model.unlink()
        model.symlink_to(self.root / "r1" / "model.glb")
        with self.assertRaises(ValueError):
            self.call("studio-file", kind="model", reviewId="ear")
