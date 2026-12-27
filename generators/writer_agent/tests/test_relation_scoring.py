from copy import deepcopy
import json
from pathlib import Path
import unittest

from generators.writer_agent.benchmarks.implicit_impact import matching_passage_indices
from generators.writer_agent.benchmarks.score_relations import summarize


class RelationScoringTests(unittest.TestCase):
    def test_unrelated_query_has_no_edges(self):
        self.assertEqual(matching_passage_indices([0, 1], ['N', 'A'], 'N'), [])

    def test_matching_edges_keep_the_search_ranking(self):
        self.assertEqual(matching_passage_indices([2, 1, 0], ['A', 'B', 'A'], 'A'), [2, 0])

    def test_abstentions_do_not_count_as_positive_predictions(self):
        path = Path(__file__).parents[1] / 'benchmarks/results/qwen-relations.json'
        result = json.loads(path.read_text())
        for row in result['passages']:
            row['label'] = 'N'
        summary = summarize(result)
        self.assertIsNone(summary['precision'])
        self.assertEqual(summary['recall'], 0)
        self.assertEqual(summary['correct_abstentions'], 5)

        mismatched = deepcopy(result)
        mismatched['passages'][0]['gold'] = 'N'
        with self.assertRaises(ValueError):
            summarize(mismatched)
