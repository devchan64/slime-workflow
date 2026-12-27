"""장면 등록부의 RDF 투영과 장면 단위 SHACL 검증."""
from .story_contract import (
    CHAPTER_LEVEL,
    EVENT_LEVEL,
    PART_LEVEL,
    SCENE_LEVEL,
    STORY_LEVEL,
)
from pathlib import Path
from urllib.parse import quote

from pyshacl import validate
from rdflib import Graph, Literal, Namespace, RDF, URIRef
from rdflib.namespace import SH

STORY_GRAPH_VOCABULARY = Namespace('urn:slime:story:')
STORY_REGISTER_TYPES = {SCENE_LEVEL: 'Scene', EVENT_LEVEL: 'Event', CHAPTER_LEVEL: 'Chapter',
                        PART_LEVEL: 'Part', STORY_LEVEL: 'Story'}
STORY_SHAPES_PATH = Path(__file__).with_name('story_shapes.ttl')


def project_story_register(register_document_entries):
    story_data_graph = Graph()
    for current_register_entry in register_document_entries:
        current_subject_node = STORY_GRAPH_VOCABULARY[current_register_entry['classification_id']]
        current_subject_type = STORY_REGISTER_TYPES[current_register_entry['level']]
        story_data_graph.add((current_subject_node, RDF.type, STORY_GRAPH_VOCABULARY[current_subject_type]))
        if current_register_entry['parent_id']:
            story_data_graph.add((current_subject_node, STORY_GRAPH_VOCABULARY.parent,
                                  STORY_GRAPH_VOCABULARY[current_register_entry['parent_id']]))
        story_data_graph.add((current_subject_node, STORY_GRAPH_VOCABULARY.order, Literal(current_register_entry['order'])))
        story_data_graph.add((current_subject_node, STORY_GRAPH_VOCABULARY.source,
                              URIRef('urn:slime:character-story-document:' + quote(current_register_entry['source']))))
    return story_data_graph


def validate_story_graph(story_data_graph, story_shapes_graph, focus_scene_identifiers=None):
    """focus 인자는 변경된 장면의 속성만 검사할 때 사용한다."""
    validation_focus_nodes = None
    if focus_scene_identifiers is not None:
        if not focus_scene_identifiers:
            raise ValueError('부분 검증에는 장면 ID가 필요합니다.')
        validation_focus_nodes = [STORY_GRAPH_VOCABULARY[item] for item in focus_scene_identifiers]
        for current_focus_node in validation_focus_nodes:
            if (current_focus_node, RDF.type, STORY_GRAPH_VOCABULARY.Scene) not in story_data_graph:
                raise ValueError('부분 검증 대상이 현행 장면이 아닙니다.')
    validation_success_flag, validation_report_graph, _ = validate(
        story_data_graph, shacl_graph=story_shapes_graph, focus_nodes=validation_focus_nodes)
    validation_error_rows = []
    for current_report_node in validation_report_graph.subjects(RDF.type, SH.ValidationResult):
        validation_error_rows.append(tuple(str(validation_report_graph.value(current_report_node, predicate))
                                           for predicate in (SH.focusNode, SH.resultPath, SH.sourceConstraintComponent)))
    return bool(validation_success_flag), sorted(validation_error_rows)
