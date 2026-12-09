"""등록부·분류 색인·원고·분량 산정의 현행 장면 관계를 대조한다."""
from collections import defaultdict
from pathlib import Path
import re

from .documents import read_yaml_document, resolve_document_path
from .story_ontology import STORY_REGISTER_PATH, read_story_scene_graph

INDEX_SCENE_ROW = re.compile(
    r'^\| (MS-SC\d+) \| (MS-EV\d+) \| (\d+) \| \[[^\]]+\]\(([^)]+)\) \|$', re.MULTILINE)
MANUSCRIPT_ENTITY_HEADING = re.compile(r'^(##|###) (MS-(?:EV|SC)\d+)\b', re.MULTILINE)


def inspect_scene_membership_consistency(design_document_root):
    current_story_graph = read_story_scene_graph(design_document_root)
    story_register_directory = Path(STORY_REGISTER_PATH).parent
    story_document_root = design_document_root / story_register_directory
    scene_index_text = resolve_document_path(story_document_root, 'classification-index.md').read_text()
    pacing_estimate_record = read_yaml_document(resolve_document_path(story_document_root, 'pacing-estimates.yaml'))
    indexed_scene_relations = defaultdict(list)
    for scene_identifier, event_identifier, scene_order, source_path in INDEX_SCENE_ROW.findall(scene_index_text):
        indexed_scene_relations[scene_identifier].append((event_identifier, int(scene_order), source_path))
    estimated_scene_relations = defaultdict(list)
    for pacing_scene_record in pacing_estimate_record['scenes']:
        estimated_scene_relations[pacing_scene_record['scene_id']].append(
            (pacing_scene_record['event_id'], pacing_scene_record['source']))
    manuscript_scene_relations = defaultdict(list)
    manuscript_source_paths = {entry['source'] for entry in current_story_graph['scenes'].values()}
    for manuscript_source_path in sorted(manuscript_source_paths):
        current_event_identifier = None
        manuscript_source_text = resolve_document_path(design_document_root, manuscript_source_path).read_text()
        for heading_level_value, heading_entity_identifier in MANUSCRIPT_ENTITY_HEADING.findall(manuscript_source_text):
            if heading_level_value == '##' and heading_entity_identifier.startswith('MS-EV'):
                current_event_identifier = heading_entity_identifier
            elif heading_level_value == '###' and heading_entity_identifier.startswith('MS-SC'):
                manuscript_scene_relations[heading_entity_identifier].append((current_event_identifier, manuscript_source_path))
    validation_issue_records = []
    for scene_identifier, scene_record in current_story_graph['scenes'].items():
        scene_relative_source = Path(scene_record['source']).relative_to(story_register_directory).as_posix()
        for evidence_source_name, expected_relation_value, observed_relation_values in (
            ('classification-index.md', (scene_record['event'], scene_record['order'], scene_relative_source), indexed_scene_relations),
            ('pacing-estimates.yaml', (scene_record['event'], scene_relative_source), estimated_scene_relations),
            ('manuscript', (scene_record['event'], scene_record['source']), manuscript_scene_relations),
        ):
            actual_relation_values = observed_relation_values.pop(scene_identifier, [])
            if actual_relation_values != [expected_relation_value]:
                validation_issue_records.append({'scene_id': scene_identifier, 'source': evidence_source_name,
                                                 'expected': expected_relation_value, 'observed': actual_relation_values})
    for evidence_source_name, remaining_relation_values in (
        ('classification-index.md', indexed_scene_relations), ('pacing-estimates.yaml', estimated_scene_relations),
        ('manuscript', manuscript_scene_relations),
    ):
        for unexpected_scene_identifier, actual_relation_values in remaining_relation_values.items():
            validation_issue_records.append({'scene_id': unexpected_scene_identifier, 'source': evidence_source_name,
                                             'expected': None, 'observed': actual_relation_values})
    return {'revision': current_story_graph['revision'], 'scenes_checked': len(current_story_graph['scenes']),
            'issues': validation_issue_records}
