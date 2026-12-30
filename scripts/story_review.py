"""관리 참조본의 분류와 장면별 검수 경로를 읽기 전용으로 조회한다."""
import argparse
import json
from hashlib import sha256
from pathlib import Path

from workflow.common.story_paths import GARAM_WORKSPACE_PATH

import yaml

from workflow.common.story_episode import GAME_RELEASE as GAME_RELEASE_PATH, asset_catalog, reference_root, story_routes
from workflow.common.story_preview import request_story_preview
from workflow.domains.hermes_agent.documents.documents import STORY_REGISTER_PATH, UniqueDocumentLoader
from workflow.domains.hermes_agent.documents.story_ontology import ordered_story_records

WORKSPACE = Path(__file__).resolve().parents[2]
GAME_RELEASE = WORKSPACE / GAME_RELEASE_PATH
MANUSCRIPT = WORKSPACE / GARAM_WORKSPACE_PATH
DESIGN_ROOT = 'docs/design'
SCENE_LEVEL = 'scene'
STORY_PREFIX = 'CS-'
GARAM_ID = 'CS-GARAM'


def check_editor_image(asset):
    """배포본과 잠금에 있는 ID만 편집기에 요청하며 일치하지 않으면 발행 없이 중단한다."""
    _, locked = asset_catalog(MANUSCRIPT, verify_files=True)
    published = json.loads(GAME_RELEASE.read_bytes())['assets']
    if asset not in locked or asset not in published:
        raise ValueError(f'잠금 또는 게임 배포본에 없는 삽화 {asset}')
    actual = sha256(request_story_preview(asset=asset)).hexdigest()
    if actual != published[asset]['sha256']:
        raise ValueError(f'게임 배포본과 편집기 응답 해시 불일치 {asset}')
    return {'asset': asset, 'sha256': actual}


def select_records(records, identifier):
    """선택한 항목의 상위 경로와 하위 항목을 등록부 순서로 반환한다."""
    if identifier is None:
        return records
    by_id = {row['classification_id']: row for row in records}
    if identifier not in by_id:
        raise ValueError(f'등록되지 않은 분류 ID {identifier}')
    ancestors = []
    parent = by_id[identifier]['parent_id']
    while parent:
        ancestors.append(by_id[parent])
        parent = by_id[parent]['parent_id']
    selected = {identifier}
    for row in records:
        if row['parent_id'] in selected:
            selected.add(row['classification_id'])
    return list(reversed(ancestors)) + [row for row in records if row['classification_id'] in selected]


def review(identifier=None, include_routes=False):
    """발행을 수행하지 않는다. 경로 조회 시 원고·분류·검수본의 장면 집합을 대조한다."""
    if identifier and not identifier.startswith(GARAM_ID) and identifier.startswith(STORY_PREFIX):
        from scripts.story_index import build, lookup
        if include_routes:
            raise ValueError('검수 경로 조회는 가람편만 지원합니다.')
        return {'index': lookup(build(), identifier)}
    register = reference_root() / DESIGN_ROOT / STORY_REGISTER_PATH
    records = ordered_story_records(yaml.load(register.read_bytes(), Loader=UniqueDocumentLoader), MANUSCRIPT)
    selected = select_records(records, identifier)
    result = {'index': selected}
    if include_routes:
        routes = story_routes(MANUSCRIPT)['routes']
        if set(routes) != {row['classification_id'] for row in records if row['level'] == SCENE_LEVEL}:
            raise ValueError('분류와 검수 경로의 장면 목록이 다릅니다.')
        result['routes'] = {row['classification_id']: routes[row['classification_id']]
                            for row in selected if row['level'] == SCENE_LEVEL}
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--lookup', help='부·장·사건·장면 ID')
    parser.add_argument('--routes', action='store_true', help='선택 범위의 검수 화면 포함')
    parser.add_argument('--check-image', help='편집기와 게임 배포본의 삽화 해시 대조')
    args = parser.parse_args()
    if args.check_image is not None and (args.lookup is not None or args.routes):
        parser.error('--check-image는 단독으로 지정하세요.')
    try:
        if args.check_image is not None:
            result = check_editor_image(args.check_image)
        else:
            result = review(args.lookup, args.routes)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (ValueError, OSError) as error:
        parser.error(str(error))
