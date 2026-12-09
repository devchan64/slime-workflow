"""전체 검증과 장면 소속 변경의 부분 검증에서 같은 위반을 찾는지 검사한다."""
import unittest

from rdflib import Graph

from generators.writer_agent.story_validation import (
    STORY_GRAPH_VOCABULARY, STORY_SHAPES_PATH, project_story_register, validate_story_graph,
)


class StoryValidationContracts(unittest.TestCase):
    def test_changed_scene_parent_reports(self):
        story_register_entries = [
            dict(classification_id='event1', level='event', parent_id=None, order=1, source='scene.md'),
            dict(classification_id='event2', level='event', parent_id=None, order=2, source='scene.md'),
            dict(classification_id='scene1', level='scene', parent_id='event1', order=1, source='scene.md'),
        ]
        story_data_graph = project_story_register(story_register_entries)
        story_shapes_graph = Graph().parse(STORY_SHAPES_PATH)
        story_graph_terms = STORY_GRAPH_VOCABULARY
        for changed_parent_ids, expected_validity_flag in [
            (['event1'], True), ([], False), (['unknown'], False),
            (['scene1'], False), (['event1', 'event2'], False), (['event2'], True),
        ]:
            with self.subTest(parents=changed_parent_ids):
                story_data_graph.remove((story_graph_terms.scene1, story_graph_terms.parent, None))
                for changed_parent_id in changed_parent_ids:
                    story_data_graph.add((story_graph_terms.scene1, story_graph_terms.parent,
                                          story_graph_terms[changed_parent_id]))
                full_validation_result = validate_story_graph(story_data_graph, story_shapes_graph)
                self.assertEqual(full_validation_result[0], expected_validity_flag)
                self.assertEqual(full_validation_result, validate_story_graph(
                    story_data_graph, story_shapes_graph, ['scene1']))
