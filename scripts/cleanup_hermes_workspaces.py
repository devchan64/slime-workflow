"""완료 후 7일이 지난 Hermes 작업의 재현 가능한 workspace 사본만 정리한다."""
import argparse
from contextlib import ExitStack
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import time

WORKFLOW_REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WORKFLOW_REPOSITORY_ROOT))
from scripts.hermes_workspace_archive import archive_and_verify_workspace, restore_workspace_copy
from scripts.review_tmp_usage import completed_hermes_workspace, list_physical_directories, read_temporary_record
from workflow.common.gpu_job_contract import WORKER_RESUME_LOCK_FILENAME
from workflow.domains.hermes_agent.direct_workspace import DIRECT_WORKSPACE_SCOPE, REPOSITORIES
from workflow.domains.hermes_agent.live_instruction_runtime import LIVE_INSTRUCTION_APPLIED
from workflow.domains.hermes_agent.session_contract import CHAT_REQUEST_CANCELLED, CHAT_REQUEST_DISPATCHED
from workflow.domains.hermes_agent.workspace_config import resolve_workspace
from workflow.domains.hermes_agent.workspace_snapshot import (
    MULTIPLE_REPOSITORY_MODE, WORKSPACE_RULES_FILENAME, run_snapshot_git_command,
)

HERMES_JOB_IDENTIFIER = re.compile(r'\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d-[a-f0-9]{8}')


def read_workspace_git(current_repository_path, *current_git_arguments):
    return run_snapshot_git_command(current_repository_path, [
        '--no-optional-locks', '--no-replace-objects', '-c', 'core.fsmonitor=false',
        '-c', 'core.hooksPath=/dev/null', *current_git_arguments])


def read_workspace_tree(current_repository_path, current_revision_name):
    current_tree_entries = {}
    for current_tree_line in read_workspace_git(current_repository_path, 'ls-tree', '-rz', current_revision_name).split(b'\0'):
        if current_tree_line:
            current_file_info, current_relative_name = current_tree_line.split(b'\t', 1)
            current_file_mode, current_object_type, current_object_hash = current_file_info.split()
            if current_object_type != b'blob':
                raise ValueError('하위 저장소 확인 필요')
            current_tree_entries[os.fsdecode(current_relative_name)] = (current_file_mode, current_object_hash)
    return current_tree_entries


def verify_workspace_records(current_job_path, current_time_value):
    if not completed_hermes_workspace(current_job_path, current_time_value):
        raise ValueError('완료 시각 또는 상태')
    for current_entry_path in current_job_path.iterdir():
        if current_entry_path.name != WORKER_RESUME_LOCK_FILENAME and re.search(
                r'keep|pin|hold|pending|resume|retry|pause|cancel|requeue', current_entry_path.name, re.I):
            raise ValueError('보존 또는 재개 표시')
    current_job_result = read_temporary_record(current_job_path/'result.json')
    current_baseline_record = read_temporary_record(current_job_path/'baseline.json')
    current_change_path = current_job_path/'change.diff'
    if (current_job_result.get('partial') is not False or current_job_result.get('agent_exit_code') != 0
            or current_job_result['verification']['status'] not in ('passed', 'not_requested')
            or current_job_result['baseline'] != current_baseline_record
            or not re.fullmatch('[0-9a-f]{40}', current_baseline_record['baseline_commit'])
            or not stat.S_ISREG(current_change_path.lstat().st_mode)
            or current_change_path.stat().st_size != current_job_result['diff_bytes']):
        raise ValueError('부분 완료 또는 기록 불일치')
    for current_job_record in (current_job_result, read_temporary_record(current_job_path/'status.json'),
                               read_temporary_record(current_job_path/'request.json')):
        if any(value for key, value in current_job_record.items() if re.search('resume|retry|pending|requeue', key)):
            raise ValueError('재개 또는 대기 기록')
    current_event_path = current_job_path/'hermes-events.jsonl'
    if current_event_path.exists():
        if not stat.S_ISREG(current_event_path.lstat().st_mode):
            raise ValueError('이벤트 기록 경로 오류')
        with current_event_path.open('rb') as current_event_stream:
            if any(b'HERMES_IMAGE_PROPOSAL' in current_event_line for current_event_line in current_event_stream):
                raise ValueError('이미지 제안의 참조 사본')
    return current_baseline_record, current_change_path.read_bytes()


