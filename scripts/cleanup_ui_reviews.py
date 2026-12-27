"""검증된 UI 검수 캐시만 정리한다. --apply 없이 실행하면 삭제하지 않는다."""
import argparse
from contextlib import ExitStack
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import time

WORKFLOW_REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WORKFLOW_REPOSITORY_ROOT))
from scripts.review_tmp_usage import collect_review_candidates, read_temporary_record
from workflow.common.ui_bundle_contract import (
    BUNDLE_DIRECTORY,
    MANIFEST_FILENAME,
    MANIFEST_GLOB,
    SNAPSHOT_SOURCE_FILENAME,
    SOURCE_GLOB,
)
from workflow.import_ui_bundle import load_ui_bundle, validate_bundle_path

REVIEW_AGE_SECONDS = 48 * 3600
REVIEW_RUN_PREFIX = r'\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d-'
REVIEW_PIN_PATTERN = r'ui-[a-f0-9]{16}|[0-9]{4}-[0-9]{2}-[0-9]{2}_[0-9]{2}-[0-9]{2}-[0-9]{2}-[a-zA-Z0-9]{6,12}/ui-review'


def collect_bundle_pins(workflow_repository_root, frontend_repository_root):
    """현재 게시본, 저장소 내 고정 참조, 명시적 서버 실행 인자를 보호한다."""
    protected_review_names = {current_entry_path.name for current_entry_path in
                              (workflow_repository_root/'.tmp/manager-current').glob('ui-*')}
    for current_repository_root in (workflow_repository_root, frontend_repository_root):
        current_search_result = subprocess.run(
            ['git', 'grep', '--untracked', '-IhoE', REVIEW_PIN_PATTERN, '--', '.'],
            cwd=current_repository_root, stdout=subprocess.PIPE, text=True)
        if current_search_result.returncode not in (0, 1):
            current_search_result.check_returncode()
        protected_review_names.update(current_search_result.stdout.splitlines())
    for current_process_path in Path('/proc').glob('[0-9]*'):
        try:
            if current_process_path.stat().st_uid != os.getuid():
                continue
            current_process_args = os.fsdecode((current_process_path/'cmdline').read_bytes())
            protected_review_names.update(re.findall(REVIEW_PIN_PATTERN, current_process_args))
            # 일반 데스크톱 프로세스에는 FD 접근이 제한될 수 있다. 검수 프로세스는 확인 실패 시 중단한다.
            if not any(current_process_marker in current_process_args for current_process_marker in
                       ('gui.serve', 'workflow.serve', 'serve.py', '--ui-bundle', 'build-ui-review', 'build:review',
                        'slime-workflow/', 'slime-frontend/')):
                continue
            for current_handle_path in (current_process_path/'fd').iterdir():
                try:
                    protected_review_names.update(re.findall(REVIEW_PIN_PATTERN, os.readlink(current_handle_path)))
                except FileNotFoundError:
                    continue
        except (FileNotFoundError, ProcessLookupError):
            continue
    return protected_review_names


def verify_latest_bundles(snapshot_bundle_root, frontend_temporary_root):
    latest_source_record = read_temporary_record(snapshot_bundle_root/'latest.json')
    current_source_path = Path(latest_source_record['sourceBundle'])
    current_snapshot_path = Path(latest_source_record['snapshotBundle'])
    if (current_snapshot_path.parent.parent != snapshot_bundle_root or current_snapshot_path.resolve() != current_snapshot_path
            or latest_source_record.get('sourceRepository') != str(frontend_temporary_root.parent)
            or read_temporary_record(current_snapshot_path.parent/SNAPSHOT_SOURCE_FILENAME) != latest_source_record):
        raise ValueError('최신 검수 출처 불일치')
    current_manifest_bytes = []
    for current_bundle_path, expected_parent_root in ((current_source_path, frontend_temporary_root),
                                                     (current_snapshot_path, snapshot_bundle_root)):
        if (current_bundle_path.parent.parent != expected_parent_root or current_bundle_path.name != BUNDLE_DIRECTORY
                or current_bundle_path.resolve(strict=True) != current_bundle_path
                or (current_bundle_path/MANIFEST_FILENAME).is_symlink()):
            raise ValueError('최신 검수 경로 오류')
        current_manifest_bytes.append(load_ui_bundle(current_bundle_path)[2])
    if current_manifest_bytes[0] != current_manifest_bytes[1]:
        raise ValueError('최신 검수 번들 불일치')
    return latest_source_record


