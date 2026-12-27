"""워크플로 서버와 워커를 정지한 상태에서 실행하는 서비스별 이력 이관. 기본은 조회."""
import argparse
from contextlib import ExitStack
import ctypes
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys
import tempfile

WORKFLOW_ROOT_DIRECTORY = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WORKFLOW_ROOT_DIRECTORY))
from workflow.common.generation_storage import (
    ARCHIVED_HISTORY_NAMES, ARCHIVED_QWEN_LAYERED, ARCHIVED_WAN_CONTROL,
    GENERATION_SERVICE_NAMES, HISTORY_DIRECTORY, HISTORY_INDEX, HISTORY_JOBS,
    LEGACY_JOBS_DIRECTORY, MIGRATION_DIRECTORY, PENDING_SUFFIX, legacy_generation_paths,
)
from workflow.common.gpu_job_contract import (
    QUEUE_EXECUTION_LOCK_FILENAME, TERMINAL_WORKER_STATES, WORKER_COMMAND_FILENAME,
    WORKER_REQUEST_FILENAME, WORKER_RESUME_LOCK_FILENAME, WORKER_STATUS_FILENAME,
)
from workflow.common.gpu_chat_admission import hold_gpu_queue_lock

# 과거 이력에는 취소 상태가 canceled로 기록된 작업도 남아 있다.
MIGRATABLE_STATES = (*TERMINAL_WORKER_STATES, 'canceled')
WAN_DIAGNOSTIC_PREFIX = 'diagnostic-'
HISTORY_JOB_PATTERN = re.compile(r'\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d-[a-f0-9]{8}')
HISTORY_SERVICE_NAMES = GENERATION_SERVICE_NAMES + ARCHIVED_HISTORY_NAMES


def move_without_overwrite(source_file_path, target_file_path):
    # Linux renameat2(RENAME_NOREPLACE)로 충돌 시 기존 파일과 디렉터리를 모두 보존한다.
    system_library_handle = ctypes.CDLL(None, use_errno=True)
    if system_library_handle.renameat2(-100, os.fsencode(source_file_path), -100, os.fsencode(target_file_path), 1):
        current_error_code = ctypes.get_errno()
        raise OSError(current_error_code, os.strerror(current_error_code), str(target_file_path))


def validate_physical_path(current_file_path):
    if current_file_path.is_symlink() or current_file_path.resolve() != current_file_path or current_file_path.is_mount():
        raise ValueError(f'링크 또는 마운트 경로: {current_file_path}')


def is_archived_diagnostic(service, path):
    """이전 생성기의 작업 폴더 옆에 보관한 진단 자료는 원래 위치에 남긴다."""
    if service == ARCHIVED_QWEN_LAYERED:
        return path.suffix == '.png' and path.is_file()
    if service == ARCHIVED_WAN_CONTROL:
        return path.name.startswith(WAN_DIAGNOSTIC_PREFIX)
    return False


def collect_history_entries(workflow_root_path, current_service_name):
    legacy_job_root, legacy_index_root = legacy_generation_paths(workflow_root_path, current_service_name)
    selected_history_entries = {}
    for current_root_path, current_entry_type in ((legacy_job_root, HISTORY_JOBS), (legacy_index_root, HISTORY_INDEX)):
        validate_physical_path(current_root_path)
        if not current_root_path.exists():
            continue
        for current_entry_path in sorted(current_root_path.iterdir()):
            validate_physical_path(current_entry_path)
            if current_entry_type == HISTORY_JOBS:
                if is_archived_diagnostic(current_service_name, current_entry_path):
                    continue
                if current_entry_path.name in ('.service.lock', '.submission.lock') and current_entry_path.is_file():
                    continue
                if not HISTORY_JOB_PATTERN.fullmatch(current_entry_path.name):
                    if (current_service_name, current_entry_path.name) in {
                            ('kimodo', 'ollama-rocm-smoke'), ('wan22-animate2', '2026-11-19_amd3170-full')}:
                        continue
                    raise ValueError(f'작업 소유권 확인 필요: {current_entry_path}')
                for current_required_name in (WORKER_REQUEST_FILENAME, WORKER_STATUS_FILENAME):
                    current_required_path = current_entry_path/current_required_name
                    validate_physical_path(current_required_path)
                    if not current_required_path.is_file():
                        raise ValueError(f'작업 기록 누락: {current_required_path}')
                current_job_state = json.loads((current_entry_path/WORKER_STATUS_FILENAME).read_bytes()).get('status')
                if current_job_state not in MIGRATABLE_STATES:
                    raise ValueError(f'종료되지 않은 작업: {current_entry_path}')
            elif current_entry_path.name in ('service.lock', '.reset-marker'):
                if not current_entry_path.is_file():
                    raise ValueError(str(current_entry_path))
            elif (not current_entry_path.is_file() or current_entry_path.suffix != '.json'
                  or not HISTORY_JOB_PATTERN.fullmatch(current_entry_path.stem)
                  or json.loads(current_entry_path.read_bytes()).get('id') != current_entry_path.stem):
                raise ValueError(f'색인 확인 필요: {current_entry_path}')
            selected_history_entries[current_entry_type+'/'+current_entry_path.name] = current_entry_path
    return selected_history_entries