def check_pending_work(workflow_repository_root, current_job_path):
    current_queue_path = workflow_repository_root/'.tmp/gpu-queue'
    for current_ticket_root in (current_queue_path, current_queue_path/'active'):
        for current_ticket_path in current_ticket_root.glob('*.json'):
            if current_job_path.name in str(read_temporary_record(current_ticket_path).get('path', '')):
                raise ValueError('실행 또는 재개 대기열')
    current_job_request = read_temporary_record(current_job_path/'request.json')
    current_session_id = (current_job_request.get('context') or {}).get('session_id') or current_job_request.get('report_session_id')
    if current_session_id:
        if not re.fullmatch('[0-9a-f]{32}', current_session_id):
            raise ValueError('세션 확인 필요')
        current_session_root = workflow_repository_root/'.local/hermes-agent/sessions'
        current_session_path = current_session_root/(current_session_id+'.json')
        if not current_session_path.exists():
            current_session_path = current_session_path.with_suffix('.archived')
        current_session_record = read_temporary_record(current_session_path)
        if any(item.get('job_id') == current_job_path.name and item.get('state') != LIVE_INSTRUCTION_APPLIED
               for item in current_session_record.get('live_instructions', [])):
            raise ValueError('미처리 지시')
        if any(item.get('state') not in (CHAT_REQUEST_DISPATCHED, CHAT_REQUEST_CANCELLED)
               and current_job_path.name in json.dumps(item)
               for item in current_session_record.get('chat_queue', [])):
            raise ValueError('세션 대기열')



def inspect_workspace_files(current_workspace_path):
    if (current_workspace_path.resolve(strict=True) != current_workspace_path
            or not (current_workspace_path/'.git').is_dir()):
        raise ValueError('사본 경로 확인 필요')
    for current_mount_line in Path('/proc/self/mountinfo').read_text().splitlines():
        if Path(current_mount_line.split()[4].replace('\\040', ' ')).is_relative_to(current_workspace_path):
            raise ValueError('마운트된 작업 공간')
    current_file_states = {}
    for current_file_path in (current_workspace_path, *current_workspace_path.rglob('*')):
        current_file_stat = current_file_path.lstat()
        if not (stat.S_ISDIR(current_file_stat.st_mode) or
                (stat.S_ISREG(current_file_stat.st_mode) and current_file_stat.st_nlink == 1)):
            raise ValueError('링크 또는 특수 파일')
        current_file_states[current_file_path] = (current_file_stat.st_ino, current_file_stat.st_ctime_ns,
                                                  current_file_stat.st_blocks * 512)
    return current_file_states


