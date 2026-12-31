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

    def test_pictures_match_before_branch_filtering_and_do_not_change_source(self):
        from tools.build_trace_story import with_pictures

        lines = list(reading_lines("[선택 07.01] 길\n[선택 08.01] 길\n**안내자** 끝"))
        scenes = {"09.01": dict(lines=lines), "09.02": dict(lines=[])}
        adapted = with_pictures(scenes, {
            "09.01": dict(picture="door", alt="문", lines=[
                dict(lines[0], picture="text-only"), lines[1],
                dict(lines[2], picture="key", alt="열쇠"),
            ]),
            "09.02": dict(picture="hold"),
        })
        self.assertEqual(adapted["09.01"]["lines"][0]["requiresChoice"], "07.01")
        self.assertEqual(adapted["09.01"]["lines"][-1]["alt"], "열쇠")
        self.assertEqual(adapted["09.02"]["picture"], "hold")
        self.assertNotIn("picture", scenes["09.01"]["lines"][0])
        self.assertEqual(with_pictures(scenes, {}), scenes)
        for spec in (dict(lines=lines[:1]), dict(lines=[lines[1], lines[0], lines[2]]),
                     dict(picture="door"), dict(alt="문"), dict(picture="text-only", alt="문"),
                     dict(lines=[*lines[:2], dict(lines[2], picture="hold")])):
            with self.subTest(spec=spec), self.assertRaises(ValueError):
                with_pictures(scenes, {"09.01": spec})


class CueTests(unittest.TestCase):
    def test_cues_check_line_and_selection_before_filtering(self):
        from tools.build_trace_story import with_pictures
        book = {"01.01": dict(options={"02.01": "길"}), "03.01": dict(lines=[dict(text="도착")])}
        cue = dict(startLine=1, picture="a", alt="숲길", choice="02.01")
        def attach(*rows):
            return with_pictures(book, {"03.01": dict(pictureCues=list(rows))})
        self.assertEqual(attach(cue)["03.01"]["pictureCues"], [cue])
        self.assertNotIn("pictureCues", book["03.01"])
        for invalid in (dict(startLine=0), dict(choice="04.01"), dict(alt=""), dict(outcome="other")):
            with self.assertRaises(ValueError):
                attach(cue | invalid)
        with self.assertRaises(ValueError):
            attach(cue, cue)
