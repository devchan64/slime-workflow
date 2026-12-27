"""카탈로그에 고정된 모델 라이선스 문서를 별도 경로에 보관한다."""
from workflow.common.model_license_contract import (
    LICENSE_DIRECTORY,
    LICENSE_STATUS_INVALID,
    LICENSE_STATUS_MISSING,
    LICENSE_STATUS_READY,
    LICENSE_STATUS_UNDECLARED,
)
from workflow.common.model_catalog_ids import DEMUCS_COMPONENT, LEGACY_DEMUCS_COMPONENT
import hashlib
import os
from contextlib import ExitStack
from pathlib import Path
import shutil
import tempfile
from urllib.request import urlopen

from workflow.common.model_catalog import DEFAULT_MODEL_ROOT, read_catalog, validate_catalog
from workflow.common.model_download_records import track_model_download


def _has_symlink(path):
    """저장 경로와 그 상위 경로에 심볼릭 링크가 있는지 확인한다."""
    return any(part.is_symlink() for part in (path, *path.parents))


def inspect_component_licenses(component, *, root=None):
    """구성요소에 등록된 문서의 현재 검증 상태를 확인한다."""
    root = Path(root) if root is not None else DEFAULT_MODEL_ROOT.parent / LICENSE_DIRECTORY
    entries = (component.get('license_download') or {}).get('files', [])
    if not entries:
        return LICENSE_STATUS_UNDECLARED
    missing = False
    folder = root / component['id']
    # 기존 설치본은 읽기 전용으로 인식한다. 새 폴더가 손상된 경우 이전 사본으로 가리지 않는다.
    if component['id'] == DEMUCS_COMPONENT and not folder.is_symlink() and not folder.exists():
        folder = root / LEGACY_DEMUCS_COMPONENT
    for entry in entries:
        target = folder / entry['path']
        try:
            if _has_symlink(root):
                return LICENSE_STATUS_INVALID
            current = root
            for part in target.relative_to(root).parts:
                current = current / part
                if current.is_symlink():
                    return LICENSE_STATUS_INVALID
            if not target.exists():
                missing = True
            elif (not target.is_file() or target.stat().st_size != entry['size']
                  or hashlib.sha256(target.read_bytes()).hexdigest() != entry['sha256']):
                return LICENSE_STATUS_INVALID
        except OSError:
            return LICENSE_STATUS_INVALID
    return LICENSE_STATUS_MISSING if missing else LICENSE_STATUS_READY


def inspect_model_licenses(profile, *, catalog=None, root=None):
    """다운로드 선언이 없는 경우와 파일 누락·손상을 구분한다."""
    catalog = read_catalog() if catalog is None else validate_catalog(catalog)
    states = [inspect_component_licenses(component, root=root) for component in catalog['components']
              if profile in (component.get('license_download') or {}).get('profiles', [])]
    if not states:
        return LICENSE_STATUS_UNDECLARED
    if LICENSE_STATUS_INVALID in states:
        return LICENSE_STATUS_INVALID
    return LICENSE_STATUS_MISSING if LICENSE_STATUS_MISSING in states else LICENSE_STATUS_READY


def license_preparation_needed(profile):
    """충돌은 자동으로 고치지 않으며 누락된 등록 문서만 재준비한다."""
    status = inspect_model_licenses(profile)
    if status == LICENSE_STATUS_INVALID:
        raise ValueError('등록된 라이선스 파일 또는 경로가 올바르지 않습니다. 기존 파일을 확인하세요.')
    return status == LICENSE_STATUS_MISSING


def add_license_status(record, profile):
    """모델·생성 가능 상태와 등록된 문서 상태를 구분한다."""
    status = inspect_model_licenses(profile)
    if status == LICENSE_STATUS_UNDECLARED:
        return {**record, 'license_status': status}
    result = {**record, 'license_status': status,
              'model_files_ready': record['ready'],
              'ready': record['ready'] and status == LICENSE_STATUS_READY}
    if status != LICENSE_STATUS_READY:
        result['message'] += ' · 등록된 라이선스 파일 ' + ('다운로드 필요' if status == LICENSE_STATUS_MISSING else '불일치 · 기존 파일 확인 필요')
    if status == LICENSE_STATUS_INVALID:
        result['can_prepare'] = False
        result['prepare_blocked_reason'] = '라이선스 파일 또는 경로가 올바르지 않습니다. 기존 파일을 확인하세요.'
    return result


