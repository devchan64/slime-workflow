"""편집기에서 연 장면의 내보낸 리비전으로 재생용 삽화만 복원한다."""
import hashlib
import json
import os
import re
from pathlib import Path

import yaml

REVISION_ROOT_ENV = 'SLIME_DIALOGUE_REVISION_ROOT'
DEFAULT_REVISION_ROOT = Path(__file__).resolve().parents[3] / '.private/content-studio/candidate/.local/dialogue-revisions'
SCENE_ID = re.compile(r'CS-GARAM-SC([0-9]{4})')
PREVIEW_OWNER = 'story.preview.scene-'
REVISION_KEY = 'previewRevision'
FIELD = 'field'
SOURCE = 'source'
ILLUSTRATIONS = 'illustrations'
BINDINGS = 'bindings'


class RevisionPreviewError(ValueError):
    """내부 파일 이름을 포함하지 않는 편집기 표시용 오류."""


def revision_pictures(reference):
    """버전 번호만 같은 다른 설치본이나 다른 장면의 삽화를 섞지 않는다."""
    if not isinstance(reference, dict):
        raise RevisionPreviewError('장면 리비전을 확인하세요.')
    scene = reference.get('sceneId')
    revision = reference.get('revision')
    match = SCENE_ID.fullmatch(scene) if isinstance(scene, str) else None
    if not match or type(revision) is not int or revision < 1:
        raise RevisionPreviewError('장면 ID와 리비전 번호를 확인하세요.')
    owner = PREVIEW_OWNER + match[1]
    root = Path(os.environ.get(REVISION_ROOT_ENV, DEFAULT_REVISION_ROOT)).resolve()
    path = root / owner / f'{scene}-r{revision}.yaml'
    if path.resolve() != path:
        raise RevisionPreviewError('장면 리비전 경로를 확인하세요.')
    try:
        document = yaml.load(path.read_bytes(), Loader=getattr(yaml, 'CSafeLoader', yaml.SafeLoader))
    except (OSError, yaml.YAMLError) as error:
        raise RevisionPreviewError('장면 리비전을 읽지 못했습니다. 내보내기 경로와 동기화 상태를 확인하세요.') from error
    # 콘텐츠 서비스와 동일하게 장면 및 단계의 키 순서를 보존한다.
    raw = json.dumps(document, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode()
    if hashlib.sha256(raw).hexdigest() != reference.get('contentHash'):
        raise RevisionPreviewError('편집기와 내보낸 장면의 해시가 다릅니다.')
    data = document['data']
    if document['managementId'] != owner or data['sceneId'] != scene:
        raise RevisionPreviewError('내보낸 장면의 소유자와 장면 ID를 확인하세요.')
    return data.get(BINDINGS, {}).get(ILLUSTRATIONS)


def preview_with_revision(payload, render):
    """검수 전용 필드는 API 호출에만 넣고 자동 저장·타임라인에 돌려주는 원문은 유지한다."""
    if REVISION_KEY not in payload:
        return render(payload)
    request = payload.copy()
    reference = request.pop(REVISION_KEY)
    source = request.get(SOURCE)
    if isinstance(source, dict):
        if FIELD in source:
            return render(request)
        source = yaml.safe_dump(source, allow_unicode=True, sort_keys=False, width=100)
    if not isinstance(source, str):
        raise RevisionPreviewError('장면 대본이 필요합니다.')
    pictures = revision_pictures(reference)
    if not pictures:
        return render(request)
    # 원문을 다시 파싱하지 않아 콘텐츠 API의 중복 키 검사와 오류 행 번호를 보존한다.
    field = {BINDINGS: {ILLUSTRATIONS: pictures}}
    request[SOURCE] = source + '\n' + FIELD + ': ' + json.dumps(field, ensure_ascii=False) + '\n'
    result = render(request)
    if result['header']['sceneId'] != reference['sceneId'] or result.get(FIELD) != field:
        raise RevisionPreviewError('검수 중인 장면과 삽화 연결을 확인하세요.')
    return {**result, SOURCE: source, FIELD: None}
