"""이력 삭제 시 검증된 종료 작업만 선택한다."""
from workflow.common.generation_cleanup import describe_cleanup_excluding_blocked, delete_generation_job_files, hold_cleanup_preview_guard
from workflow.domains.image.image_generation import MANAGER_HISTORY_LOCK


class SelectiveGenerationCleanup:
    def preview_generation_cleanup(self):
        with hold_cleanup_preview_guard(self.job_storage_root):
            with self.current_request_lock:
                with MANAGER_HISTORY_LOCK:
                    targets = self.list_cleanup_targets()
                return describe_cleanup_excluding_blocked(self.job_storage_root, targets)

    def clear_image_generation_files(self, current_expected_jobs=None):
        with self.current_request_lock, MANAGER_HISTORY_LOCK:
            preview = describe_cleanup_excluding_blocked(self.job_storage_root, self.list_cleanup_targets())
            if current_expected_jobs is not None and current_expected_jobs != preview['jobs']:
                raise ValueError('삭제 대상 또는 상태가 변경되었습니다. 삭제 대상을 다시 확인하세요.')
            if not preview['jobs']:
                raise ValueError('삭제 가능한 종료 작업이 없습니다.')
            targets = [self.job_storage_root / item['path'] for item in preview['jobs']]
            indexes = [self.history_storage_path() / (item['path'] + '.json') for item in preview['jobs']]
            result = delete_generation_job_files(self.job_storage_root, targets, indexes, preview['jobs'])
            if self.current_job_identifier in {item['path'] for item in preview['jobs']}:
                self.current_job_identifier = None
            return {**result, 'skipped_jobs': preview['blocked_jobs']}
