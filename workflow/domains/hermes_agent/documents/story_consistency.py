"""현행 등록부의 계층과 독립 장면 원고를 대조한다."""
from .story_contract import EVENT_LEVEL, SCENE_LEVEL
import re

import yaml

from workflow.common.story_paths import GARAM_MANUSCRIPT

from .documents import UniqueDocumentLoader, calculate_content_hash, resolve_document_path
from .story_ontology import story_roots, STORY_REGISTER_PATH, index_manuscript_sections, read_story_scene_graph


SCENE_LIST_LINK = re.compile(r'(?m)^\[(CS-GARAM-SC[0-9]{4}) [^\n]+?\]\(CS-GARAM-SC[0-9]{4}\.md\)$')
SCENE_PARENT_LINK = re.compile(r'(?m)^\[(CS-GARAM-CH[0-9]+ [^\n]+?\]\([^)]+\) · \[CS-GARAM-EV[0-9]+|CS-GARAM-EP[0-9]+ 공용 팔레트)\b')
SCENE_DIRECTORY = GARAM_MANUSCRIPT + '/scenes/'
SCENE_PATH = re.compile(re.escape(SCENE_DIRECTORY) + r'(CS-GARAM-SC[0-9]{4})\.md')


def validate_story_document_change(path, before, after):
    """일반 편집과 장면 전용 편집에 같은 원본 경계를 적용한다."""
    if not path.startswith(SCENE_DIRECTORY):
        return
    match = SCENE_PATH.fullmatch(path)
    if not match:
        if SCENE_LIST_LINK.search(after):
            raise ValueError('장면 목록은 등록부에서 조회하세요.')
        return
    if before is None or before.partition('\n')[0] != after.partition('\n')[0]:
        raise ValueError('장면 등록과 표제 변경은 분류 등록부에서 처리하세요.')
    if match[1] not in index_manuscript_sections(after):
        raise ValueError('독립 장면 원고 ID 오류')
    if SCENE_PARENT_LINK.search(after):
        raise ValueError('장면 소속은 등록부에서 조회하세요.')


def inspect_scene_membership_consistency(design_document_root):
    graph = read_story_scene_graph(design_document_root)
    register = resolve_document_path(story_roots(design_document_root)[0], STORY_REGISTER_PATH)
    manuscript = resolve_document_path(story_roots(design_document_root)[1], GARAM_MANUSCRIPT)
    raw = register.read_bytes()
    if calculate_content_hash(raw) != graph['revision']:
        raise ValueError('검사 중 등록부 변경')
    issues = []

    def check(source, expected, observed):
        if expected != observed:
            issues.append(dict(scene_id=identifier, source=source, expected=expected, observed=observed))

    checked_guides = set()
    for row in yaml.load(raw, Loader=UniqueDocumentLoader)['records']:
        identifier = row['classification_id']
        if row['level'] == EVENT_LEVEL and row['source'] not in checked_guides:
            checked_guides.add(row['source'])
            guide = resolve_document_path(manuscript, row['source']).read_text()
            for link in SCENE_LIST_LINK.findall(guide):
                check(row['source'], '등록부에서 조회', link)
        if row['level'] == SCENE_LEVEL:
            path = resolve_document_path(manuscript, row['source'])
            text = path.read_text()
            for link in SCENE_PARENT_LINK.findall(text):
                check(row['source'], '등록부에서 조회', link)
    for path in sorted((manuscript / 'scenes').glob('CS-GARAM-SC[0-9][0-9][0-9][0-9].md')):
        identifier = path.stem
        check('register', True, identifier in graph['scenes'])
    return dict(revision=graph['revision'], scenes_checked=len(graph['scenes']), issues=issues)
