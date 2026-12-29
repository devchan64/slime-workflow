"""현행 등록부와 원고에서 판본이 있는 장면 근거를 구성한다."""
from .document_fields import (
    DOCUMENT_ROOT_FIELD,
    MARKDOWN_SUFFIX,
    STORY_DOCUMENT_ROOT_FIELD,
)
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
import re

from .story_contract import ACTIVE_REGISTER_STATUS, REGISTER_LEVELS, SCENE_LEVEL, ordered_scene_ids
from .documents import STORY_REGISTER_PATH, UniqueDocumentLoader, resolve_document_path
import yaml

from workflow.common.story_episode import renamed_scene_title
from workflow.common.story_paths import GARAM_MANUSCRIPT


STORY_HEADING_PATTERN = re.compile(r'^(#{1,3})[ \t]+([^\r\n]+)', re.MULTILINE)


def index_manuscript_sections(manuscript_source_text):
    manuscript_heading_matches = list(STORY_HEADING_PATTERN.finditer(manuscript_source_text))
    if manuscript_heading_matches and manuscript_heading_matches[0][1] == '#':
        first = manuscript_heading_matches[0]
        scene = re.match(r'(CS-GARAM-SC[0-9]{4})\b', first[2])
        if scene:
            if first.start() or any(h[1] == '#' or re.match(r'CS-GARAM-SC[0-9]{4}\b', h[2])
                                    for h in manuscript_heading_matches[1:]):
                raise ValueError('독립 장면 원고의 표제 오류')
            return {scene[1]: (0, len(manuscript_source_text))}
    raise ValueError('독립 장면 원고의 첫 표제가 없습니다.')


def ordered_story_records(register, root):
    if (not isinstance(register, dict) or set(register) != {'schema_version', 'status', 'records'}
            or register['schema_version'] != 6 or register['status'] != ACTIVE_REGISTER_STATUS
            or not isinstance(register['records'], list)):
        raise ValueError('현행 캐릭터 스토리 등록부 형식 오류')
    levels = REGISTER_LEVELS
    formats = ('CS-GARAM', 'CS-GARAM-PT[0-9]{2}', 'CS-GARAM-CH[0-9]{3}', 'CS-GARAM-EV[0-9]{3}', 'CS-GARAM-SC[0-9]{4}')
    fields = {'classification_id', 'level', 'parent_id', 'order', 'title', 'source'}
    children = defaultdict(list)
    identifiers = set()
    for row in register['records']:
        if (not isinstance(row, dict) or set(row) != fields or row['level'] not in levels
                or not all(isinstance(row[k], str) and row[k].strip() for k in fields - {'parent_id', 'order'})
                or type(row['order']) is not int):
            raise ValueError('등록부 분류 항목 오류')
        depth = levels.index(row['level'])
        identifier = row['classification_id']
        parent = row['parent_id']
        if not re.fullmatch(formats[depth], identifier) or identifier in identifiers:
            raise ValueError(f'등록부 분류 ID 중복 또는 형식 오류 {identifier}')
        if parent is not None and not isinstance(parent, str):
            raise ValueError(f'등록부 상위 분류 오류 {identifier}')
        children[parent].append(row)
        identifiers.add(identifier)
        source = row['source']
        path = resolve_document_path(root, source)
        if (not path.is_file() or path.suffix != MARKDOWN_SUFFIX or path.relative_to(root).as_posix() != source
                or any(part in {'history', 'reviews', 'episode-reviews'} for part in path.relative_to(root).parts)):
            raise ValueError(f'등록부 원본 경로 오류 {source}')
        if row['level'] == SCENE_LEVEL and source != f'scenes/{identifier}.md':
            raise ValueError(f'독립 원고 경로 오류 {identifier}')

    def walk(parent, depth):
        rows = sorted(children[parent], key=lambda item: item['order'])
        if not rows:
            raise ValueError(f'하위 분류 누락 {parent}')
        for order, row in enumerate(rows, 1):
            if row['level'] != levels[depth] or row['order'] != order:
                raise ValueError(f'등록부 계층 또는 순서 오류 {parent}')
            yield row
            if row['level'] != SCENE_LEVEL:
                yield from walk(row['classification_id'], depth + 1)

    records = list(walk(None, 0))
    if len(records) != len(identifiers):
        raise ValueError('상위 분류에 연결되지 않은 항목')
    scenes = ordered_scene_ids(records)
    if scenes != [f'CS-GARAM-SC{number:04}' for number in range(1, len(scenes) + 1)]:
        raise ValueError('등록부 장면 순서 또는 저장 번호 오류')
    return records