def inspect_bundle_files(current_bundle_path, current_bundle_root, is_snapshot_bundle, cutoff_time_value):
    """생성기가 소유한 파일만 정확히 일치하는지 검사하고 변경 감지용 상태를 반환한다."""
    current_run_path = current_bundle_path.parent
    expected_run_pattern = REVIEW_RUN_PREFIX + ('[a-f0-9]{12}' if is_snapshot_bundle else '[a-zA-Z0-9]{6}')
    if (current_bundle_path.name != BUNDLE_DIRECTORY or current_run_path.parent != current_bundle_root
            or not re.fullmatch(expected_run_pattern, current_run_path.name)
            or current_bundle_path.resolve(strict=True) != current_bundle_path):
        raise ValueError('실행 경로 불일치')
    expected_file_paths = {current_bundle_path/MANIFEST_FILENAME}
    if is_snapshot_bundle:
        current_source_path = current_run_path/SNAPSHOT_SOURCE_FILENAME
        current_source_record = read_temporary_record(current_source_path)
        if (set(current_source_record) != {'sourceHash', 'sourceRepository', 'sourceBundle', 'snapshotBundle'}
                or current_source_record['snapshotBundle'] != str(current_bundle_path)
                or not re.fullmatch('[a-f0-9]{64}', current_source_record['sourceHash'])
                or not current_run_path.name.endswith(current_source_record['sourceHash'][:12])):
            raise ValueError('스냅샷 출처 불일치')
        expected_file_paths.add(current_source_path)
    current_manifest_data = read_temporary_record(current_bundle_path/MANIFEST_FILENAME)
    for current_file_record in current_manifest_data['files']:
        expected_file_paths.add(current_bundle_path/validate_bundle_path(current_file_record['path']))
    expected_directory_paths = {current_run_path, current_bundle_path}
    for current_file_path in expected_file_paths:
        expected_directory_paths.update(current_file_path.parents[:len(current_file_path.relative_to(current_run_path).parts)])
    current_file_states = {}
    for current_directory_path in expected_directory_paths:
        if current_directory_path.resolve(strict=True) != current_directory_path or current_directory_path.is_mount():
            raise ValueError('링크 또는 마운트')
        if set(current_directory_path.iterdir()) != {
                current_child_path for current_child_path in expected_file_paths | expected_directory_paths
                if current_child_path.parent == current_directory_path}:
            raise ValueError('혼합 자료 또는 누락 파일')
    for current_entry_path in expected_file_paths | expected_directory_paths:
        current_entry_stat = current_entry_path.lstat()
        shared_asset = (current_entry_path.is_relative_to(current_bundle_path/'assets')
                        and stat.S_IMODE(current_entry_stat.st_mode) == 0o444)
        if (current_entry_stat.st_mtime >= cutoff_time_value or
                (current_entry_path in expected_file_paths and
                 (not stat.S_ISREG(current_entry_stat.st_mode) or (current_entry_stat.st_nlink != 1 and not shared_asset)))):
            raise ValueError('최근 변경 또는 특수 파일')
        current_file_states[current_entry_path] = (current_entry_stat.st_ino, current_entry_stat.st_ctime_ns,
                                                   current_entry_stat.st_blocks * 512 if current_entry_stat.st_nlink == 1 or current_entry_path in expected_directory_paths else 0)
    return current_file_states, expected_file_paths, expected_directory_paths


def recent_verified_bundles(current_bundle_root):
    """최근 빌드가 깨졌을 때도 사용 가능한 세 버전을 남긴다."""
    current_manifest_paths = []
    for current_manifest_path in current_bundle_root.glob(MANIFEST_GLOB):
        if (current_manifest_path.resolve() == current_manifest_path and current_manifest_path.is_file()
                and re.fullmatch(REVIEW_RUN_PREFIX + ('[a-f0-9]{12}' if current_bundle_root.name == BUNDLE_DIRECTORY
                                                     else '[a-zA-Z0-9]{6}'), current_manifest_path.parent.parent.name)):
            current_manifest_paths.append((current_manifest_path.parent.parent.name, current_manifest_path))
    protected_bundle_paths = set()
    for _, current_manifest_path in sorted(current_manifest_paths, reverse=True):
        try:
            load_ui_bundle(current_manifest_path.parent)
        except (ValueError, OSError, TypeError, KeyError):
            continue
        protected_bundle_paths.add(current_manifest_path.parent)
        if len(protected_bundle_paths) == 3:
            break
    return protected_bundle_paths


