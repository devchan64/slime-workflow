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
