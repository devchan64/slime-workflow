"""Detached SHA-256 backup verification and durable result records."""
from workflow.common.model_backup_contract import (
    BACKUP_JOB_COMPLETED,
    BACKUP_JOB_FAILED,
    BACKUP_JOB_INTERRUPTED,
    BACKUP_JOB_RUNNING,
    BACKUP_JOB_UNKNOWN,
    BACKUP_RESULT_FIELD,
    BACKUP_SYNC_ACTION,
    BACKUP_VERIFY_ACTION,
    DEFAULT_BACKUP_TARGET,
    BACKUP_ACTIONS,
    BACKUP_VERIFICATION_TARGETS,
    WORKER_TARGET_CHOICES,
    LEGACY_BACKUP_TARGET,
    SNAPSHOT_DIRECTORY,
    SNAPSHOT_MANIFEST_TARGET,
)
from workflow.common.model_catalog_ids import current_backup_target
import argparse
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import subprocess
import stat
import sys
import traceback
import uuid
import time

from workflow.common.generation_records import write_record_atomically
from workflow.common.model_backup_service import compare_backup_model

WORKER_LOCK = 'worker.lock'
CURRENT_JOB_FILE = 'current.json'
JOBS_DIRECTORY = 'jobs'
WORKER_MODULE = 'workflow.common.model_backup_verification'
STATUS_FILE = 'status.json'
ROOT = Path(__file__).resolve().parents[2]
STATE_ROOT = ROOT / '.local/hermes/model-backup-verification'


def _is_snapshot_sync(record: dict) -> bool:
    """대상 필드가 없는 초기 동기화 기록은 기본 경로에 저장한 스냅샷이다."""
    return (
        record.get('operation') == BACKUP_SYNC_ACTION
        and record.get('target', DEFAULT_BACKUP_TARGET) == DEFAULT_BACKUP_TARGET
    )


def _job_summary(record: dict) -> dict:
    return {key: record[key] for key in ('job_id', 'model', 'operation', 'target', 'status') if key in record}


def start_backup_job(model, operation=BACKUP_VERIFY_ACTION, *, target=DEFAULT_BACKUP_TARGET, request_id=None, state_root=STATE_ROOT):
    if not isinstance(model, str) or not model or model in ('.', '..') or '/' in model or '\\' in model or '\x00' in model:
        raise ValueError('모델 이름이 올바르지 않습니다.')
    model = current_backup_target(model)
    if operation not in BACKUP_ACTIONS:
        raise ValueError('백업 작업 종류가 올바르지 않습니다.')
    if target not in BACKUP_VERIFICATION_TARGETS or (operation == BACKUP_SYNC_ACTION and target != DEFAULT_BACKUP_TARGET):
        raise ValueError('백업 작업 대상이 올바르지 않습니다.')
    if target == LEGACY_BACKUP_TARGET:
        from workflow.common.model_backup_targets import LEGACY_TARGETS
        if model not in LEGACY_TARGETS:
            raise ValueError('이 모델에는 이전 공유 경로가 등록되지 않았습니다.')
    job_id = request_id if request_id is not None else uuid.uuid4().hex
    if not isinstance(job_id, str) or len(job_id) != 32 or any(char not in '0123456789abcdef' for char in job_id):
        raise ValueError('백업 요청 ID가 올바르지 않습니다.')
    state_root = Path(state_root)
    state_root.mkdir(parents=True, exist_ok=True)
    jobs = state_root / JOBS_DIRECTORY
    jobs.mkdir(exist_ok=True)
    job_path = jobs / (job_id + '.json')

    def existing_result(record):
        if (current_backup_target(record.get('model')), record.get('operation', BACKUP_VERIFY_ACTION), record.get('target', DEFAULT_BACKUP_TARGET)) != (model, operation, target):
            raise ValueError('요청 ID가 다른 백업 작업에 이미 사용됐습니다.')
        return _job_summary(record)
    if job_path.exists():
        return existing_result(read_verification(job_id, state_root=state_root))
    command = [sys.executable, '-m', WORKER_MODULE, '--model', model,
               '--job-id', job_id, '--state-root', str(state_root), '--operation', operation, '--target', target]
    with (state_root / WORKER_LOCK).open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            if job_path.exists():
                return existing_result(read_verification(job_id, state_root=state_root))
            raise ValueError('다른 백업 작업이 진행 중입니다.') from error
        if job_path.exists():
            record = json.loads(job_path.read_text(encoding='utf-8'))
            # 잠금을 확보했으므로 실행 중으로 남은 이전 기록은 응답에서만 중단으로 표시한다.
            if record.get('status') == BACKUP_JOB_RUNNING:
                record['status'] = BACKUP_JOB_INTERRUPTED
            return existing_result(record)
        record = {'job_id': job_id, 'model': model, 'operation': operation, 'target': target, 'status': BACKUP_JOB_RUNNING,
                  'started_at': datetime.now(timezone.utc).isoformat()}
        write_record_atomically(jobs / (job_id + '.json'), record)
        write_record_atomically(state_root / CURRENT_JOB_FILE, {'job_id': job_id})
        try:
            with (state_root / 'worker.log').open('ab') as log:
                subprocess.Popen([*command, '--status-path', str(state_root / STATUS_FILE), '--lock-fd', str(lock.fileno())],
                                 cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                                 start_new_session=True, pass_fds=(lock.fileno(),))
        except BaseException:
            record['status'] = BACKUP_JOB_FAILED
            record['error'] = '검증 작업을 시작하지 못했습니다.'
            write_record_atomically(jobs / (job_id + '.json'), record)
            raise
    return {'job_id': job_id, 'status': BACKUP_JOB_RUNNING, 'model': model, 'operation': operation, 'target': target}