def cleanup_review_cache(workflow_repository_root, *, apply_cleanup=False):
    frontend_repository_root = workflow_repository_root.parent/'slime-frontend'
    frontend_temporary_root = frontend_repository_root/'.tmp'
    workflow_temporary_root = workflow_repository_root/'.tmp'
    snapshot_bundle_root = workflow_temporary_root/BUNDLE_DIRECTORY
    for current_root_path in (frontend_temporary_root, snapshot_bundle_root):
        if current_root_path.resolve(strict=True) != current_root_path:
            raise ValueError('검수 루트 링크')
    with ExitStack() as current_lock_stack:
        for current_lock_path in (snapshot_bundle_root/'.build.lock', frontend_temporary_root/'ui-review-build.lock',
                                  workflow_temporary_root/'frontend-review-build.lock'):
            current_lock_file = current_lock_stack.enter_context(os.fdopen(os.open(
                current_lock_path, os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600), 'a'))
            fcntl.flock(current_lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        latest_source_record = verify_latest_bundles(snapshot_bundle_root, frontend_temporary_root)
        protected_review_names = collect_bundle_pins(workflow_repository_root, frontend_repository_root)
        current_time_value = time.time()
        current_candidate_list = list(collect_review_candidates(workflow_repository_root, current_time_value))
        current_ui_candidates = {current_candidate_path for current_candidate_type, current_candidate_path in
                                 current_candidate_list if current_candidate_type == 'UI 참조 확인'}
        current_mount_paths = [Path(current_mount_line.split()[4].replace('\\040', ' '))
                               for current_mount_line in Path('/proc/self/mountinfo').read_text().splitlines()]
        current_space_before = shutil.disk_usage(workflow_repository_root).free
        selected_review_paths = set()
        selected_review_bytes = 0
        # 먼저 스냅샷을 확인하고 남는 모든 스냅샷의 원본을 보존한다.
        for current_bundle_root in (snapshot_bundle_root, frontend_temporary_root):
            retained_source_paths = recent_verified_bundles(current_bundle_root)
            if current_bundle_root == frontend_temporary_root:
                for current_record_path in snapshot_bundle_root.glob(SOURCE_GLOB):
                    if current_record_path.parent/BUNDLE_DIRECTORY not in selected_review_paths:
                        retained_source_paths.add(Path(read_temporary_record(current_record_path)['sourceBundle']))
            for current_bundle_path in sorted(current_ui_candidates):
                if current_bundle_path.parent.parent != current_bundle_root or current_bundle_path in retained_source_paths:
                    continue
                if any(current_mount_path.is_relative_to(current_bundle_path.parent) for current_mount_path in current_mount_paths):
                    continue
                current_manifest_path = current_bundle_path/MANIFEST_FILENAME
                try:
                    current_bundle_digest = 'ui-'+hashlib.sha256(current_manifest_path.read_bytes()).hexdigest()[:16]
                    if (current_bundle_digest in protected_review_names or
                            current_bundle_path.parent.name+'/ui-review' in protected_review_names):
                        continue
                    inspection_arguments = (current_bundle_path, current_bundle_root, current_bundle_root == snapshot_bundle_root,
                                            current_time_value - REVIEW_AGE_SECONDS)
                    current_file_states, expected_file_paths, expected_directory_paths = inspect_bundle_files(*inspection_arguments)
                    load_ui_bundle(current_bundle_path)
                    if inspect_bundle_files(*inspection_arguments)[0] != current_file_states:
                        continue
                except (OSError, KeyError, TypeError, ValueError) as current_validation_error:
                    print('보류', current_bundle_path, current_validation_error, flush=True)
                    continue
                if read_temporary_record(snapshot_bundle_root/'latest.json') != latest_source_record:
                    raise ValueError('최신 참조 변경')
                current_bundle_bytes = sum(current_file_state[2] for current_file_state in current_file_states.values())
                print('삭제' if apply_cleanup else '예정', current_bundle_path, current_bundle_bytes, flush=True)
                if apply_cleanup:
                    # 검증 목록에 없는 파일은 재귀 삭제하지 않는다.
                    for current_file_path in expected_file_paths:
                        current_file_path.unlink()
                    for current_directory_path in sorted(expected_directory_paths, reverse=True):
                        current_directory_path.rmdir()
                selected_review_paths.add(current_bundle_path)
                selected_review_bytes += current_bundle_bytes
        if apply_cleanup:
            verify_latest_bundles(snapshot_bundle_root, frontend_temporary_root)
        print(json.dumps(dict(applied=apply_cleanup, bundles=len(selected_review_paths), bytes=selected_review_bytes,
                              free_delta=shutil.disk_usage(workflow_repository_root).free-current_space_before,
                              manual_review=len(current_candidate_list)-len(current_ui_candidates))))
        return selected_review_paths


if __name__ == '__main__':
    cleanup_argument_parser = argparse.ArgumentParser(description=__doc__)
    cleanup_argument_parser.add_argument('--apply', action='store_true', help='검증한 UI 캐시만 삭제')
    try:
        cleanup_review_cache(WORKFLOW_REPOSITORY_ROOT, apply_cleanup=cleanup_argument_parser.parse_args().apply)
    except BlockingIOError:
        print('검수 빌드 또는 정리가 실행 중이므로 이번 회차를 건너뜁니다.')
