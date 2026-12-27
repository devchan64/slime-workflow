"""작업공간 임시 자료의 수동 검토 목록만 출력한다. 파일을 변경하지 않는다."""
import json
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from workflow.common.ui_bundle_contract import (
    BUNDLE_DIRECTORY,
    BUNDLE_KIND,
    MANIFEST_FILENAME,
    SNAPSHOT_SOURCE_FILENAME,
)
from workflow.common.gpu_job_contract import HERMES_SERVICE_NAME, WORKER_COMMAND_FILENAME, WORKER_COMPLETED_STATE, WORKER_STATUS_FILENAME
from workflow.common.generation_storage import GENERATION_SERVICE_NAMES, ARCHIVED_HISTORY_NAMES, legacy_generation_paths


def read_temporary_record(current_record_path):
    if current_record_path.is_symlink() or not current_record_path.is_file():
        raise ValueError('기록 누락 또는 링크')
    current_record_data = json.loads(current_record_path.read_text())
    if not isinstance(current_record_data, dict):
        raise ValueError('기록 형식 오류')
    return current_record_data


def list_physical_directories(current_parent_path):
    if current_parent_path.resolve() != current_parent_path or not current_parent_path.is_dir():
        return
    for current_child_path in current_parent_path.iterdir():
        if not current_child_path.is_symlink() and current_child_path.is_dir() and not current_child_path.is_mount():
            yield current_child_path


def review_bundle_candidates(current_bundle_root, protected_bundle_paths, current_time_value):
    # manifest는 빌드 종료 시 기록된다. 복사본은 스냅샷 기록 시각도 확인한다.
    completed_review_runs = []
    for current_run_path in list_physical_directories(current_bundle_root):
        if not re.fullmatch(r'\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d-(?:[a-zA-Z0-9]{6}|[a-f0-9]{12})', current_run_path.name):
            continue
        current_bundle_path = current_run_path/BUNDLE_DIRECTORY
        current_manifest_path = current_bundle_path/MANIFEST_FILENAME
        if current_bundle_path.is_symlink() or current_bundle_path.is_mount():
            continue
        try:
            current_manifest_data = read_temporary_record(current_manifest_path)
            if current_manifest_data.get('kind') != BUNDLE_KIND or not current_manifest_data.get('files'):
                continue
            current_completion_time = current_manifest_path.stat().st_mtime
            if current_bundle_root.name == BUNDLE_DIRECTORY:
                current_source_path = current_run_path/SNAPSHOT_SOURCE_FILENAME
                if read_temporary_record(current_source_path).get('snapshotBundle') != str(current_bundle_path):
                    continue
                current_completion_time = max(current_completion_time, current_source_path.stat().st_mtime)
            completed_review_runs.append((current_completion_time, current_bundle_path))
        except (OSError, ValueError):
            continue
    for current_completion_time, current_bundle_path in sorted(completed_review_runs, reverse=True)[3:]:
        if current_bundle_path not in protected_bundle_paths and current_time_value - current_completion_time >= 48 * 3600:
            yield 'UI 참조 확인', current_bundle_path


def completed_hermes_workspace(current_job_path, current_time_value):
    current_job_status = read_temporary_record(current_job_path/WORKER_STATUS_FILENAME)
    if current_job_status.get('status') != WORKER_COMPLETED_STATE or current_job_status.get('exit_code') != 0:
        return False
    if 'completed_at' in current_job_status:
        current_end_time = datetime.fromisoformat(current_job_status['completed_at'].replace('Z', '+00:00'))
        if not current_end_time.tzinfo:
            return False
        completion_time_value = current_end_time.timestamp()
    else:
        # 과거 상주 실행기는 완료 시각이 없어 최종 상태와 결과 중 늦은 시각부터 센다.
        completion_time_value = max((current_job_path/current_record_name).stat().st_mtime
                                    for current_record_name in (WORKER_STATUS_FILENAME, 'result.json'))
    return current_time_value - completion_time_value >= 7 * 86400


def collect_review_candidates(workflow_repository_root, current_time_value):
    workflow_temporary_root = workflow_repository_root/'.tmp'
    frontend_temporary_root = workflow_repository_root.parent/'slime-frontend/.tmp'
    snapshot_bundle_root = workflow_temporary_root/BUNDLE_DIRECTORY
    try:
        if snapshot_bundle_root.resolve() != snapshot_bundle_root:
            raise ValueError('검수 경로 링크')
        latest_review_record = read_temporary_record(snapshot_bundle_root/'latest.json')
        protected_bundle_paths = set()
        for current_record_key, current_bundle_root in [('sourceBundle', frontend_temporary_root), ('snapshotBundle', snapshot_bundle_root)]:
            current_bundle_path = Path(latest_review_record[current_record_key])
            if (current_bundle_path.parent.parent != current_bundle_root or current_bundle_path.name != BUNDLE_DIRECTORY
                    or current_bundle_path.resolve() != current_bundle_path
                    or read_temporary_record(current_bundle_path/MANIFEST_FILENAME).get('kind') != BUNDLE_KIND):
                raise ValueError('현재 번들 확인 실패')
            protected_bundle_paths.add(current_bundle_path)
    except (OSError, ValueError, KeyError, TypeError) as current_record_error:
        print('UI 검토 보류', current_record_error)
    else:
        for current_bundle_root in (frontend_temporary_root, snapshot_bundle_root):
            yield from review_bundle_candidates(current_bundle_root, protected_bundle_paths, current_time_value)

    workflow_test_root = workflow_temporary_root/'test'
    for current_job_path in list_physical_directories(workflow_test_root/HERMES_SERVICE_NAME/'jobs'):
        try:
            if completed_hermes_workspace(current_job_path, current_time_value):
                yield 'Hermes 변경·재개 확인', current_job_path
        except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError):
            continue
    protected_job_roots = {legacy_generation_paths(workflow_repository_root, current_service_name)[0]
                           for current_service_name in GENERATION_SERVICE_NAMES + ARCHIVED_HISTORY_NAMES}
    for current_experiment_root in list_physical_directories(workflow_test_root):
        if current_experiment_root in protected_job_roots or current_experiment_root.name == HERMES_SERVICE_NAME:
            continue
        for current_run_path in list_physical_directories(current_experiment_root):
            if any((current_run_path/current_file_name).exists() for current_file_name in ('request.json', WORKER_STATUS_FILENAME, WORKER_COMMAND_FILENAME)):
                continue
            if re.fullmatch(r'\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d', current_run_path.name):
                if current_time_value - current_run_path.stat().st_mtime >= 30 * 86400:
                    yield '실험 보존 검토', current_run_path


if __name__ == '__main__':
    review_category_counts = Counter()
    print('수동 검토 목록입니다. 활성 상태, 파일 해시 및 미반영 변경은 별도 확인하세요.')
    for review_category_name, review_candidate_path in collect_review_candidates(
            Path(__file__).resolve().parents[1], datetime.now(timezone.utc).timestamp()):
        print(review_category_name, review_candidate_path, sep='\t')
        review_category_counts[review_category_name] += 1
    print('검토 건수', dict(review_category_counts))
