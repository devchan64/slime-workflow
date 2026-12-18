"""Hermes 작업 사본을 내용별로 한 번만 보관하고 독립된 경로에 복원한다."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import zlib


def workspace_archive_root(workflow_repository_root):
    current_archive_root = workflow_repository_root/'.local/hermes-agent/workspace-archive'
    if current_archive_root.resolve() != current_archive_root:
        raise ValueError('보관 경로 링크')
    return current_archive_root


def store_immutable_file(current_file_path, current_file_bytes):
    """동일한 내용만 공유하고 기존 보관 파일은 교체하지 않는다."""
    current_parent_path = current_file_path.parent
    if current_file_path.resolve() != current_file_path:
        raise ValueError('보관 파일 링크')
    current_parent_path.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not current_file_path.exists():
        with tempfile.NamedTemporaryFile(dir=current_parent_path, delete=False) as temporary_file_stream:
            temporary_file_path = Path(temporary_file_stream.name)
            try:
                temporary_file_stream.write(current_file_bytes)
                temporary_file_stream.flush()
                os.fsync(temporary_file_stream.fileno())
                os.link(temporary_file_path, current_file_path)
            finally:
                temporary_file_path.unlink()
        current_directory_fd = os.open(current_parent_path, os.O_DIRECTORY)
        try:
            os.fsync(current_directory_fd)
        finally:
            os.close(current_directory_fd)
    if not current_file_path.is_file() or current_file_path.read_bytes() != current_file_bytes:
        raise ValueError(f'보관 파일 충돌: {current_file_path.name}')


def workspace_manifest_path(current_archive_root, current_job_name):
    if not re.fullmatch(r'\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d-[a-f0-9]{8}', current_job_name):
        raise ValueError('작업 ID 형식 오류')
    return current_archive_root/'jobs'/(current_job_name+'.json.zlib')


def read_workspace_manifest(current_archive_root, current_job_name):
    current_manifest_path = workspace_manifest_path(current_archive_root, current_job_name)
    if current_manifest_path.resolve(strict=True) != current_manifest_path:
        raise ValueError('보관 목록 경로 오류')
    current_manifest_bytes = zlib.decompress(current_manifest_path.read_bytes())
    current_checksum_path = current_manifest_path.with_suffix('.sha256')
    if (current_checksum_path.resolve(strict=True) != current_checksum_path
            or hashlib.sha256(current_manifest_bytes).hexdigest() != current_checksum_path.read_text()):
        raise ValueError('복원 목록 해시 불일치')
    current_manifest_data = json.loads(current_manifest_bytes)
    if current_manifest_data['version'] != 1 or current_manifest_data['job'] != current_job_name:
        raise ValueError('보관 목록 형식 오류')
    return current_manifest_data


def restore_workspace_copy(workflow_repository_root, current_job_name, target_workspace_path):
    """비어 있는 새 경로만 사용한다. Git 원본이나 기존 작업 사본을 참조하지 않는다."""
    current_archive_root = workspace_archive_root(workflow_repository_root)
    current_manifest_data = read_workspace_manifest(current_archive_root, current_job_name)
    if target_workspace_path.absolute() != target_workspace_path.resolve() or target_workspace_path.is_symlink():
        raise ValueError('복원 대상 경로 링크')
    target_workspace_path.mkdir(mode=0o700, exist_ok=False)
    for current_relative_name, current_entry_data in current_manifest_data['entries'].items():
        relative_entry_path = Path(current_relative_name)
        if (relative_entry_path.is_absolute() or '..' in relative_entry_path.parts or not relative_entry_path.parts
                or relative_entry_path.as_posix() != current_relative_name):
            raise ValueError('복원 목록 경로 오류')
        current_output_path = target_workspace_path/relative_entry_path
        if current_entry_data is None:
            current_output_path.mkdir(mode=0o700)
            continue
        current_file_hash, current_file_mode = current_entry_data
        if not re.fullmatch('[0-9a-f]{64}', current_file_hash):
            raise ValueError('객체 이름 오류')
        current_object_path = current_archive_root/'objects'/current_file_hash[:2]/current_file_hash
        if current_object_path.resolve(strict=True) != current_object_path or not current_object_path.is_file():
            raise ValueError('보관 객체 경로 오류')
        with current_object_path.open('rb') as current_input_file, current_output_path.open('xb') as current_output_file:
            while current_file_chunk := current_input_file.read(1024*1024):
                current_output_file.write(current_file_chunk)
        current_output_path.chmod(current_file_mode & 0o777)
        with current_output_path.open('rb') as current_verified_file:
            if hashlib.file_digest(current_verified_file, 'sha256').hexdigest() != current_file_hash:
                raise ValueError('복원 파일 해시 불일치')
    return current_manifest_data


def archive_and_verify_workspace(workflow_repository_root, current_workspace_path, current_file_states, current_baseline_record):
    current_job_name = current_workspace_path.parent.name
    current_archive_root = workspace_archive_root(workflow_repository_root)
    current_archive_root.mkdir(mode=0o700, parents=True, exist_ok=True)
    current_manifest_path = workspace_manifest_path(current_archive_root, current_job_name)
    current_manifest_entries = {}
    for current_file_path in sorted(current_file_states):
        if current_file_path == current_workspace_path:
            continue
        current_relative_name = current_file_path.relative_to(current_workspace_path).as_posix()
        current_file_stat = current_file_path.lstat()
        if (current_file_stat.st_ino, current_file_stat.st_ctime_ns) != current_file_states[current_file_path][:2]:
            raise ValueError('보관 중 사본 변경')
        if stat.S_ISDIR(current_file_stat.st_mode):
            current_manifest_entries[current_relative_name] = None
            continue
        if not stat.S_ISREG(current_file_stat.st_mode):
            raise ValueError('보관 중 파일 형식 변경')
        current_file_bytes = current_file_path.read_bytes()
        current_file_hash = hashlib.sha256(current_file_bytes).hexdigest()
        current_object_path = current_archive_root/'objects'/current_file_hash[:2]/current_file_hash
        if not current_object_path.exists():
            store_immutable_file(current_object_path, current_file_bytes)
        current_manifest_entries[current_relative_name] = [current_file_hash, current_file_stat.st_mode & 0o777]
    current_manifest_data = dict(version=1, job=current_job_name, baseline=current_baseline_record,
                                 entries=current_manifest_entries)
    current_manifest_bytes = json.dumps(current_manifest_data, sort_keys=True, separators=(',', ':')).encode()
    current_manifest_hash = hashlib.sha256(current_manifest_bytes).hexdigest()
    store_immutable_file(current_manifest_path, zlib.compress(current_manifest_bytes, 1))
    store_immutable_file(current_manifest_path.with_suffix('.sha256'), current_manifest_hash.encode())
    with tempfile.TemporaryDirectory(dir=current_archive_root) as current_check_directory:
        restored_workspace_path = Path(current_check_directory)/'workspace'
        restored_manifest_data = restore_workspace_copy(workflow_repository_root, current_job_name, restored_workspace_path)
        if restored_manifest_data != current_manifest_data:
            raise ValueError('복원 목록 불일치')
    print('복원 검증', current_job_name, len(current_manifest_entries), current_manifest_hash, flush=True)
    return current_manifest_hash
