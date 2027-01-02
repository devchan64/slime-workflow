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

    def test_side_sheets_are_optional_and_hash_checked(self):
        self.assertNotIn("sideHeadSheet", self.call("studio-file", kind="model", reviewId="ear"))
        item = dict(self.item, sideBodySheet=self.item["comparison"], sideHeadSheet=self.item["comparison"])
        work_review.register(self.root, {"side": item})
        result = self.call("studio-file", kind="model", reviewId="side")
        self.assertEqual(result["sideHeadSheet"], result["comparison"])
        self.assertEqual(result["sideBodySheet"], result["comparison"])
        item["sideHeadSheet"] = dict(item["sideHeadSheet"], sha256="invalid")
        with self.assertRaises(ValueError):
            work_review.register(self.root, {"bad": item})

    def test_body_guide_scores_require_matching_sheet(self):
        scores = [[95.5] * 8 for _ in range(5)]
        item = dict(self.item, guideScores=scores)
        with self.assertRaises(ValueError):
            work_review.register(self.root, {"body": item})
        item["bodyGuides"] = self.item["comparison"]
        work_review.register(self.root, {"body": item})
        result = self.call("studio-file", kind="model", reviewId="body")
        self.assertEqual(result["guideScores"], scores)
        scores[0][0] = float("nan")
        with self.assertRaises(ValueError):
            work_review.register(self.root, {"bad": item})

    def test_face_outline_scores_are_independent(self):
        scores = [10, 20, 30, 40, 50]
        item = dict(self.item, faceOutlineScores=scores)
        with self.assertRaises(ValueError):
            work_review.register(self.root, {"face": item})
        item.update(faceGuides=self.item["comparison"], faceContours=self.item["comparison"])
        work_review.register(self.root, {"face": item})
        result = self.call("studio-file", kind="model", reviewId="face")
        self.assertEqual(result["faceOutlineScores"], scores)
        self.assertEqual(result["faceContours"], result["comparison"])
        self.assertNotIn("guideScores", result)
        for bad in (scores[:4], [True] * 5, [101] * 5):
            with self.assertRaises(ValueError):
                work_review.register(self.root, {"bad": dict(item, faceOutlineScores=bad)})

    def test_new_review_sheets(self):
        item = dict(self.item, faceGuides=self.item["comparison"], bodyGuides=self.item["comparison"], silhouetteViews=self.item["comparison"], combinedPoses=self.item["comparison"])
        work_review.register(self.root, {"head": item})
        result = self.call("studio-file", kind="model", reviewId="head")
        for key in ("faceGuides", "bodyGuides", "silhouetteViews", "combinedPoses"):
            self.assertEqual(result[key], result["comparison"])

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

    def test_register_is_atomic_and_never_replaces_prior_evidence(self):
        image = self.item["comparison"]
        before = self.index.read_bytes()
        updated = dict(self.item, shapeEvidence=image)
        with self.assertRaises(ValueError):
            work_review.register(
                self.root,
                dict(
                    ear=updated,
                    other=dict(self.item, comparison=dict(image, sha256="bad")),
                ),
            )
        self.assertEqual(before, self.index.read_bytes())
        work_review.register(self.root, dict(ear=updated))
        result = self.call("studio-file", kind="model", reviewId="ear")
        self.assertEqual(result["shapeEvidence"], result["comparison"])
        with self.assertRaises(ValueError):
            work_review.register(self.root, dict(ear=self.item))

    def test_reject_oversized_display_before_writing_index(self):
        from workflow.domains.modeling_studio import modeling

        before = self.index.read_bytes()
        with patch.object(work_review, "REVIEW_TRIANGLES", 1):
            with self.assertRaisesRegex(ValueError, "삼각형"):
                work_review.register(self.root, {"oversized": self.item})
        self.assertEqual(self.index.read_bytes(), before)

    def test_shaded_comparison_optional_and_hash_checked(self):
        self.assertNotIn("shadedComparison", work_review.load(self.root, "ear"))
        updated = dict(self.item, shadedComparison=self.item["comparison"])
        work_review.register(self.root, dict(ear=updated))
        result = self.call("studio-file", kind="model", reviewId="ear")
        self.assertEqual(result["shadedComparison"], result["comparison"])
        bad = dict(updated, shadedComparison=dict(self.item["comparison"], sha256="bad"))
        with self.assertRaises(ValueError):
            work_review.register(self.root, dict(other=bad))
        self.assertNotIn("other", work_review.entries(self.root))
