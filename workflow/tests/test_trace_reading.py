"""트레이스 원고의 선택 조건이 본문에 노출되거나 누락되지 않도록 검증한다."""
import unittest

from tools.build_trace_story import reading_lines, validate_reading_choices


class TraceReadingTests(unittest.TestCase):
    def test_branch_lines_require_all_choices_from_an_earlier_scene(self):
        lines = list(reading_lines("[선택 07.01] 왼쪽 길\n[선택 08.01] 오른쪽 길"))
        self.assertEqual(lines[0], dict(requiresChoice="07.01", text="왼쪽 길"))
        first = dict(lines=[], options={"07.01": "왼쪽", "08.01": "오른쪽"})
        validate_reading_choices({"06.12": first, "09.01": dict(lines=lines)})
        for invalid in (lines[:1], [dict(requiresChoice="99.01", text="없는 길")]):
            with self.assertRaises(ValueError):
                validate_reading_choices({"06.12": first, "09.01": dict(lines=invalid)})
        with self.assertRaises(ValueError):
            list(reading_lines("[선택 07] 잘못된 조건"))
