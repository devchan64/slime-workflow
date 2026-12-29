"""장면 번호 판본을 유지하는 사건 이동의 등록부 변경 계산."""
import re

import yaml

from workflow.common.story_paths import GARAM_MANUSCRIPT

from .story_contract import EVENT_LEVEL, ordered_scene_ids
from .documents import UniqueDocumentLoader, calculate_content_hash, resolve_document_path
from .story_ontology import story_roots, STORY_REGISTER_PATH, ordered_story_records, read_story_scene_evidence


def plan_scene_membership_sources(design_document_root, membership_edit_request):
    required_request_fields = {'scene_id', 'revision', 'source_hash', 'event_id'}
    if not isinstance(membership_edit_request, dict) or set(membership_edit_request) != required_request_fields:
        raise ValueError('장면 소속 변경 필드 오류')
    moved_scene_identifier = membership_edit_request['scene_id']
    target_event_identifier = membership_edit_request['event_id']
    if not isinstance(target_event_identifier, str) or not re.fullmatch(r'CS-GARAM-EV[0-9]+', target_event_identifier):
        raise ValueError('대상 사건 ID 형식 오류')
    current_scene_evidence = read_story_scene_evidence(design_document_root, {'scene_id': moved_scene_identifier})
    if any(current_scene_evidence[key] != membership_edit_request[key] for key in ('revision', 'source_hash')):
        raise ValueError('조회한 등록부 또는 원고 판본이 변경되었습니다.')
    register_path = resolve_document_path(story_roots(design_document_root)[0], STORY_REGISTER_PATH)
    manuscript = resolve_document_path(story_roots(design_document_root)[1], GARAM_MANUSCRIPT)
    from .story_consistency import inspect_scene_membership_consistency
    existing_membership_report = inspect_scene_membership_consistency(design_document_root)
    if existing_membership_report['issues']:
        raise ValueError('소속 변경 전 등록부·원고 불일치를 먼저 확인하세요.')
    register_source_text = register_path.read_bytes().decode()
    register_document_record = yaml.load(register_source_text, Loader=UniqueDocumentLoader)
    register_entity_entries = ordered_story_records(register_document_record, manuscript)
    register_document_record['records'] = register_entity_entries
    register_entity_lookup = {row['classification_id']: row for row in register_entity_entries}
    moved_scene_record = register_entity_lookup[moved_scene_identifier]
    origin_event_identifier = moved_scene_record['parent_id']
    target_event_record = register_entity_lookup.get(target_event_identifier, {})
    if target_event_record.get('level') != EVENT_LEVEL or origin_event_identifier == target_event_identifier:
        raise ValueError('서로 다른 현행 사건을 지정하세요.')
    target_scene_entries = [row for row in register_entity_entries if row['parent_id'] == target_event_identifier]
    following_scene_entry = next((row for row in target_scene_entries
                                  if row['classification_id'] > moved_scene_identifier), None)
    original_scene_sequence = ordered_scene_ids(register_entity_entries)
    register_entity_entries.remove(moved_scene_record)
    target_insert_index = (register_entity_entries.index(following_scene_entry) if following_scene_entry else
                           register_entity_entries.index((target_scene_entries or [target_event_record])[-1]) + 1)
    register_entity_entries.insert(target_insert_index, moved_scene_record)
    if ordered_scene_ids(register_entity_entries) != original_scene_sequence:
        raise ValueError('이 이동에는 장면 번호 판본의 재편성이 필요합니다.')
    origin_source_text = resolve_document_path(manuscript, moved_scene_record['source']).read_bytes().decode()
    if (calculate_content_hash(origin_source_text.encode()) != current_scene_evidence['source_hash']
            or calculate_content_hash(register_source_text.encode()) != current_scene_evidence['revision']):
        raise ValueError('이동 계획 생성 중 원문 변경')
    moved_scene_record['parent_id'] = target_event_identifier
    for event in (origin_event_identifier, target_event_identifier):
        siblings = [row for row in register_entity_entries if row['parent_id'] == event]
        if not siblings:
            raise ValueError('사건의 마지막 장면을 이동할 수 없습니다.')
        for order, row in enumerate(siblings, 1):
            row['order'] = order
    revised = yaml.safe_dump(register_document_record, allow_unicode=True, sort_keys=False, width=120)
    return {STORY_REGISTER_PATH: (register_source_text, revised)}