def prepare_model_licenses(profile, *, catalog=None, root=None, model_root=None, download=None):
    """선언된 파일만 고정 리비전에서 받아 크기와 SHA-256을 검증한다.

    기존 파일이 다르면 덮어쓰지 않는다. 선언이 없는 구성요소의 라이선스는
    확인되지 않은 상태이며, 빈 결과가 라이선스 의무 없음을 뜻하지 않는다.
    """
    catalog = read_catalog() if catalog is None else validate_catalog(catalog)
    root = Path(root) if root is not None else DEFAULT_MODEL_ROOT.parent / LICENSE_DIRECTORY
    model_root = Path(model_root) if model_root is not None else DEFAULT_MODEL_ROOT
    if download is None:
        from workflow.common.model_huggingface_download import tracked_hf_hub_download
        download = tracked_hf_hub_download
    prepared = []
    shared_documents = {}
    for component in catalog['components']:
        declaration = component.get('license_download')
        if not declaration or profile not in declaration['profiles']:
            continue
        for entry in declaration['files']:
            target = root / component['id'] / entry['path']
            for parent in (root, *[root / component['id'] / Path(*entry['path'].split('/')[:i])
                                   for i in range(len(entry['path'].split('/')))]):
                if _has_symlink(parent):
                    raise ValueError('라이선스 저장 경로에 심볼릭 링크를 사용할 수 없습니다.')
            target.parent.mkdir(parents=True, exist_ok=True)
            def verify(path):
                if path.is_symlink() or not path.is_file() or path.stat().st_size != entry['size']:
                    raise ValueError('라이선스 파일 크기 또는 경로가 올바르지 않습니다: ' + entry['path'])
                if hashlib.sha256(path.read_bytes()).hexdigest() != entry['sha256']:
                    raise ValueError('라이선스 파일 해시가 일치하지 않습니다: ' + entry['path'])
            if target.exists() or target.is_symlink():
                verify(target)
            else:
                with tempfile.TemporaryDirectory(prefix='.license-', dir=target.parent) as directory, ExitStack() as download_records:
                    # 설치본의 동일 파일을 먼저 확인한다. 내용이 다르거나 경로가
                    # 불명확하면 기존 파일을 변경하지 않고 공급처에서 받는다.
                    current = model_root
                    source = model_root / component['path'] / entry['path']
                    if component['id'] == DEMUCS_COMPONENT:
                        legacy = root / LEGACY_DEMUCS_COMPONENT / entry['path']
                        if not _has_symlink(legacy) and legacy.is_file():
                            current = root
                            source = legacy
                    safe_source = not current.is_symlink()
                    for part in source.relative_to(current).parts:
                        current = current / part
                        safe_source = safe_source and not current.is_symlink()
                    try:
                        if not safe_source:
                            raise ValueError('설치본 경로 확인 불가')
                        verify(source)
                    except (OSError, ValueError):
                        if 'source_url' in entry:
                            fetched = Path(directory) / 'source-document'
                            document_key = (entry['source_url'], entry['size'], entry['sha256'])
                            record = download_records.enter_context(track_model_download(f"licenses/{profile}/{component['id']}/{entry['path']}"))
                            record.update(stage='라이선스 문서 다운로드', total_bytes=entry['size'])
                            if document_key not in shared_documents:
                                with urlopen(entry['source_url'], timeout=30) as response:
                                    shared_documents[document_key] = response.read(entry['size'] + 1)
                            contents = shared_documents[document_key]
                            fetched.write_bytes(contents)
                            verify(fetched)
                            record.update(stage='라이선스 문서 해시 확인', bytes=len(contents))
                        else:
                            source_record = entry.get('source') or {'repository': component['source'], 'revision': component['revision'], 'path': entry['path']}
                            fetched = Path(download(repo_id=source_record['repository'], revision=source_record['revision'],
                                                    filename=source_record['path'], local_dir=directory))
                    else:
                        fetched = Path(directory) / 'verified-source'
                        shutil.copyfile(source, fetched)
                    verify(fetched)
                    # 동일 파일을 확인한 다른 작업이 먼저 게시했을 수 있다.
                    try:
                        os.link(fetched, target, follow_symlinks=False)
                    except FileExistsError:
                        verify(target)
            prepared.append(str(target))
    return prepared
