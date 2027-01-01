import unittest
from unittest.mock import patch

import story_simulation as sim


class SimulationTests(unittest.TestCase):
    def setUp(self):
        self.key = ("one", "battle")
        self.stats = dict(hp=40, attack=7, defense=1)
        self.source = {self.key: dict(opponents=[dict(ko="적", combatStats=self.stats)])}
        self.change = dict(scene="one", step="battle", enemy="적",
                           before=self.stats.copy(), after=dict(self.stats, attack=5))

    def test_candidate_is_isolated(self):
        result = sim.apply_candidate(self.source, [self.change])
        self.assertEqual(result[self.key]["opponents"][0]["combatStats"]["attack"], 5)
        self.assertEqual(self.stats["attack"], 7)

    def test_reject_conflicts_and_invalid_values(self):
        for change in (dict(before={}), dict(enemy="다른 적"), dict(after=dict(self.stats, hp=0))):
            with self.assertRaises(ValueError):
                sim.apply_candidate(self.source, [dict(self.change, **change)])
        with self.assertRaises(ValueError):
            sim.apply_candidate(self.source, [self.change, self.change])

    def test_incomplete_is_not_loss(self):
        limit = [dict(outcome="LIMIT")]
        self.assertIsNone(sim.summarize([limit])["winRate"])
        summary = sim.summarize([limit, [dict(outcome="WIN", turns=5, hp=4)],
                                 [dict(outcome="LOSE", turns=3, hp=0)]])
        self.assertEqual(summary, dict(wins=1, losses=1, limited=1, winRate=.5,
                                       threeLossEstimate=.125, meanTurns=4, medianWinHp=4))

    def test_route_stops_and_carries_only_hp(self):
        route = (self.key,) * 3
        with patch.object(sim, "fight", side_effect=[dict(outcome="WIN", hp=7),
                                                      dict(outcome="LOSE", hp=0)]) as fight:
            results = sim.trial({}, self.source, route, dict(hp=40), 8)
            self.assertEqual(len(results), 2)
            self.assertEqual(fight.call_args.args[-2:], (dict(hp=7), 108))

    def test_unexpected_write_rejected(self):
        with self.assertRaises(RuntimeError):
            sim.BattleCapture().execute("UPDATE game.players", [])

    def test_battle_uses_each_step_of_the_same_scene(self):
        # 서버가 전투 기록과 동행자를 구분할 때 쓰는 장면 내 단계까지 전달한다.
        profile = dict(position=dict(column=1, row=1))
        encounter = dict(mapId="field", encounterPosition=dict(column=4, row=7))
        with patch.object(sim.story, "begin_battle", side_effect=StopIteration) as start:
            for step_id in ("guard", "battle"):
                with self.assertRaises(StopIteration):
                    sim.fight({"field": {}}, ("one", step_id), encounter, profile, 1)
                scene, replay = start.call_args.args[3:5]
                self.assertEqual((scene, replay.step_id), ("one", step_id))
                self.assertEqual(replay.current_request_id, "test")
                self.assertEqual(start.call_args.args[1]["data"]["position"], encounter["encounterPosition"])
        self.assertEqual(profile["position"], dict(column=1, row=1))

    def test_route_report_uses_the_battle_position_and_step_companions(self):
        position = dict(column=4, row=7)
        encounter = dict(mapId="field", encounterPosition=position)
        field = dict(name="field")
        with (patch.object(sim.story_playback, "release", return_value=({}, {})),
              patch.object(sim, "encounters", return_value={self.key: encounter}),
              patch.object(sim, "loaded_fields", return_value={"field": field}),
              patch.object(sim, "profiles", return_value=[]),
              patch.object(sim, "compare", return_value={}),
              patch.object(sim.story, "story_battlefield", return_value=dict(id="arena")) as board,
              patch.object(sim.party, "party_summary", return_value=[]) as companions):
            report = sim.simulate_routes([(self.key,)], [100], 0, 1, [], False)
        board.assert_called_once_with(field, encounter, position, scene_id="one")
        companions.assert_called_once_with(*self.key)
        self.assertEqual(report["stages"][0]["arena"], "arena")

    def test_same_map_cannot_share_boards_across_scenes_or_positions(self):
        encounter = dict(mapId="field")
        first = dict(column=4, row=7)
        second = dict(column=5, row=7)
        key = sim.board_key("one", encounter, first)
        self.assertNotEqual(key, sim.board_key("two", encounter, first))
        self.assertNotEqual(key, sim.board_key("one", encounter, second))

    def test_stage_roles_only_count_completed_visits(self):
        guard = dict(companion="raon", action="GUARD", leader=False, turn=1)
        ally = dict(guard, action="SKILL", effect="rally_guard")
        support = dict(ally, leader=True, turn=2)
        attack = dict(companion="mire", action="ATTACK", turn=3)
        events = [guard, ally, dict(interceptor="raon", intended="hero"), support, support, attack]
        complete = dict(outcome="WIN", knockedOut=1, companionEvents=events)
        routes = [[complete], [complete, complete], [complete, dict(outcome="LIMIT")]]
        stage = sim.summarize_stage_roles(routes, 1)
        self.assertEqual((stage["reached"], stage["completed"], stage["knockedOut"]), (2, 1, 1))
        self.assertEqual(stage["firstLeaderSupport"], dict(occurred=1, byTurn2=1, meanTurn=2))
        self.assertEqual(stage["firstMireAttack"], dict(occurred=1, byTurn2=0, meanTurn=3))
        self.assertIsNone(sim.summarize_stage_roles(routes, 2)["firstMireAttack"]["meanTurn"])
