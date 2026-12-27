"""원장 파일 한 건의 관측 결과를 소유 저장소의 로컬 이력에 추가한다."""
import argparse
import getpass
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
import subprocess
from uuid import UUID, uuid4


BEFORE_PHASE = 'before'
TRACE_PHASES = (BEFORE_PHASE, 'submitted', 'offline', 'restart', 'pending', 'conflict', 'verified')


def parse_database_timestamp(value):
    timestamp = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if timestamp.tzinfo is None:
        raise argparse.ArgumentTypeError('DB 수정 시각에 시간대가 필요합니다.')
    return timestamp.astimezone(timezone.utc).isoformat()


def record_edit_observation():
    parser = argparse.ArgumentParser(description=__doc__, epilog='첫 기록의 work_id를 이후 --work-id로 재사용한다.')
    parser.add_argument('owner', choices=['content', 'asset'])
    parser.add_argument('phase', choices=TRACE_PHASES)
    parser.add_argument('path', type=Path, help='소유 원장 파일 경로')
    parser.add_argument('record_id', help='관리 ID 또는 장면 ID')
    parser.add_argument('--work-id', type=UUID)
    parser.add_argument('--db-updated-at', type=parse_database_timestamp)
    for option_name in ('request-id', 'generation', 'revision', 'published-hash', 'server-start', 'db-hash'):
        parser.add_argument('--' + option_name)
    arguments = parser.parse_args()
    if arguments.phase != BEFORE_PHASE and not arguments.work_id:
        parser.error('후속 기록에는 --work-id가 필요합니다.')
    ledger_file_path = arguments.path.resolve()
    root = Path(subprocess.check_output(['git', '-C', str(ledger_file_path.parent),
                                         'rev-parse', '--show-toplevel'], text=True).strip())
    relative_file_path = ledger_file_path.relative_to(root)
    if relative_file_path.parts[0] not in ('ledger', 'sponsorship-ledger'):
        parser.error('소유 저장소의 원장 경로를 지정하세요.')
    git_commit_hash = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root, text=True).strip()
    git_file_date = subprocess.check_output(['git', 'log', '-1', '--format=%cI', git_commit_hash, '--',
                                              str(relative_file_path)], cwd=root, text=True).strip()
    original_file_stat = ledger_file_path.stat() if ledger_file_path.exists() else None
    file_content_hash = hashlib.sha256(ledger_file_path.read_bytes()).hexdigest() if original_file_stat else None
    final_file_stat = ledger_file_path.stat() if ledger_file_path.exists() else None
    # 읽기 자체가 바꾸는 접근 시각은 비교하지 않는다.
    def file_revision_key(file_stat_result):
        if file_stat_result is None:
            return None
        return (file_stat_result.st_dev, file_stat_result.st_ino, file_stat_result.st_size,
                file_stat_result.st_mtime_ns, file_stat_result.st_ctime_ns)

    if file_revision_key(original_file_stat) != file_revision_key(final_file_stat):
        parser.error('관측 도중 파일이 변경되었습니다. 다시 확인하세요.')
    observation = dict(vars(arguments), work_id=str(arguments.work_id or uuid4()),
                       observed_at=datetime.now(timezone.utc).isoformat(), actor=getpass.getuser(),
                       repository=root.name, path=str(relative_file_path), commit=git_commit_hash,
                       git_modified_at=git_file_date or None, sha256=file_content_hash,
                       modified_ns=original_file_stat.st_mtime_ns if original_file_stat else None,
                       modified_at=datetime.fromtimestamp(original_file_stat.st_mtime, timezone.utc).isoformat()
                       if original_file_stat else None)
    history_file_path = root / '.local/ledger-edits' / (observation['work_id'] + '.jsonl')
    if not history_file_path.resolve().is_relative_to(root) or subprocess.run(
            ['git', 'check-ignore', '-q', '--', str(history_file_path)], cwd=root).returncode:
        parser.error('로컬 이력 경로가 저장소 안의 Git 제외 경로인지 확인하세요.')
    if arguments.phase != BEFORE_PHASE:
        if not history_file_path.exists():
            parser.error('해당 저장소에 기준 기록이 없습니다.')
        with history_file_path.open(encoding='utf-8') as previous_observations:
            if not any(entry['phase'] == BEFORE_PHASE and all(entry[key] == observation[key]
                       for key in ('work_id', 'owner', 'record_id', 'path'))
                       for entry in map(json.loads, previous_observations)):
                parser.error('대상 ID와 경로가 일치하는 기준 기록이 없습니다.')
    history_file_path.parent.mkdir(parents=True, exist_ok=True)
    with os.fdopen(os.open(history_file_path, os.O_APPEND | os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW,
                           0o600), 'a', encoding='utf-8') as history_file:
        history_file.write(json.dumps(observation, ensure_ascii=False) + '\n')
        history_file.flush()
        os.fsync(history_file.fileno())
    print(history_file_path)


if __name__ == '__main__':
    record_edit_observation()
