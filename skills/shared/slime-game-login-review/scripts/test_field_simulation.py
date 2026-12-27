from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import field_simulation as sim


class FieldSimulationTests(TestCase):
    def setUp(self):
        self.entry = dict(sizeClass="small", enemyCount=2, minEnemyCount=1, maxEnemyCount=2)
        self.index = {"sample": ("들판", {"pack": (self.entry, {})}, ["board"])}
        self.args = SimpleNamespace(map=["들판"], arena=None, encounter=None,
                                    count=None, sweep=False, party=None, seed=0, runs=10)
        self.board = dict(columns=6, rows=3, blocked=[],
                          allySpawns=[dict(column=0, row=y) for y in range(3)],
                          enemySpawns=[dict(column=5, row=y) for y in range(3)])

    def simulate(self):
        def fake_fight(field, monster, board, team, count, seed):
            return dict(seed=seed, enemies=count, outcome="WIN", rounds=2, hpLoss=3, apSpent=7)

        with patch.object(sim.combat, "arena", return_value=self.board), patch.object(sim, "fight", fake_fight):
            return list(sim.experiments(self.args, {"sample": dict(spawnVersion=4, encounterCatalogVersion=2)}, self.index))

    def test_compare_fixed_counts_including_outside_ledger(self):
        self.args.count = [1, 3]
        self.args.party = ["hero", "hero,novice"]
        rows = self.simulate()
        self.assertEqual([r["counts"] for r in rows], [{1: 10}, {3: 10}] * 2)
        self.assertEqual(self.entry["maxEnemyCount"], 2)
        self.assertEqual([r["outsideLedger"] for r in rows], [False, True] * 2)

    def test_sweep_uses_each_encounter_range(self):
        self.args.sweep = True
        self.index["sample"][1]["single"] = (dict(sizeClass="small", enemyCount=1), {})
        rows = self.simulate()
        self.assertEqual([r["fixedCount"] for r in rows], [1, 2, 1])
        self.assertTrue(all(r["runs"] == 10 and r["spawnVersion"] == 4 for r in rows))

    def test_ledger_draws_match_across_parties(self):
        self.args.party = ["hero", "hero,3/2"]
        first, second = self.simulate()
        self.assertEqual(first["trials"], second["trials"])
        self.assertEqual(set(first["counts"]), {1, 2})

    def test_reject_unavailable_combinations(self):
        for option, values in [("map", ["none"]), ("arena", ["wrong"]), ("encounter", ["wrong"]),
                               ("count", [4]), ("party", ["novice"]), ("party", ["hero,unknown"]),
                               ("party", ["hero,3/2,3/2,3/2,3/2"])]:
            with self.subTest(option=option), patch.object(self.args, option, values), self.assertRaises(ValueError):
                self.simulate()

    def test_fresh_party_copies(self):
        first, loans = sim.party_members("hero,novice,3/2,4/3")
        self.assertEqual(len(loans), 3)
        first["hp"] = 0
        loans[0][0]["snapshot"]["hp"] = 0
        other, party = sim.party_members("hero,novice")
        self.assertEqual((other["hp"], party[0][0]["snapshot"]["hp"]), (15, 10))
