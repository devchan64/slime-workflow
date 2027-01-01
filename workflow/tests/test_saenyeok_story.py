"""비공개 채택 원고가 있는 작업공간에서만 실제 발행 결과를 점검한다."""
from pathlib import Path
from unittest import TestCase, skipUnless

from tools.build_saenyeok_story import compile_story
from tools.build_saenyeok_fields import COMPANIONS, FORMATIONS, KIRAN, MAEL, YEOUL

SOURCE = Path(__file__).resolve().parents[3] / "slime-lore/world/character-story/saenyeok"


@skipUnless(SOURCE.is_dir(), "새녘편 채택 원고가 필요합니다.")
class SaenyeokReleaseTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.book = compile_story(SOURCE)

    def test_spring_transition_preserves_field_and_previous_save(self):
        scenes = self.book["scenes"]
        self.assertIn("01650e9dc46504a0d6f083e3df64be04fccc28bf2caa220369910a251edaece7",
                      self.book["compatibleProgressRevisions"])
        chapter = (SOURCE / "chapter-51-main.md").read_text(encoding="utf-8")
        opening = chapter.split("### 51.05 ", 1)[1].split("\n\n")[2]
        self.assertEqual(scenes["51.05"]["lines"][0]["text"], opening)
        self.assertEqual(scenes["51.06"]["picture"], "hold")
        for key in ("51.05", "51.06", "51.07"):
            self.assertNotIn("destination", scenes[key])

    def test_dream_entry_keeps_old_destination_and_optional_origin(self):
        scenes = self.book["scenes"]
        self.assertEqual(scenes["46.01"]["stayAtOrigin"], scenes["48.01"]["destination"])
        self.assertEqual(scenes["46.01"]["destination"], scenes["55.01"]["destination"])
        self.assertEqual([key for key, scene in scenes.items() if "stayAtOrigin" in scene], ["46.01"])

    def test_text_only_scenes_keep_dialogue_and_resume_illustrations(self):
        scenes = self.book["scenes"]
        hidden = {key for key, scene in scenes.items() if scene.get("picture") == "text-only"}
        self.assertEqual(hidden, {
            "08.11", "09.10", "11.03", "11.12", "14.03",
            "16.10", "17.03", "20.06", "21.04",
            "21.10", "22.04", "23.06", "24.10", "28.06", "30.11",
            "32.07", "37.02", "37.08", "39.11", "41.03", "41.09", "42.09",
            "45.07", "45.09",
        })
        for route in self.book["routes"]:
            path = route["scenes"]
            if "32.07" in path:
                self.assertTrue(scenes["32.07"]["lines"])
                self.assertEqual(path[path.index("32.07") + 1], "32.08")
                self.assertNotIn("picture", scenes["32.08"])
            for index, key in enumerate(path[:-1]):
                if key not in hidden:
                    continue
                with self.subTest(scene=key, choices=route["choices"]):
                    self.assertTrue(scenes[key]["lines"])
                    self.assertNotIn("picture", scenes[path[index + 1]])

    def test_hold_uses_the_previous_illustrated_scene_on_every_route(self):
        scenes = self.book["scenes"]
        sources = {
            "08.02": "08.01", "13.06": "13.05", "15.01": "14.11",
            "16.06": "16.05", "19.11": "19.10", "25.08": "25.07",
            "49.05": "49.04", "49.07": "49.06", "51.01": "50.10", "51.06": "51.05",
            "54.02": "54.01", "55.02": "55.01", "55.06": "55.05", "55.10": "55.09",
            "56.01": "55.11", "56.06": "56.05", "57.02": "57.01", "61.05": "61.04", "62.09": "62.08",
        }
        held = {key for key, scene in scenes.items() if scene.get("picture") == "hold"}
        self.assertEqual(held, set(sources))
        for route_index, route in enumerate(self.book["routes"]):
            path = route["scenes"]
            ending = "61.05" if route["choices"][-1] == "먼저 깨운다" else "62.09"
            expected = (held - {"61.05", "62.09"}) | {ending}
            self.assertEqual(held.intersection(path), expected)
            for key in expected:
                source = sources[key]
                with self.subTest(scene=key, choices=route["choices"]):
                    index = path.index(key)
                    self.assertGreater(index, 0)
                    self.assertEqual(path[index - 1], source)
                    self.assertNotIn("picture", scenes[source])
                    scene = scenes[key]
                    lines = scene["variants"][route_index] if "variants" in scene else scene["lines"]
                    self.assertTrue(lines)
                    self.assertNotIn("picture", scenes[path[index + 1]])

    def test_new_illustrations_wait_for_their_narrative_cue(self):
        scenes = self.book["scenes"]
        first_visible = {
            "49.03": 1, "54.08": 1, "58.08": 1, "59.05": 1,
            "48.10": 1, "53.06": 1, "56.03": 1, "58.09": 1, "62.07": 1, "63.03": 1,
            "48.09": 1, "53.03": 1, "54.10": 1, "58.06": 1,
            "59.02": 3, "60.11": 0, "62.02": 1, "63.09": 1,
        }
        for index, route in enumerate(self.book["routes"]):
            self.assertEqual("62.02" in route["scenes"], route["choices"][-1] == "함께 남는다")
            self.assertEqual("62.07" in route["scenes"], route["choices"][-1] == "함께 남는다")
            for key, start in first_visible.items():
                if key not in route["scenes"]:
                    continue
                with self.subTest(scene=key, route=index):
                    scene = scenes[key]
                    self.assertNotIn("picture", scene)
                    lines = scene["variants"][index] if "variants" in scene else scene["lines"]
                    self.assertGreater(len(lines), start)
                    self.assertEqual(
                        [line.get("picture") for line in lines],
                        ["text-only"] * start + [None] * (len(lines) - start),
                    )

    def test_reunion_mentions_only_the_selected_document(self):
        variants = self.book["scenes"]["63.01"]["variants"]
        expected = {"먼저 깨운다": "함께 서명한 종이를", "함께 남는다": "채택 뒤 남긴 별지를"}
        for route, lines in zip(self.book["routes"], variants, strict=True):
            text = lines[0]["text"]
            self.assertIn(expected[route["choices"][-1]], text)
            self.assertNotIn("또는", text)

    def test_reading_book_shows_the_chosen_action_without_branch_labels(self):
        actions = {
            "먼저 깨운다": "다음 낭독집에 옮겨 적을 때 새녘이 쓴 부탁만 개인 수첩에 따로 적는다.",
            "함께 남는다": "당일 판을 건드리지 않고 다음 낭독집에는 실제 필자에게 직접 허락을 받도록 별지를 끼운다.",
        }
        variants = self.book["scenes"]["63.08"]["variants"]
        for route, lines in zip(self.book["routes"], variants, strict=True):
            action = actions[route["choices"][-1]]
            self.assertEqual(lines[0]["text"], f"관측실 아래 이름표를 거두고 다음 낭독집에 옮길 줄을 고른다. {action} 다음 번의 ‘새녘’ 칸은 비운다.")

    def test_interview_and_final_choice_only_reveal_seen_evidence(self):
        scenes = self.book["scenes"]
        for index, route in enumerate(self.book["routes"]):
            order, _, ending = route["choices"]
            with self.subTest(choices=route["choices"]):
                envelope = scenes["06.16"]["variants"][index][0]["text"]
                self.assertEqual("찢은 종이" in envelope, not order.endswith("샘"))
                self.assertEqual("면담 자리까지 동행" in envelope, order.endswith("샘"))
                memory = scenes["57.01"]["variants"][index][0]["text"]
                self.assertEqual("첫날" in memory, order.startswith("불"))
                self.assertEqual("반사판을 기울이던" in memory, not order.startswith("불"))
                self.assertEqual("바늘이 둘째 밤" in memory, order == "샘불별")
                record = scenes["63.06"]["variants"][index][0]["text"]
                self.assertEqual("기도문과 집필자" in record, ending == "먼저 깨운다")
                self.assertEqual("두 숨표" in record, ending == "함께 남는다")
                self.assertEqual(record.count("베라가 그 기록 한 벌을 받아 든다."), 1)

    def test_reader_access_and_common_actions_follow_selected_path(self):
        scenes = self.book["scenes"]
        for index, route in enumerate(self.book["routes"]):
            with self.subTest(choices=route["choices"]):
                reply = scenes["63.06"]["variants"][index][-1]
                self.assertEqual(reply["speaker"], "새녘")
                self.assertIn("글쓴이들 이름이 적힌 데까지요.", reply["text"])
                for key in ("44.07", "48.05"):
                    self.assertNotIn("두 경우 모두", scenes[key]["variants"][index][0]["text"])

    def test_smile_is_revealed_after_the_last_reply(self):
        lines = self.book["scenes"]["63.11"]["lines"]
        self.assertEqual(lines[-2]["text"], "그때도 한 번은 얼굴 좀 봐 줘.")
        self.assertEqual([line.get("picture") for line in lines], ["text-only"] * 4 + [None])

    def test_map_is_bidirectional_and_connected(self):
        atlas = self.book["atlas"]
        places = atlas["places"]
        reached = set()
        pending = [atlas["start"]]
        while pending:
            current = pending.pop()
            if current in reached:
                continue
            reached.add(current)
            for neighbor in places[current]["exits"]:
                self.assertIn(current, places[neighbor]["exits"])
                pending.append(neighbor)
        self.assertEqual(reached, set(range(19)))

    def test_every_route_has_one_ending_and_all_required_resources(self):
        routes = self.book["routes"]
        self.assertEqual(len(set(route["choices"] for route in routes)), 24)
        for index, route in enumerate(routes):
            with self.subTest(choices=route["choices"]):
                keys = route["scenes"]
                self.assertEqual(len(set(keys)), 673)
                self.assertEqual(keys[-1][:3], "63.")
                self.assertEqual("61.01" in keys, route["choices"][2] == "먼저 깨운다")
                self.assertNotEqual("61.01" in keys, "62.01" in keys)
                self.assertNotEqual("32.01" in keys, "32.05" in keys)
                bag = set(self.book["initial"])
                party = ()
                teams = []
                team = []
                battles = inquiries = 0
                for key in keys:
                    scene = self.book["scenes"][key]
                    lines = scene["lines"] if "lines" in scene else scene["variants"][index]
                    self.assertTrue(lines, key)
                    if "item" in scene:
                        self.assertIn(scene["item"], bag)
                    if "inquiry" in scene:
                        self.assertIn(scene["inquiry"]["skill"], bag)
                        inquiries += 1
                    if "party" in scene:
                        party = scene["party"]
                        team = FORMATIONS[key]
                        self.assertEqual([COMPANIONS[actor]["ko"] for actor in team], list(party))
                    if "enemy" in scene:
                        self.assertTrue(party, key)
                        self.assertTrue(scene["tactics"], key)
                        teams.append(team)
                        battles += 1
                    if scene.get("disband"):
                        party = ()
                        team = []
                    bag.update(scene.get("grants", ()))
                self.assertFalse(party)
                self.assertEqual(teams, [[KIRAN, MAEL]] * 4 + [[KIRAN, YEOUL]] * 10)
                self.assertEqual((battles, inquiries), (14, 9))
                self.assertEqual(bag, set(self.book["items"]) | set(self.book["skills"]))

    def test_battle_size_matches_regular_encounters(self):
        from tools.build_saenyeok_fields import battle_stats
        sizes = {key: value["sizeClass"] for key, value in battle_stats().items()}
        self.assertEqual(sizes, {"stone-crab": "small", "reed-crawler": "small",
                                 "ridge-boar": "medium", "ash-fox": "medium", "beast": "medium"})

    def test_field_pack_links_every_stop_to_a_real_coordinate(self):
        from tools.build_saenyeok_fields import LANDMARKS, RIDGE, TERRACE, field
        maps = {key: field(key) for key in (TERRACE, RIDGE)}
        self.assertEqual(len(LANDMARKS), len(self.book["atlas"]["places"]))
        self.assertEqual(len(set(LANDMARKS)), len(LANDMARKS))
        for name, x, y in LANDMARKS:
            self.assertNotIn(maps[name]["tiles"]["rows"][y][x], ("b", "w"))
        for name, data in maps.items():
            gate, = data["connections"]
            reverse, = maps[gate["target"]]["connections"]
            self.assertEqual(reverse["target"], name)
            self.assertEqual(reverse["targetWaypointId"], gate["id"])
            self.assertGreater(len({v for row in data["terrain"]["elevations"] for v in row}), 1)
            self.assertGreater(len(data["tiles"]["objects"]), 1)


