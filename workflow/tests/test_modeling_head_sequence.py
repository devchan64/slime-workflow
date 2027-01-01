"""표준 두상 경로가 지정한 원본 이외의 등록본을 읽지 않는지 검사한다."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from workflow.domains.modeling_studio import ear_graft
from workflow.domains.modeling_studio import head_sequence as sequence
from workflow.domains.modeling_studio import replay_review as replay
from workflow.domains.modeling_studio import trial_review as trial
from workflow.domains.modeling_studio import work_review as reviews


def digest(data):
    return hashlib.sha256(data).hexdigest()


class HeadSequenceTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.inputs = self.root / trial.INPUTS
        (self.inputs / trial.DEPTH).mkdir(parents=True)
        for entry in (
            replay.REFERENCE,
            trial.VIEWS,
            Path(trial.DEPTH) / sequence.head_sheet.ARCHIVE,
        ):
            (self.inputs / entry).write_bytes(b"input")
        for module, field in (
            (sequence, "DEPTH_HASH"),
            (sequence.replay_fold, "CAMERA_HASH"),
            (sequence.mannequin_head, "REFERENCE_HASH"),
        ):
            self.enterContext(patch.object(module, field, digest(b"input")))
        self.steps = (
            ("replay-lashes-r27.40", digest(b"lashes")),
            ("replay-earGraft-r27.41", digest(b"joined")),
            ("replay-aperture-r27.42", digest(b"opened")),
        )
        self.enterContext(patch.object(sequence, "STEPS", self.steps))
        self.enterContext(patch.object(ear_graft, "EAR_HASH", digest(b"donor")))
        self.enterContext(
            patch.dict(
                replay.RECIPES,
                {
                    "lashes": (self.lashes, "속눈썹"),
                    "earGraft": (self.graft, "귀"),
                    "aperture": (self.aperture, "개안"),
                },
            )
        )

    def register(self, key, data):
        path = self.root / ("comparison-" + key.rsplit("-", 1)[1]) / "model.glb"
        entries = reviews.entries(self.root)
        entries[key] = {"model": trial.store_file(self.root, path, data)}
        (self.root / reviews.INDEX).write_text(json.dumps(entries))

    def lashes(self, reference, archive, style):
        self.assertNotEqual(reference.parent, self.inputs)
        self.assertEqual(reference.read_bytes(), archive.read_bytes())
        return b"lashes", {}

    def graft(self, root):
        self.assertNotEqual(root, self.root)
        items = reviews.entries(root)
        self.assertEqual(set(items), {self.steps[0][0], ear_graft.EAR_REVIEW})
        self.assertEqual(
            reviews.read_asset(root, items[self.steps[0][0]], "model"), b"lashes"
        )
        return b"joined", {}

    def aperture(self, root):
        items = reviews.entries(root)
        self.assertEqual(list(items), [self.steps[1][0]])
        self.assertEqual(
            reviews.read_asset(root, items[self.steps[1][0]], "model"), b"joined"
        )
        return b"opened", {}

    def test_cold_run_does_not_use_or_overwrite_other_models(self):
        self.register(ear_graft.EAR_REVIEW, b"donor")
        self.register(self.steps[1][0], b"unrelated")
        old = reviews.entries(self.root)
        result, trace = sequence.rebuild(self.root)
        self.assertEqual(result, b"opened")
        self.assertEqual(len(trace["stages"]), 3)
        self.assertEqual(list(trace["sourceReviews"]), [ear_graft.EAR_REVIEW])
        self.assertEqual(reviews.entries(self.root), old)

    def test_resume_validates_checkpoint_and_does_not_require_donor(self):
        key = self.steps[1][0]
        self.register(key, b"joined")
        result, trace = sequence.rebuild(self.root, resume=key)
        self.assertEqual(result, b"opened")
        self.assertEqual(len(trace["stages"]), 1)
        self.assertEqual(trace["sourceReviews"], {key: digest(b"joined")})
        with self.assertRaises(ValueError):
            sequence.rebuild(self.root, resume=self.steps[-1][0])
        with self.assertRaises(ValueError):
            sequence.rebuild(self.root, resume="other")

    def test_fail_closed_for_changed_input_source_or_output(self):
        self.register(self.steps[1][0], b"wrong")
        with self.assertRaisesRegex(ValueError, "제작 당시"):
            sequence.rebuild(self.root, resume=self.steps[1][0])
        with (
            patch.dict(replay.RECIPES, lashes=(lambda *a, **kw: (b"wrong", {}), "")),
            self.assertRaisesRegex(ValueError, "재생성 결과"),
        ):
            sequence.rebuild(self.root)
        (self.inputs / trial.VIEWS).write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "카메라"):
            sequence.rebuild(self.root)

    def test_wrong_stage_rejects_resume(self):
        with self.assertRaisesRegex(ValueError, "표준 두상"):
            replay.run(
                self.root, {"stage": "freshHead", "resumeReviewId": self.steps[1][0]}
            )

    def test_lip_finish_can_resume_after_original_endpoint(self):
        previous = self.steps[-1][0]
        self.register(previous, b"opened")
        key = "replay-lipProfile-r27.89"

        def finish(root, *, profile):
            self.assertEqual(list(reviews.entries(root)), [previous])
            self.assertEqual(
                profile,
                replay.lip_profile.Profile(lowerDepthMm=-0.2, lowerRollMm=-0.4),
            )
            return b"finished", {}

        with (
            patch.object(sequence, "LIP_RESULT", (key, digest(b"finished"))),
            patch.dict(replay.RECIPES, lipProfile=(finish, "입술")),
        ):
            result, trace = sequence.rebuild_with_lips(self.root, resume=previous)
            self.assertEqual(result, b"finished")
            self.assertEqual([entry["reviewId"] for entry in trace["stages"]], [key])
            with self.assertRaises(ValueError):
                sequence.rebuild_with_lips(self.root, resume=key)
            with self.assertRaises(ValueError):
                sequence.rebuild(self.root, resume=previous)
