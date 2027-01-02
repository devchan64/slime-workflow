"""제작 문서의 경로와 후보 검수 순서가 어긋나면 해당 문서를 표시한다."""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "skills/shared/slime-modeling-studio"
GUIDES = ROOT / "docs/modeling-studio"
PRODUCTION = SKILL / "references/production.md"
LOCAL_LINK = re.compile(r"\]\(([^)]+)\)")
HEADING = re.compile(r"^#+ (.+)$", re.MULTILINE)


class ModelingStudioDocsTests(unittest.TestCase):
    def test_document_links(self):
        for source in [*SKILL.rglob("*.md"), *GUIDES.glob("*.md")]:
            for link in LOCAL_LINK.findall(source.read_text()):
                path, _, anchor = link.partition("#")
                if ":" in path or (path and not path.endswith(".md")):
                    continue
                dest = source.parent / path if path else source
                with self.subTest(source=source.name, link=link):
                    self.assertTrue(dest.is_file())
                    if anchor:
                        headings = HEADING.findall(dest.read_text())
                        self.assertIn(
                            anchor,
                            {
                                re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-")
                                for h in headings
                            },
                        )

    def test_primary_view_order(self):
        text = (
            PRODUCTION.read_text()
            .split("## 후보를 빠르게 거르는 순서", 1)[1]
            .split("\n## ", 1)[0]
        )
        stages = re.findall(r"^\| ([^|]+?) \|", text, re.MULTILINE)
        self.assertEqual(stages[-5:], ["정면", "후면", "측면", "쿼터뷰", "최종"])

    def test_head_stage_order(self):
        text = (
            PRODUCTION.read_text()
            .split("## 두상 제작 표준 순서", 1)[1]
            .split("\n## ", 1)[0]
        )
        stages = re.findall(r"^\| \d+\. ([^|]+?) \|", text, re.MULTILINE)
        self.assertEqual(
            stages,
            [
                "기본형",
                "투영 조형",
                "턱선 재구성",
                "넓은 면 정리",
                "세부 조형",
                "두상 검수",
            ],
        )
