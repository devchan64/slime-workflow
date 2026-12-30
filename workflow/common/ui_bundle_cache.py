"""열린 검수 화면이 이전 불변 번들을 계속 읽도록 기존 캐시를 검증한다."""
from functools import lru_cache
from hashlib import sha256
import json
import mimetypes
import os
from pathlib import Path
import re
import shutil
import tempfile
import threading
from urllib.parse import unquote
from workflow.common.ui_bundle_contract import (
    BUNDLE_DIRECTORY,
    BUNDLE_KIND,
    MANIFEST_FILENAME,
    MANIFEST_GLOB,
)
from workflow.import_ui_bundle import reject_manifest_duplicates, validate_bundle_path

BUNDLE_CACHE_SCAN_LOCK = threading.Lock()
BUNDLE_PREFIX = 'ui-'
BUNDLE_REQUEST_PATTERN = re.compile('^/' + re.escape(BUNDLE_PREFIX) + r'([a-f0-9]{16})/(assets/[^?#]+|manifest\.json)$')


REVIEW_IMAGE_SUFFIXES = ('.png', '.webp', '.jpg', '.jpeg')


def is_cacheable_review_image(path: str, status: int) -> bool:
    """번들 주소가 바뀌면 자동으로 갱신되는 이미지의 성공 응답만 재사용한다."""
    match = BUNDLE_REQUEST_PATTERN.fullmatch(path)
    return status == 200 and match is not None and match[2].lower().endswith(REVIEW_IMAGE_SUFFIXES)


# 임시 빌드 입력이 폐기돼도 열린 검수 탭에서 뒤늦게 읽는 지형지물을 유지한다.
RETAINED_PREFIX = 'retained-'
RETAINED_NAME = re.compile(re.escape(RETAINED_PREFIX) + r'[a-f0-9]{16}')
RETAINED_LIMIT = 8


def retain_review_bundle(bundle: Path, cache: Path) -> None:
    """발행 잠금 안에서 기존 UI를 교체하기 전에 보존한다. 파일 내용은 요청 시 검증한다."""
    manifest = bundle / MANIFEST_FILENAME
    if bundle.is_symlink() or manifest.is_symlink() or not manifest.is_file():
        return
    digest = sha256(manifest.read_bytes()).hexdigest()[:16]
    if bundle.name != BUNDLE_PREFIX + digest:
        return
    if cache.is_symlink():
        raise ValueError('검수 번들 캐시 링크는 허용하지 않습니다.')
    cache.mkdir(exist_ok=True)
    destination = cache / (RETAINED_PREFIX + digest)
    if destination.is_symlink():
        raise ValueError('보존 번들 링크는 허용하지 않습니다.')
    if destination.exists():
        os.utime(destination)
    else:
        # 같은 파일시스템에서 게시 파일을 교체하므로 파일 본문 복사 없이 독립 경로를 만든다.
        with tempfile.TemporaryDirectory(dir=cache.parent) as temporary:
            pending = Path(temporary) / destination.name
            snapshot = pending / BUNDLE_DIRECTORY
            shutil.copytree(bundle, snapshot, copy_function=os.link, symlinks=True)
            pending.rename(destination)
    retained = [entry for entry in cache.iterdir()
                if RETAINED_NAME.fullmatch(entry.name) and not entry.is_symlink() and entry.is_dir()]
    for expired in sorted(retained, key=lambda entry: entry.stat().st_mtime_ns, reverse=True)[RETAINED_LIMIT:]:
        shutil.rmtree(expired)


@lru_cache(maxsize=32)
def find_cached_review_bundle(current_cache_root, current_bundle_digest):
    current_cache_path = Path(current_cache_root)
    if current_cache_path.is_symlink() or not current_cache_path.is_dir():
        raise LookupError('검수 번들 캐시가 없습니다.')
    for current_manifest_path in sorted(current_cache_path.glob(MANIFEST_GLOB), reverse=True):
        try:
            if any(current_path.is_symlink() for current_path in (current_manifest_path, current_manifest_path.parent, current_manifest_path.parent.parent)):
                continue
            current_manifest_bytes = current_manifest_path.read_bytes()
            if sha256(current_manifest_bytes).hexdigest()[:16] == current_bundle_digest:
                return current_manifest_path.parent
        except OSError:
            continue
    raise LookupError('요청한 검수 번들을 캐시에서 찾지 못했습니다.')


def read_cached_review_asset(current_request_path, current_cache_root):
    """주소의 manifest 해시와 파일 해시를 모두 확인해 기존 캐시에서 읽는다."""
    current_match = BUNDLE_REQUEST_PATTERN.fullmatch(unquote(current_request_path))
    if not current_match:
        return None
    current_digest, current_relative_name = current_match.groups()
    try:
        validate_bundle_path(current_relative_name)
        with BUNDLE_CACHE_SCAN_LOCK:
            current_bundle_path = find_cached_review_bundle(str(Path(current_cache_root).resolve()), current_digest)
        current_manifest_path = current_bundle_path/MANIFEST_FILENAME
        current_manifest_bytes = current_manifest_path.read_bytes()
        if sha256(current_manifest_bytes).hexdigest()[:16] != current_digest:
            raise ValueError('검수 번들 manifest가 변경되었습니다.')
        if current_relative_name == MANIFEST_FILENAME:
            return current_manifest_bytes, 'application/json; charset=utf-8'
        current_manifest_record = json.loads(current_manifest_bytes, object_pairs_hook=reject_manifest_duplicates)
        if not isinstance(current_manifest_record, dict) or current_manifest_record.get('kind') != BUNDLE_KIND or current_manifest_record.get('schemaVersion') not in (1, 2) or not isinstance(current_manifest_record.get('files'), list):
            raise ValueError('검수 번들 manifest 형식 오류')
        current_matching_files = [current_record for current_record in current_manifest_record['files']
                                  if isinstance(current_record, dict) and current_record.get('path') == current_relative_name]
        if len(current_matching_files) != 1 or set(current_matching_files[0]) != {'path', 'sha256'} or not re.fullmatch(r'[a-f0-9]{64}', current_matching_files[0]['sha256']):
            raise ValueError('검수 번들 파일 등록 오류')
        current_source_path = current_bundle_path/current_relative_name
        if not current_source_path.resolve().is_relative_to(current_bundle_path) or any(current_path.is_symlink() for current_path in (current_source_path, *current_source_path.parents) if current_path != current_bundle_path.parent):
            raise ValueError('검수 번들 파일 경로 오류')
        current_source_bytes = current_source_path.read_bytes()
        if sha256(current_source_bytes).hexdigest() != current_matching_files[0]['sha256']:
            raise ValueError('검수 번들 파일 해시 불일치')
        return current_source_bytes, mimetypes.guess_type(current_relative_name)[0] or 'application/octet-stream'
    except (LookupError, OSError, ValueError, TypeError, json.JSONDecodeError):
        return None