def updated_history_bytes(current_file_path, relative_file_path, legacy_job_root, service_history_root):
    if relative_file_path.parts[0] == HISTORY_INDEX and current_file_path.suffix == '.json':
        current_path_fields = ('job_path', 'path')
        current_job_name = current_file_path.stem
    elif current_file_path.name in (WORKER_COMMAND_FILENAME, 'pose-preprocess.json'):
        current_path_fields = ('command', 'frames')
        current_job_name = relative_file_path.parts[1]
    else:
        return None
    current_file_record = json.loads(current_file_path.read_bytes())
    current_path_suffix = f'/{LEGACY_JOBS_DIRECTORY}/{legacy_job_root.name}/{current_job_name}'
    current_record_changed = False
    for current_field_name in current_path_fields:
        current_field_value = current_file_record.get(current_field_name)
        current_field_items = current_field_value if isinstance(current_field_value, list) else [current_field_value]
        for current_item_index, current_item_value in enumerate(current_field_items):
            if not isinstance(current_item_value, str) or not current_item_value.startswith('/'):
                continue
            previous_root_name, matched_job_path, remaining_file_name = current_item_value.partition(current_path_suffix)
            if not matched_job_path or (remaining_file_name and not remaining_file_name.startswith('/')):
                continue
            if Path(previous_root_name).name != legacy_job_root.parents[2].name or '..' in Path(remaining_file_name).parts:
                raise ValueError(f'작업 경로 확인 필요: {current_file_path}')
            current_field_items[current_item_index] = str(service_history_root/HISTORY_JOBS/current_job_name)+remaining_file_name
            current_record_changed = True
        if current_field_name in current_file_record and not isinstance(current_field_value, list):
            current_file_record[current_field_name] = current_field_items[0]
    if current_record_changed:
        return json.dumps(current_file_record, ensure_ascii=False, indent=2).encode()
    return None


def inventory_history_files(selected_history_entries, legacy_job_root, service_history_root, *, prepare_changes=False):
    current_file_hashes = {}
    current_record_updates = {}
    for current_entry_name, current_entry_path in selected_history_entries.items():
        for current_file_path in (current_entry_path, *current_entry_path.rglob('*')):
            validate_physical_path(current_file_path)
            if current_file_path.is_dir():
                continue
            if not stat.S_ISREG(current_file_path.stat().st_mode):
                raise ValueError(f'특수 파일 확인 필요: {current_file_path}')
            relative_file_path = Path(current_entry_name)/current_file_path.relative_to(current_entry_path)
            updated_file_content = updated_history_bytes(current_file_path, relative_file_path, legacy_job_root,
                                                         service_history_root) if prepare_changes else None
            if updated_file_content is not None:
                current_record_updates[relative_file_path] = updated_file_content
                current_file_hashes[str(relative_file_path)] = hashlib.sha256(updated_file_content).hexdigest()
            else:
                with current_file_path.open('rb') as current_file_stream:
                    current_file_hashes[str(relative_file_path)] = hashlib.file_digest(current_file_stream, 'sha256').hexdigest()
    return current_file_hashes, current_record_updates