def start_verification(model, *, target=DEFAULT_BACKUP_TARGET, request_id=None, state_root=STATE_ROOT):
    return start_backup_job(model, BACKUP_VERIFY_ACTION, target=target, request_id=request_id, state_root=state_root)


def resume_backup_job(job_id, *, state_root=STATE_ROOT, config_path=None):
    """기존 사본은 보존하고 잠금을 얻은 뒤 작업 신원과 재개 가능 상태를 다시 검사한다."""
    state_root = Path(state_root)
    existing = read_verification(job_id, state_root=state_root)
    snapshot_sync = _is_snapshot_sync(existing)
    if snapshot_sync and existing.get('status') in (BACKUP_JOB_RUNNING, BACKUP_JOB_COMPLETED):
        return _job_summary(existing)
    if not snapshot_sync or existing.get('status') not in (BACKUP_JOB_INTERRUPTED, BACKUP_JOB_FAILED):
        raise ValueError('중단되거나 실패한 스냅샷 백업만 재개할 수 있습니다.')
    model = existing.get('model')
    if not isinstance(model, str) or not model or model in ('.', '..') or '/' in model or '\\' in model or '\x00' in model:
        raise ValueError('백업 모델 이름이 올바르지 않습니다.')
    from workflow.common.model_backup_service import read_backup_roots
    if config_path is not None:
        config_path = Path(config_path).resolve(strict=True)
    _, backup, _ = read_backup_roots(config_path) if config_path is not None else read_backup_roots()
    parent = backup / SNAPSHOT_DIRECTORY / model
    pending, final = parent / ('.pending-' + job_id), parent / job_id
    if (parent.parent.is_symlink() or parent.is_symlink() or pending.is_symlink()
            or not pending.is_dir() or final.exists() or final.is_symlink()):
        raise ValueError('재개할 미완료 스냅샷을 확인할 수 없습니다.')
    with (state_root / WORKER_LOCK).open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise ValueError('다른 백업 작업이 진행 중입니다.') from error
        path = state_root/JOBS_DIRECTORY/(job_id+'.json')
        current = json.loads(path.read_text(encoding='utf-8'))
        if (
            current.get('job_id') != job_id
            or current.get('model') != model
            or not _is_snapshot_sync(current)
            or current.get('status') not in (BACKUP_JOB_RUNNING, BACKUP_JOB_INTERRUPTED, BACKUP_JOB_FAILED)
        ):
            raise ValueError('재개할 백업 기록이 변경됐습니다.')
        history = current.get('attempt_history', [])
        if not isinstance(history, list) or len(history) >= 100:
            raise ValueError('백업 시도 기록을 확인할 수 없습니다.')
        previous = {key: current[key] for key in ('status', 'started_at', 'finished_at', 'stage', 'error') if key in current}
        if previous.get('status') == BACKUP_JOB_RUNNING:
            previous['status'] = BACKUP_JOB_INTERRUPTED
        history = [*history, previous]
        record = {'job_id': job_id, 'model': model, 'operation': BACKUP_SYNC_ACTION, 'target': DEFAULT_BACKUP_TARGET,
                  'status': BACKUP_JOB_RUNNING, 'started_at': datetime.now(timezone.utc).isoformat(), 'attempt_history': history}
        write_record_atomically(path, record)
        write_record_atomically(state_root/CURRENT_JOB_FILE, {'job_id': job_id})
        command = [sys.executable, '-m', WORKER_MODULE, '--model', model,
                   '--job-id', job_id, '--state-root', str(state_root), '--operation', BACKUP_SYNC_ACTION, '--target', DEFAULT_BACKUP_TARGET,
                   '--status-path', str(state_root/STATUS_FILE), '--lock-fd', str(lock.fileno()), '--resume']
        if config_path is not None:
            command.extend(['--config-path', str(config_path)])
        try:
            with (state_root/'worker.log').open('ab') as log:
                subprocess.Popen(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                                 start_new_session=True, pass_fds=(lock.fileno(),))
        except BaseException:
            record.update(status=BACKUP_JOB_FAILED, error='백업 재개 작업을 시작하지 못했습니다.')
            write_record_atomically(path, record)
            raise
    return {'job_id': job_id, 'status': BACKUP_JOB_RUNNING, 'model': model, 'operation': BACKUP_SYNC_ACTION, 'target': DEFAULT_BACKUP_TARGET}