def verify_workspace_changes(workflow_repository_root, current_workspace_path, current_baseline_record, current_diff_bytes):
    current_commit_name = current_baseline_record['baseline_commit']
    if read_workspace_git(current_workspace_path, 'rev-parse', '--show-toplevel').strip() != os.fsencode(current_workspace_path):
        raise ValueError('독립 작업 저장소 확인 필요')
    if (read_workspace_git(current_workspace_path, 'rev-parse', 'HEAD').strip().decode() != current_commit_name
            or read_workspace_git(current_workspace_path, 'rev-list', '--all', '--count').strip() != b'1'
            or read_workspace_git(current_workspace_path, 'diff', '--cached', '--binary', '--no-ext-diff',
                                  current_commit_name, '--') != current_diff_bytes):
        raise ValueError('기준 커밋 또는 저장 패치 불일치')
    current_direct_mode = current_baseline_record.get('execution_scope') == DIRECT_WORKSPACE_SCOPE
    current_multi_mode = current_baseline_record.get('workspace_mode') == MULTIPLE_REPOSITORY_MODE
    current_source_root = resolve_workspace(workflow_repository_root) if current_multi_mode else workflow_repository_root
    if current_multi_mode and current_source_root == workflow_repository_root:
        raise ValueError('다중 저장소 위치 확인 필요')
    current_baseline_tree = read_workspace_tree(current_workspace_path, current_commit_name)
    current_index_tree = {}
    for current_index_line in read_workspace_git(current_workspace_path, 'ls-files', '--stage', '-z').split(b'\0'):
        if current_index_line:
            current_file_info, current_relative_name = current_index_line.split(b'\t', 1)
            current_file_mode, current_object_hash, current_stage_number = current_file_info.split()
            if current_stage_number != b'0':
                raise ValueError('병합되지 않은 파일')
            current_index_tree[os.fsdecode(current_relative_name)] = (current_file_mode, current_object_hash)
    # 직접 작업 모드는 실제 저장소를 마운트한다. 사본에는 제어용 빈 파일만 허용한다.
    if current_direct_mode:
        for current_entry_path in current_workspace_path.rglob('*'):
            if current_entry_path.relative_to(current_workspace_path).parts[0] == '.git' or current_entry_path.is_dir():
                continue
            if current_entry_path != current_workspace_path/WORKSPACE_RULES_FILENAME or current_entry_path.stat().st_size:
                raise ValueError('제어 폴더에 별도 파일 존재')
    else:
        if (current_baseline_record.get('execution_scope') is not None
                or read_workspace_git(current_workspace_path, 'diff-files', '--name-only', '--no-ext-diff')
                or read_workspace_git(current_workspace_path, 'ls-files', '--others', '-z')):
            raise ValueError('미반영·미추적·무시 파일 존재')
    # 복사 당시 미커밋 파일까지 모두 보존한다. 변경분은 실제 저장소 HEAD와 일치해야 한다.
    current_head_entries = {}
    current_repo_names = {Path(name).parts[0] for name in current_baseline_tree.keys() | current_index_tree.keys()} if current_multi_mode else {''}
    for current_repo_name in current_repo_names:
        if current_multi_mode and current_repo_name == WORKSPACE_RULES_FILENAME:
            current_guide_bytes = (current_source_root/WORKSPACE_RULES_FILENAME).read_bytes()
            current_guide_hash = hashlib.sha1(b'blob %d\0' % len(current_guide_bytes) + current_guide_bytes).hexdigest().encode()
            current_head_entries[WORKSPACE_RULES_FILENAME] = (b'100644', current_guide_hash)
            continue
        if current_multi_mode and current_repo_name not in REPOSITORIES:
            raise ValueError('미등록 저장소')
        current_repo_path = current_source_root/current_repo_name
        if current_repo_path.resolve(strict=True) != current_repo_path or not (current_repo_path/'.git').is_dir():
            raise ValueError('원본 저장소 경로 불일치')
        current_head_entries.update({str(Path(current_repo_name)/name): entry for name, entry in
                                     read_workspace_tree(current_repo_path, 'HEAD').items()})
    # 기준 사본 고유 파일은 별도로 보관한다. 작업에서 생긴 변경은 여전히 실제 반영을 요구한다.
    for current_relative_name in current_baseline_tree.keys() | current_index_tree.keys():
        current_index_entry = current_index_tree.get(current_relative_name)
        if current_index_entry != current_baseline_tree.get(current_relative_name) and current_index_entry != current_head_entries.get(current_relative_name):
            raise ValueError('실제 저장소에 반영되지 않은 패치')