def story_roots(workspace):
    """기존 단일 문서 루트와 등록부·원고 분리 설정을 모두 지원한다."""
    if isinstance(workspace, dict):
        return Path(workspace[DOCUMENT_ROOT_FIELD]), Path(workspace.get(STORY_DOCUMENT_ROOT_FIELD, workspace[DOCUMENT_ROOT_FIELD]))
    return workspace, workspace


def read_story_scene_graph(design_document_root):
    design_document_root, manuscript_root = story_roots(design_document_root)
    story_directory = resolve_document_path(manuscript_root, GARAM_MANUSCRIPT)
    story_register_path = resolve_document_path(design_document_root, STORY_REGISTER_PATH)
    story_register_bytes = story_register_path.read_bytes()
    story_register_record = yaml.load(story_register_bytes, Loader=UniqueDocumentLoader)
    story_scene_records = {}
    for row in ordered_story_records(story_register_record, story_directory):
        if row['level'] != SCENE_LEVEL:
            continue
        identifier = row['classification_id']
        path = resolve_document_path(story_directory, row['source'])
        raw = path.read_bytes()
        text = raw.decode('utf-8')
        title = row['title']
        heading = text.partition('\n')[0].rstrip('\r')
        expected = f"# {identifier} {title}"
        # 참조본의 옛 이름은 에피소드 검수와 동일한 채택 대조표로만 변환한다.
        if heading != expected:
            title = renamed_scene_title(story_directory, row['source'], expected, heading, {identifier: title})
        start, end = index_manuscript_sections(text)[identifier]
        story_scene_records[identifier] = {
            'event': row['parent_id'], 'order': row['order'], 'title': title,
            'source': path.relative_to(manuscript_root).as_posix(),
            'source_hash': sha256(raw).hexdigest(), 'start': start, 'end': end,
        }
    return {'register': STORY_REGISTER_PATH, 'revision': sha256(story_register_bytes).hexdigest(), 'scenes': story_scene_records}


def read_story_scene_evidence(design_document_root, scene_lookup_request):
    """등록부 판본과 같은 원고 바이트에서 장면 원문을 반환한다."""
    if not isinstance(scene_lookup_request, dict) or set(scene_lookup_request) != {'scene_id'}:
        raise ValueError('장면 ID 한 개가 필요합니다.')
    requested_scene_identifier = scene_lookup_request['scene_id']
    if not isinstance(requested_scene_identifier, str) or not re.fullmatch(r'CS-GARAM-SC[0-9]{4}', requested_scene_identifier):
        raise ValueError('장면 ID 형식 오류')
    current_story_graph = read_story_scene_graph(design_document_root)
    selected_scene_record = current_story_graph['scenes'].get(requested_scene_identifier)
    if selected_scene_record is None:
        raise ValueError('현행 등록부에 없는 장면입니다.')
    design_document_root, manuscript_root = story_roots(design_document_root)
    manuscript_source_bytes = resolve_document_path(manuscript_root, selected_scene_record['source']).read_bytes()
    current_register_bytes = resolve_document_path(design_document_root, STORY_REGISTER_PATH).read_bytes()
    if (sha256(manuscript_source_bytes).hexdigest() != selected_scene_record['source_hash']
            or sha256(current_register_bytes).hexdigest() != current_story_graph['revision']):
        raise ValueError('조회 중 원문이 변경되었습니다. 다시 조회하세요.')
    scene_source_text = manuscript_source_bytes.decode()[selected_scene_record['start']:selected_scene_record['end']]
    return {'scene_id': requested_scene_identifier, 'register': STORY_REGISTER_PATH,
            'revision': current_story_graph['revision'], **selected_scene_record, 'text': scene_source_text}