def _read_job_record(path, job_id):
    """Read one bounded regular job file without following a replacement link."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size > 64 * 1024 * 1024:
            raise ValueError('백업 작업 기록 형식 오류')
        record = json.load(stream)
        after = os.fstat(stream.fileno())
    identity = lambda item: (item.st_dev, item.st_ino, item.st_size, item.st_mtime_ns, item.st_ctime_ns)
    if (identity(before) != identity(after) or not isinstance(record, dict)
            or record.get('job_id') != job_id or not isinstance(record.get('status'), str)):
        raise ValueError('백업 작업 기록 형식 오류')
    return record

def read_verification(job_id, *, state_root=STATE_ROOT):
    if not isinstance(job_id, str) or len(job_id) != 32 or any(char not in '0123456789abcdef' for char in job_id):
        raise ValueError('검증 작업 ID가 올바르지 않습니다.')
    path = Path(state_root) / JOBS_DIRECTORY / (job_id + '.json')
    try:
        record = _read_job_record(path, job_id)
    except FileNotFoundError:
        raise ValueError('검증 작업을 찾을 수 없습니다.') from None
    if record.get('status') == BACKUP_JOB_RUNNING:
        try:
            with (Path(state_root) / WORKER_LOCK).open('a') as lock:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    # Another worker owns the lock. Read its identity after
                    # observing the lock; an unrelated owner cannot prove this
                    # job is interrupted during a concurrent handoff.
                    latest = _read_job_record(path, job_id)
                    record = latest
                    if record.get('status') == BACKUP_JOB_RUNNING:
                        current = json.loads((Path(state_root) / CURRENT_JOB_FILE).read_text(encoding='utf-8'))
                        if not isinstance(current, dict) or current.get('job_id') != job_id:
                            record['status'] = BACKUP_JOB_UNKNOWN
                else:
                    # A worker may have finished after the initial read. Hold
                    # the lock while re-reading so a new worker cannot start.
                    latest = _read_job_record(path, job_id)
                    record = latest
                    if record.get('status') == BACKUP_JOB_RUNNING:
                        record['status'] = BACKUP_JOB_INTERRUPTED
        except (OSError, ValueError, TypeError):
            record['status'] = BACKUP_JOB_UNKNOWN
    if record.get('status') == BACKUP_JOB_COMPLETED and record.get('operation') == BACKUP_SYNC_ACTION:
        result = record.get(BACKUP_RESULT_FIELD)
        if isinstance(result, dict) and type(result.get('bytes')) is int and result['bytes'] >= 0:
            record['bytes'] = record['total_bytes'] = result['bytes']
    return record


def list_verifications(*, state_root=STATE_ROOT, limit=20):
    jobs = Path(state_root) / JOBS_DIRECTORY
    if not jobs.exists():
        return []
    def observed_mtime(path):
        try:
            return path.lstat().st_mtime_ns
        except OSError:
            return 0
    paths = sorted(jobs.glob('*.json'), key=observed_mtime, reverse=True)
    records = []
    for path in paths[:limit]:
        try:
            record = read_verification(path.stem, state_root=state_root)
            if 'model' in record:
                record['model'] = current_backup_target(record['model'])
            records.append({key: value for key, value in record.items() if key != BACKUP_RESULT_FIELD})
        except (OSError, ValueError, json.JSONDecodeError):
            records.append({'job_id': path.stem, 'status': BACKUP_JOB_UNKNOWN})
    return records


def run_worker():
    parser = argparse.ArgumentParser()
    parser.add_argument('--model', required=True)
    parser.add_argument('--job-id', required=True)
    parser.add_argument('--state-root', type=Path, required=True)
    parser.add_argument('--status-path', type=Path, required=True)
    parser.add_argument('--lock-fd', type=int, required=True)
    parser.add_argument('--operation', choices=BACKUP_ACTIONS, default=BACKUP_VERIFY_ACTION)
    parser.add_argument('--target', choices=WORKER_TARGET_CHOICES, default=DEFAULT_BACKUP_TARGET)
    parser.add_argument('--resume', action='store_true')
    parser.add_argument('--config-path', type=Path)
    args = parser.parse_args()
    job_path = args.state_root / JOBS_DIRECTORY / (args.job_id + '.json')
    job_path.parent.mkdir(parents=True, exist_ok=True)
    if args.resume:
        if args.operation != BACKUP_SYNC_ACTION or args.target != DEFAULT_BACKUP_TARGET:
            raise ValueError('스냅샷 백업만 재개할 수 있습니다.')
        record = json.loads(job_path.read_text(encoding='utf-8'))
        if (record.get('job_id'), record.get('model'), record.get('operation'), record.get('status')) != (args.job_id, args.model, BACKUP_SYNC_ACTION, BACKUP_JOB_RUNNING):
            raise ValueError('백업 재개 작업 기록이 일치하지 않습니다.')
    else:
        record = {'job_id': args.job_id, 'model': args.model, 'operation': args.operation, 'target': args.target, 'status': BACKUP_JOB_RUNNING,
                  'started_at': datetime.now(timezone.utc).isoformat()}
    with os.fdopen(args.lock_fd, 'a'):
        try:
            write_record_atomically(job_path, record)
            last_update = [0.0]
            def report_scan(stage, path, done, total):
                now = time.monotonic()
                if now - last_update[0] >= 1:
                    record.update(stage=stage, current_file=path, file_bytes=done, file_total_bytes=total)
                    write_record_atomically(job_path, record)
                    last_update[0] = now
            if args.operation == BACKUP_SYNC_ACTION:
                from workflow.common.model_backup_sync import sync_snapshot
                from workflow.common.model_backup_metadata import model_metadata
                try:
                    model_info = model_metadata(args.model, **({'config_path': args.config_path} if args.config_path is not None else {}))
                except (OSError, ValueError, TypeError, KeyError, ImportError):
                    model_info = {'state': 'unavailable'}
                def report_progress(done, total, path):
                    now = time.monotonic()
                    if now - last_update[0] >= 1:
                        record.pop('file_bytes', None)
                        record.pop('file_total_bytes', None)
                        record.update(stage='스냅샷 복사', bytes=done, total_bytes=total, current_file=path)
                        write_record_atomically(job_path, record)
                        last_update[0] = now
                options = {'resume': True} if args.resume else {}
                if args.config_path is not None:
                    from workflow.common.model_backup_service import read_backup_roots
                    options['roots'] = read_backup_roots(args.config_path)
                result = sync_snapshot(args.model, args.job_id, progress=report_progress, model_info=model_info,
                                       phase=report_scan, **options)
                record.update(bytes=result['bytes'], total_bytes=result['bytes'])
            else:
                if args.target == SNAPSHOT_MANIFEST_TARGET:
                    from workflow.common.model_backup_service import verify_snapshot_manifest
                    result = verify_snapshot_manifest(args.model, progress=report_scan)
                else:
                    result = compare_backup_model(args.model, hash_content=True, target=args.target, progress=report_scan)
            record.pop('file_bytes', None)
            record.pop('file_total_bytes', None)
            record.pop('current_file', None)
            record.update(status=BACKUP_JOB_COMPLETED, stage='완료', result=result)
        except BaseException as error:
            traceback.print_exc()
            record.update(status=BACKUP_JOB_FAILED, error=str(error))
        record['finished_at'] = datetime.now(timezone.utc).isoformat()
        write_record_atomically(job_path, record)
        write_record_atomically(args.status_path, {'status': record['status']})


if __name__ == '__main__':
    run_worker()