class StoryPathTests(TestCase):
    def test_trail_connects_west_gate_to_all_ridge_stops_without_scenery(self):
        from tools.build_saenyeok_fields import DIRT, RIDGE

        reached = self.assert_connected_path(RIDGE, DIRT, (0, 15))
        # 오픈월드 전용 동쪽 출구가 연장하는 마지막 육지 칸이다.
        self.assertIn((30, 15), reached)

    def test_terrace_links_east_gate_and_stops_around_the_spring(self):
        from tools.build_saenyeok_fields import STONE, TERRACE

        self.assert_connected_path(TERRACE, STONE, (31, 15))

    def assert_connected_path(self, map_id, surface, gate):
        from tools.build_saenyeok_fields import LANDMARKS, field

        tiles = field(map_id)["tiles"]
        trail = {(x, y) for y, row in enumerate(tiles["rows"])
                 for x, ground in enumerate(row) if ground == surface}
        pending = [gate]
        reached = set()
        while pending:
            x, y = pending.pop()
            if (x, y) in reached or (x, y) not in trail:
                continue
            reached.add((x, y))
            pending.extend([(x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)])

        self.assertEqual(trail, reached)
        stops = {(x, y) for key, x, y in LANDMARKS if key == map_id}
        self.assertTrue(stops <= reached)
        for item in tiles["objects"]:
            if item["kind"] == "decoration":
                pos = item["position"]
                self.assertNotIn((pos["column"], pos["row"]), trail)
        return reached
