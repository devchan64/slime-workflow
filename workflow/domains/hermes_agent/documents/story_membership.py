"""장면 번호 판본을 유지하는 사건 이동의 등록부·원고·색인 변경 계산."""
from pathlib import Path
import re

import yaml

from .documents import UniqueDocumentLoader, calculate_content_hash, resolve_document_path
from .story_ontology import STORY_REGISTER_PATH, read_story_scene_evidence


def plan_scene_membership_sources(design_document_root, membership_edit_request):
    required_request_fields = {'scene_id', 'revision', 'source_hash', 'event_id'}
    if not isinstance(membership_edit_request, dict) or set(membership_edit_request) != required_request_fields:
        raise ValueError('장면 소속 변경 필드 오류')
    moved_scene_identifier = membership_edit_request['scene_id']
    target_event_identifier = membership_edit_request['event_id']
    if not isinstance(target_event_identifier, str) or not re.fullmatch(r'MS-EV[0-9]+', target_event_identifier):
        raise ValueError('대상 사건 ID 형식 오류')
    current_scene_evidence = read_story_scene_evidence(design_document_root, {'scene_id': moved_scene_identifier})
    if any(current_scene_evidence[key] != membership_edit_request[key] for key in ('revision', 'source_hash')):
        raise ValueError('조회한 등록부 또는 원고 판본이 변경되었습니다.')
    story_relative_directory = Path(STORY_REGISTER_PATH).parent
    story_document_directory = design_document_root / story_relative_directory
    original_source_texts = {}

    def load_original_source(source_relative_path):
        full_relative_path = (story_relative_directory / source_relative_path).as_posix()
        if full_relative_path not in original_source_texts:
            original_source_texts[full_relative_path] = resolve_document_path(
                story_document_directory, source_relative_path).read_bytes().decode()
        return full_relative_path, original_source_texts[full_relative_path]

    from .story_consistency import inspect_scene_membership_consistency
    existing_membership_report = inspect_scene_membership_consistency(design_document_root)
    if existing_membership_report['issues']:
        raise ValueError('소속 변경 전 등록부·색인·분량·원고 불일치를 먼저 확인하세요.')
    _, register_source_text = load_original_source('classification.yaml')
    register_document_record = yaml.load(register_source_text, Loader=UniqueDocumentLoader)
    register_entity_entries = register_document_record['records']
    register_entity_lookup = {row['classification_id']: row for row in register_entity_entries}
    moved_scene_record = register_entity_lookup[moved_scene_identifier]
    origin_event_identifier = moved_scene_record['parent_id']
    target_event_record = register_entity_lookup.get(target_event_identifier, {})
    if target_event_record.get('level') != 'event' or origin_event_identifier == target_event_identifier:
        raise ValueError('서로 다른 현행 사건을 지정하세요.')
    target_scene_entries = [row for row in register_entity_entries if row['parent_id'] == target_event_identifier]
    following_scene_entry = next((row for row in target_scene_entries
                                  if row['classification_id'] > moved_scene_identifier), None)
    original_scene_sequence = [row['classification_id'] for row in register_entity_entries if row['level'] == 'scene']
    register_entity_entries.remove(moved_scene_record)
    target_insert_index = (register_entity_entries.index(following_scene_entry) if following_scene_entry else
                           register_entity_entries.index((target_scene_entries or [target_event_record])[-1]) + 1)
    register_entity_entries.insert(target_insert_index, moved_scene_record)
    if [row['classification_id'] for row in register_entity_entries if row['level'] == 'scene'] != original_scene_sequence:
        raise ValueError('이 이동에는 장면 번호 판본의 재편성이 필요합니다.')
    origin_source_path, origin_source_text = load_original_source(moved_scene_record['source'])
    target_source_path, target_source_text = load_original_source(target_event_record['source'])
    if (calculate_content_hash(origin_source_text.encode()) != current_scene_evidence['source_hash']
            or calculate_content_hash(register_source_text.encode()) != current_scene_evidence['revision']):
        raise ValueError('이동 계획 생성 중 원문 변경')
    moved_section_text = current_scene_evidence['text']
    revised_origin_source = origin_source_text[:current_scene_evidence['start']] + origin_source_text[current_scene_evidence['end']:]
    if origin_source_path == target_source_path:
        target_source_text = revised_origin_source
    target_event_heading = re.search(r'^## ' + target_event_identifier + r'\b[^\n]*\n', target_source_text, re.M)
    if not target_event_heading:
        raise ValueError('대상 원고에 사건 표제가 없습니다.')
    following_event_heading = re.search(r'^#{1,2} ', target_source_text[target_event_heading.end():], re.M)
    insertion_text_offset = (target_event_heading.end() + following_event_heading.start()
                             if following_event_heading else len(target_source_text))
    if following_scene_entry:
        following_scene_heading = re.search(r'^### ' + following_scene_entry['classification_id'] + r'\b',
                                            target_source_text[target_event_heading.end():insertion_text_offset], re.M)
        if not following_scene_heading:
            raise ValueError('등록부와 대상 원고의 장면 배치가 다릅니다.')
        insertion_text_offset = target_event_heading.end() + following_scene_heading.start()
    revised_target_source = (target_source_text[:insertion_text_offset] + moved_section_text
                             + target_source_text[insertion_text_offset:])
    moved_scene_record.update(parent_id=target_event_identifier, source=target_event_record['source'])
    for event_identifier in (origin_event_identifier, target_event_identifier):
        sibling_scene_entries = (row for row in register_entity_entries if row['parent_id'] == event_identifier)
        for sibling_scene_order, sibling_scene_entry in enumerate(sibling_scene_entries, 1):
            sibling_scene_entry['order'] = sibling_scene_order
    index_source_path, index_source_text = load_original_source('classification-index.md')
    index_prefix_text, index_separator_text, index_rows_text = index_source_text.partition('|---|---|---:|---|\n')
    if not index_separator_text or len(index_rows_text.splitlines()) != len(register_entity_entries):
        raise ValueError('분류 색인의 행 구조를 확인하세요.')
    revised_index_rows = [f"| {row['classification_id']} | {row['parent_id'] or '—'} | {row['order']} | [{row['source']}]({row['source']}) |\n"
                          for row in register_entity_entries]
    revised_source_texts = {
        STORY_REGISTER_PATH: yaml.safe_dump(register_document_record, allow_unicode=True, sort_keys=False),
        index_source_path: index_prefix_text + index_separator_text + ''.join(revised_index_rows),
        origin_source_path: revised_origin_source,
        target_source_path: revised_target_source,
    }
    pacing_source_path, pacing_source_text = load_original_source('pacing-estimates.yaml')
    pacing_estimate_record = yaml.load(pacing_source_text, Loader=UniqueDocumentLoader)
    scene_estimate_entries = pacing_estimate_record['scenes']
    moved_estimate_entries = [row for row in scene_estimate_entries if row['scene_id'] == moved_scene_identifier]
    if len(moved_estimate_entries) != 1 or moved_estimate_entries[0]['event_id'] != origin_event_identifier:
        raise ValueError('분량 자료의 장면 소속과 등록부가 다릅니다.')
    moved_estimate_record = moved_estimate_entries[0]
    target_chapter_identifier = target_event_record['parent_id']
    target_part_identifier = register_entity_lookup[target_chapter_identifier]['parent_id']
    for aggregate_level_name, new_parent_identifier in (
            ('event', target_event_identifier), ('chapter', target_chapter_identifier), ('part', target_part_identifier)):
        parent_field_name = aggregate_level_name + '_id'
        old_parent_identifier = moved_estimate_record[parent_field_name]
        if old_parent_identifier == new_parent_identifier:
            continue
        moved_estimate_record[parent_field_name] = new_parent_identifier
        aggregate_entry_lookup = {row['id']: row for row in pacing_estimate_record['aggregates'][aggregate_level_name]}
        for affected_parent_identifier in (old_parent_identifier, new_parent_identifier):
            affected_scene_rows = [row for row in scene_estimate_entries if row[parent_field_name] == affected_parent_identifier]
            current_aggregate_row = aggregate_entry_lookup[affected_parent_identifier]
            current_aggregate_row['scene_count'] = len(affected_scene_rows)
            current_aggregate_row['minutes'] = [round(sum(row['total_minutes'][i] for row in affected_scene_rows), 3)
                                                for i in range(3)]
    moved_estimate_record['source'] = moved_scene_record['source']
    for changed_source_path, revised_source_text in revised_source_texts.items():
        estimate_source_key = Path(changed_source_path).relative_to(story_relative_directory).as_posix()
        if estimate_source_key in pacing_estimate_record['source_sha256']:
            pacing_estimate_record['source_sha256'][estimate_source_key] = calculate_content_hash(revised_source_text.encode())
    revised_source_texts[pacing_source_path] = yaml.safe_dump(pacing_estimate_record, allow_unicode=True, sort_keys=False, width=120)

    episode_scene_column = re.compile(r'^(\| (MS-EV[0-9]+)\b[^|]*\| )((?:MS-SC[0-9]+)(?:·MS-SC[0-9]+)*)( \|)', re.M)
    def replace_episode_membership(current_episode_match):
        event_identifier = current_episode_match[2]
        if event_identifier not in (origin_event_identifier, target_event_identifier):
            return current_episode_match[0]
        member_scene_ids = [row['classification_id'] for row in register_entity_entries if row['parent_id'] == event_identifier]
        return current_episode_match[1] + '·'.join(member_scene_ids) + current_episode_match[4]

    for episode_document_path in sorted((story_document_directory / 'episodes').glob('*.md')):
        episode_source_path, episode_source_text = load_original_source(episode_document_path.relative_to(story_document_directory).as_posix())
        revised_source_texts[episode_source_path] = episode_scene_column.sub(replace_episode_membership, episode_source_text)
    return {path: (original_source_texts[path], after) for path, after in revised_source_texts.items()
            if original_source_texts[path] != after}
