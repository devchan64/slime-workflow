import unittest
from pathlib import Path
from unittest.mock import patch

from workflow.common.generator_usage import GENERATOR_USAGE_PATHS, read_generator_usage

class GeneratorUsageTests(unittest.TestCase):
    def test_domain_documents_are_distinct_and_unknown_rejected(self):
        self.assertIn("MiniMax", read_generator_usage("minimax-h3-i2v"))
        self.assertIn("Kimodo", read_generator_usage("kimodo"))
        with self.assertRaises(ValueError):
            read_generator_usage("../kimodo")

    def test_billboard_editor_uses_its_own_manual(self):
        manual = read_generator_usage("asset-editor")
        self.assertEqual(manual, (Path(__file__).resolve().parents[2] / "generators/asset-editor/README.md").read_text(encoding="utf-8"))
        for action in ("상세 보기", "검토 닫기", "저장 결과 다시 확인", "폐기 영향 조회"):
            self.assertIn(action, manual)

    def test_layered_manual_serves_the_domain_quick_start(self):
        manual_text = read_generator_usage("qwen-image-layered")
        manual_path = Path(__file__).resolve().parents[1] / "generators/qwen_image_layered/README.md"
        self.assertEqual(manual_text, manual_path.read_text(encoding="utf-8"))
        self.assertIn("## 빠른 사용법", manual_text)

    def test_missing_document_is_reported(self):
        with patch.dict(GENERATOR_USAGE_PATHS, {"kimodo": Path("/nonexistent/README.md")}):
            with self.assertRaisesRegex(OSError, "사용설명을 읽을 수 없습니다"):
                read_generator_usage("kimodo")