def cleanup_hermes_workspaces(workflow_repository_root, *, apply_cleanup=False, selected_job_names=None):
    current_jobs_root = workflow_repository_root/'.tmp/test/hermes-agent/jobs'
    current_time_value = time.time()
    selected_workspace_paths = []
    if current_jobs_root.resolve() != current_jobs_root:
        raise ValueError('작업 루트 링크')
    for current_job_path in list_physical_directories(current_jobs_root):
        if selected_job_names is not None and current_job_path.name not in selected_job_names:
            continue
        current_workspace_path = current_job_path/'workspace'
        if not HERMES_JOB_IDENTIFIER.fullmatch(current_job_path.name) or not current_workspace_path.is_dir():
            continue
        try:
            if not completed_hermes_workspace(current_job_path, current_time_value):
                continue
            with ExitStack() as current_lock_stack:
                def acquire_cleanup_lock(current_lock_path):
                    current_lock_file = current_lock_stack.enter_context(os.fdopen(os.open(
                        current_lock_path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb'))
                    if not stat.S_ISREG(os.fstat(current_lock_file.fileno()).st_mode):
                        raise ValueError('잠금 파일 확인 필요')
                    fcntl.flock(current_lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)

                current_job_records = verify_workspace_records(current_job_path, current_time_value)
                check_pending_work(workflow_repository_root, current_job_path)
                acquire_cleanup_lock(current_job_path/'execution.lock')
                current_file_states = inspect_workspace_files(current_workspace_path)
                verify_workspace_changes(workflow_repository_root, current_workspace_path, *current_job_records)
                if read_workspace_git(current_workspace_path, 'fsck', '--no-reflogs', '--unreachable', '--no-progress'):
                    raise ValueError('사본에 복구할 Git 객체 존재')
                if apply_cleanup and not os.path.lexists(current_job_path/WORKER_RESUME_LOCK_FILENAME):
                    # 재개 요청이 잠금 확인과 삭제 사이에 들어오지 못하도록 실행기와 같은 잠금을 잡는다.
                    from workflow.common.gpu_job_queue import open_gpu_resume_lock
                    current_resume_lock = current_lock_stack.enter_context(open_gpu_resume_lock(current_job_path))
                    fcntl.flock(current_resume_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                elif os.path.lexists(current_job_path/WORKER_RESUME_LOCK_FILENAME):
                    acquire_cleanup_lock(current_job_path/WORKER_RESUME_LOCK_FILENAME)
                if apply_cleanup:
                    archive_and_verify_workspace(workflow_repository_root, current_workspace_path,
                                                 current_file_states, current_job_records[0])
                acquire_cleanup_lock(current_jobs_root/'.service.lock')
                check_pending_work(workflow_repository_root, current_job_path)
                if (verify_workspace_records(current_job_path, current_time_value) != current_job_records
                        or inspect_workspace_files(current_workspace_path) != current_file_states):
                    raise ValueError('작업 상태 변경')
                print('사본 정리' if apply_cleanup else '사본 후보', current_workspace_path,
                      sum(current_file_state[2] for current_file_state in current_file_states.values()), flush=True)
                if apply_cleanup:
                    # 확인 후 추가된 항목은 삭제하지 않는다. 부분 실패는 서비스 실패로 기록한다.
                    try:
                        for current_entry_path in sorted(current_file_states, reverse=True):
                            if current_entry_path.is_dir():
                                current_entry_path.rmdir()
                            else:
                                current_entry_path.unlink()
                    except OSError as current_cleanup_error:
                        raise RuntimeError(f'사본 정리 실패: {current_entry_path}') from current_cleanup_error
                selected_workspace_paths.append(current_workspace_path)
        except (ValueError, KeyError, TypeError, AttributeError, OSError, subprocess.SubprocessError) as current_check_error:
            print('보존', current_job_path.name, current_check_error, flush=True)
    print('삭제' if apply_cleanup else '예정', len(selected_workspace_paths))
    return selected_workspace_paths


if __name__ == '__main__':
    cleanup_argument_parser = argparse.ArgumentParser(description=__doc__)
    cleanup_mode_group = cleanup_argument_parser.add_mutually_exclusive_group()
    cleanup_mode_group.add_argument('--restore', nargs=2, metavar=('JOB_ID', 'NEW_DIRECTORY'),
                                    help='보관 사본을 새 폴더에 복원')
    cleanup_mode_group.add_argument('--apply', action='store_true', help='검증된 Hermes 작업 사본만 삭제')
    current_command_options = cleanup_argument_parser.parse_args()
    if current_command_options.restore:
        current_job_name, current_restore_target = current_command_options.restore
        restored_manifest = restore_workspace_copy(
            WORKFLOW_REPOSITORY_ROOT, current_job_name, Path(current_restore_target).absolute())
        if restored_manifest.get('revision'):
            print('폐기 파일 제외', len(restored_manifest['revision']['discarded']),
                  '복원 기준 커밋', restored_manifest['baseline']['baseline_commit'])
        print('복원 검증 완료', current_restore_target)
    else:
        cleanup_hermes_workspaces(WORKFLOW_REPOSITORY_ROOT, apply_cleanup=current_command_options.apply)
