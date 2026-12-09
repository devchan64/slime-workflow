"""현행 등록부와 원고에서 판본이 있는 장면 근거를 구성한다."""
from hashlib import sha256
from pathlib import Path
import re

from .documents import UniqueDocumentLoader, resolve_document_path
import yaml


STORY_REGISTER_PATH = 'world/main-story/classification.yaml'
STORY_HEADING_PATTERN = re.compile(r'^(#{1,3})[ \t]+([^\r\n]+)', re.MULTILINE)


def index_manuscript_sections(manuscript_source_text):
    manuscript_heading_matches = list(STORY_HEADING_PATTERN.finditer(manuscript_source_text))
    manuscript_scene_ranges = {}
    for heading_position_index, current_heading_match in enumerate(manuscript_heading_matches):
        current_scene_identifier = current_heading_match[2].split()[0]
        if current_heading_match[1] != '###' or not re.fullmatch(r'MS-SC[0-9]{4}', current_scene_identifier):
            continue
        if current_scene_identifier in manuscript_scene_ranges:
            raise ValueError(f'중복 장면 표제: {current_scene_identifier}')
        next_heading_index = heading_position_index + 1
        section_end_offset = (manuscript_heading_matches[next_heading_index].start()
                              if next_heading_index < len(manuscript_heading_matches)
                              else len(manuscript_source_text))
        manuscript_scene_ranges[current_scene_identifier] = (current_heading_match.start(), section_end_offset)
    return manuscript_scene_ranges


def read_story_scene_graph(design_document_root):
    story_register_path = resolve_document_path(design_document_root, STORY_REGISTER_PATH)
    story_register_bytes = story_register_path.read_bytes()
    story_register_record = yaml.load(story_register_bytes, Loader=UniqueDocumentLoader)
    story_register_entries = story_register_record['records']
    story_entry_lookup = {entry['classification_id']: entry for entry in story_register_entries}
    if len(story_entry_lookup) != len(story_register_entries):
        raise ValueError('등록부 분류 ID 중복')
    manuscript_section_cache = {}
    story_scene_records = {}
    for current_scene_entry in story_register_entries:
        if current_scene_entry['level'] != 'scene':
            continue
        current_scene_identifier = current_scene_entry['classification_id']
        parent_event_identifier = current_scene_entry['parent_id']
        if story_entry_lookup.get(parent_event_identifier, {}).get('level') != 'event':
            raise ValueError(f'장면의 상위 사건 오류: {current_scene_identifier}')
        manuscript_source_path = resolve_document_path(story_register_path.parent, current_scene_entry['source'])
        if manuscript_source_path not in manuscript_section_cache:
            manuscript_source_bytes = manuscript_source_path.read_bytes()
            manuscript_section_cache[manuscript_source_path] = (
                sha256(manuscript_source_bytes).hexdigest(),
                index_manuscript_sections(manuscript_source_bytes.decode('utf-8')),
            )
        manuscript_content_hash, manuscript_scene_ranges = manuscript_section_cache[manuscript_source_path]
        if current_scene_identifier not in manuscript_scene_ranges:
            raise ValueError(f'원고에서 장면을 찾을 수 없습니다: {current_scene_identifier}')
        section_start_offset, section_end_offset = manuscript_scene_ranges[current_scene_identifier]
        story_scene_records[current_scene_identifier] = {
            'event': parent_event_identifier, 'order': current_scene_entry['order'],
            'title': current_scene_entry['title'], 'source': manuscript_source_path.relative_to(design_document_root).as_posix(),
            'source_hash': manuscript_content_hash, 'start': section_start_offset, 'end': section_end_offset,
        }
    if len(story_scene_records) != story_register_record['scene_count']:
        raise ValueError('등록부 장면 수 불일치')
    return {'register': STORY_REGISTER_PATH, 'revision': sha256(story_register_bytes).hexdigest(), 'scenes': story_scene_records}


def read_story_scene_evidence(design_document_root, scene_lookup_request):
    """등록부 판본과 같은 원고 바이트에서 장면 원문을 반환한다."""
    if not isinstance(scene_lookup_request, dict) or set(scene_lookup_request) != {'scene_id'}:
        raise ValueError('장면 ID 한 개가 필요합니다.')
    requested_scene_identifier = scene_lookup_request['scene_id']
    if not isinstance(requested_scene_identifier, str) or not re.fullmatch(r'MS-SC[0-9]{4}', requested_scene_identifier):
        raise ValueError('장면 ID 형식 오류')
    current_story_graph = read_story_scene_graph(design_document_root)
    selected_scene_record = current_story_graph['scenes'].get(requested_scene_identifier)
    if selected_scene_record is None:
        raise ValueError('현행 등록부에 없는 장면입니다.')
    manuscript_source_bytes = resolve_document_path(design_document_root, selected_scene_record['source']).read_bytes()
    current_register_bytes = resolve_document_path(design_document_root, STORY_REGISTER_PATH).read_bytes()
    if (sha256(manuscript_source_bytes).hexdigest() != selected_scene_record['source_hash']
            or sha256(current_register_bytes).hexdigest() != current_story_graph['revision']):
        raise ValueError('조회 중 원문이 변경되었습니다. 다시 조회하세요.')
    scene_source_text = manuscript_source_bytes.decode()[selected_scene_record['start']:selected_scene_record['end']]
    return {'scene_id': requested_scene_identifier, 'register': STORY_REGISTER_PATH,
            'revision': current_story_graph['revision'], **selected_scene_record, 'text': scene_source_text}
