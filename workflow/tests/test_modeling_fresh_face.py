import hashlib
import unittest
from unittest.mock import patch

from workflow.domains.modeling_studio import fresh_face, replay_review


class FreshFaceTests(unittest.TestCase):
    def test_command_uses_only_reference_and_archive_entry_point(self):
        self.assertIs(replay_review.RECIPES["freshFace"][0], fresh_face.rebuild)
        self.assertNotIn("freshFace", replay_review.REVIEW_STAGES)

    def test_rejects_changed_base_or_camera_before_sculpt(self):
        with self.assertRaises(ValueError):
            fresh_face.finish(b"unknown", b"camera")
        with patch.object(fresh_face, "BASE_HASH", hashlib.sha256(b"base").hexdigest()):
            with self.assertRaises(ValueError):
                fresh_face.finish(b"base", b"wrong camera")

    def test_registered_generators_still_require_original_inputs(self):
        for module in (
            fresh_face.replay_canthus,
            fresh_face.replay_eye_spacing,
            fresh_face.replay_lower_lid,
            fresh_face.replay_lash_profile,
        ):
            with self.subTest(module=module), self.assertRaisesRegex(ValueError, "r27"):
                module.build(b"unknown")