def migrate_service_history(workflow_root_path, current_service_name, *, apply_history_move=False):
    legacy_job_root, legacy_index_root = legacy_generation_paths(workflow_root_path, current_service_name)
    generation_history_root = workflow_root_path/HISTORY_DIRECTORY
    service_history_root = generation_history_root/current_service_name
    migration_state_root = generation_history_root/MIGRATION_DIRECTORY
    pending_record_path = migration_state_root/(current_service_name+PENDING_SUFFIX)
    completed_record_path = migration_state_root/(current_service_name+'.json')
    for current_check_path in (generation_history_root, service_history_root, migration_state_root,
                               pending_record_path, completed_record_path):
        validate_physical_path(current_check_path)
    if pending_record_path.exists():
        raise ValueError(f'미완료 이관 확인 필요: {pending_record_path}')
    selected_history_entries = collect_history_entries(workflow_root_path, current_service_name)
    if not selected_history_entries:
        return {'service': current_service_name, 'state': 'already-moved' if service_history_root.exists() else 'empty'}
    if service_history_root.exists() or completed_record_path.exists():
        raise ValueError(f'목적지 충돌: {service_history_root}')
    current_job_names = {val.name for key, val in selected_history_entries.items() if key.startswith(HISTORY_JOBS + '/')}
    current_index_names = {val.stem for key, val in selected_history_entries.items() if key.startswith(HISTORY_INDEX + '/') and val.suffix == '.json'}
    current_move_summary = dict(service=current_service_name, jobs=len(current_job_names), indexes=len(current_index_names),
                                index_only=sorted(current_index_names-current_job_names), state='preview')
    if not apply_history_move:
        return current_move_summary
    generation_history_root.mkdir(mode=0o700, parents=True, exist_ok=True)
    migration_state_root.mkdir(mode=0o700, exist_ok=True)
    current_queue_root = workflow_root_path/'.tmp/gpu-queue'
    validate_physical_path(current_queue_root)
    with ExitStack() as current_lock_stack:
        current_lock_stack.enter_context(hold_gpu_queue_lock(current_queue_root, acquire_without_wait=True))
        if any(current_queue_root.glob('*.json')) or any((current_queue_root/'active').glob('*.json')):
            raise ValueError('GPU 대기 또는 실행 작업이 있습니다.')
        for current_lock_path in [legacy_index_root/'service.lock', legacy_job_root/'.service.lock', legacy_job_root/'.submission.lock',
                                  *legacy_job_root.glob('*/' + QUEUE_EXECUTION_LOCK_FILENAME), *legacy_job_root.glob('*/' + WORKER_RESUME_LOCK_FILENAME)]:
            validate_physical_path(current_lock_path)
            if current_lock_path.is_file():
                current_lock_file = current_lock_stack.enter_context(current_lock_path.open('rb'))
                fcntl.flock(current_lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if any(val.stat().st_dev != generation_history_root.stat().st_dev for val in selected_history_entries.values()):
            raise ValueError('교차 파일시스템 이관은 지원하지 않습니다.')
        expected_file_hashes, current_record_updates = inventory_history_files(
            selected_history_entries, legacy_job_root, service_history_root, prepare_changes=True)
        if selected_history_entries != collect_history_entries(workflow_root_path, current_service_name):
            raise ValueError('작업 목록 변경')
        current_move_summary.update(files=len(expected_file_hashes), updated=len(current_record_updates),
                                    sha256=hashlib.sha256(json.dumps(expected_file_hashes, sort_keys=True).encode()).hexdigest())
        temporary_stage_name = tempfile.mkdtemp(dir=migration_state_root)
        temporary_stage_root = Path(temporary_stage_name)
        staged_service_root = temporary_stage_root/'service'
        # 중단된 프로세스가 남긴 원본은 저널의 staging 경로에서 확인한다.
        for current_subdir_name in (HISTORY_JOBS, HISTORY_INDEX):
            (staged_service_root/current_subdir_name).mkdir(parents=True, mode=0o700)
        for relative_file_path, updated_file_content in current_record_updates.items():
            staged_record_path = temporary_stage_root/'updates'/relative_file_path
            staged_record_path.parent.mkdir(parents=True, exist_ok=True)
            staged_record_path.write_bytes(updated_file_content)
        current_move_summary.update(state='pending', staging=temporary_stage_name, entries=list(selected_history_entries))
        with pending_record_path.open('x') as current_journal_file:
            json.dump(current_move_summary, current_journal_file)
            current_journal_file.flush()
            os.fsync(current_journal_file.fileno())
        moved_history_entries = []
        saved_record_paths = []
        try:
            for current_entry_name, current_entry_path in selected_history_entries.items():
                move_without_overwrite(current_entry_path, staged_service_root/current_entry_name)
                moved_history_entries.append((current_entry_name, current_entry_path))
            for relative_file_path in current_record_updates:
                backup_record_path = temporary_stage_root/'original'/relative_file_path
                backup_record_path.parent.mkdir(parents=True, exist_ok=True)
                move_without_overwrite(staged_service_root/relative_file_path, backup_record_path)
                saved_record_paths.append(relative_file_path)
                move_without_overwrite(temporary_stage_root/'updates'/relative_file_path, staged_service_root/relative_file_path)
            staged_history_entries = {key:staged_service_root/key for key in selected_history_entries}
            if inventory_history_files(staged_history_entries, legacy_job_root, service_history_root)[0] != expected_file_hashes:
                raise ValueError('파일 해시 불일치')
            if collect_history_entries(workflow_root_path, current_service_name):
                raise ValueError('이관 중 기존 경로에 새 기록 발생')
            move_without_overwrite(staged_service_root, service_history_root)
        except BaseException:
            for relative_file_path in reversed(saved_record_paths):
                os.replace(temporary_stage_root/'original'/relative_file_path, staged_service_root/relative_file_path)
            for current_entry_name, current_entry_path in reversed(moved_history_entries):
                move_without_overwrite(staged_service_root/current_entry_name, current_entry_path)
            pending_record_path.unlink()
            raise
        current_move_summary.update(state='completed')
        current_move_summary.pop('staging')
        current_move_summary.pop('entries')
        with completed_record_path.open('x') as current_journal_file:
            json.dump(current_move_summary, current_journal_file, indent=2)
        pending_record_path.unlink()
        # 실패한 역이동은 원본을 포함할 수 있어 자동 정리하지 않는다.
        shutil.rmtree(temporary_stage_root)
    return current_move_summary


if __name__ == '__main__':
    history_argument_parser = argparse.ArgumentParser(description=__doc__)
    history_argument_parser.add_argument('--apply', action='store_true')
    history_argument_parser.add_argument('services', nargs='+', choices=HISTORY_SERVICE_NAMES)
    history_cli_options = history_argument_parser.parse_args()
    for selected_service_name in history_cli_options.services:
        print(json.dumps(migrate_service_history(WORKFLOW_ROOT_DIRECTORY, selected_service_name,
                                                apply_history_move=history_cli_options.apply)), flush=True)
