import hashlib
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from tools.audit_field_art import check_returns, inspect_art


class FieldArtAuditTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.record = self.folder / "README.md"

    def test_review_uses_only_its_own_history_hash(self):
        name = "hill-eagle-eye-r2.png"
        content = b"candidate"
        digest = hashlib.sha256(content).hexdigest()
        (self.folder / name).write_bytes(content)
        header = f"[검수 중]({name})\n## 제작 이력\n[r1](hill-eagle-eye-r1.png) {digest}\n"
        self.record.write_text(header)
        self.assertTrue(inspect_art(self.folder)[1])
        self.record.write_text(header + f"[r2]({name}) {digest}")
        self.assertEqual(inspect_art(self.folder), ("검수 중", []))

    def test_registered_image_must_still_match(self):
        name = "hill-eagle-view-v1.png"
        image = self.folder / name
        image.write_bytes(b"old")
        digest = hashlib.sha256(image.read_bytes()).hexdigest()
        self.record.write_text(f"| [원화]({name}) | {digest} |")
        self.assertEqual(inspect_art(self.folder), ("등록본", []))
        image.write_bytes(b"new")
        self.assertTrue(inspect_art(self.folder)[1])
        image.unlink()
        self.assertTrue(inspect_art(self.folder)[1])

    def test_discarded_history_does_not_count_as_current(self):
        self.record.write_text("# 언덕\n## 폐기한 조감도\n[이력](hill-eagle-eye-v1.png)")
        self.assertEqual(inspect_art(self.folder)[0], "폐기 후 공백")

    def test_return_id_must_be_unique_and_point_back(self):
        routes = {
            "hill": [{"id": "west", "target": "city", "targetWaypointId": "gate"}],
            "city": [{"id": "gate", "target": "hill"}],
        }
        self.assertEqual(check_returns("hill", routes), [])
        routes["city"][0]["target"] = "other"
        self.assertTrue(check_returns("hill", routes))
        routes["city"].append({"id": "gate", "target": "hill"})
        self.assertTrue(check_returns("hill", routes))
