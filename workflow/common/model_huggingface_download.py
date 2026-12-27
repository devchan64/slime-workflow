"""Hugging Face 다운로드를 기존 캐시·이어받기 동작과 공용 상태에 연결한다."""
import inspect
import logging
import threading
import time
from contextlib import contextmanager
from contextvars import ContextVar
from tqdm.auto import tqdm
from workflow.common.model_download_contract import TRANSFER_STAGE
from workflow.common.model_download_records import track_model_download
from workflow.common.model_huggingface_recovery import ModelRecoveryError

FILE_DOWNLOAD = 'file'
SNAPSHOT_DOWNLOAD = 'snapshot'
MODEL_REPOSITORY = 'model'
BYTE_UNIT = 'B'
RECONSTRUCTION_PREFIX = 'Reconstructing'
_LOCAL_ONLY = ContextVar('model_download_local_only', default=False)


@contextmanager
def local_only_huggingface_downloads():
    """Require Hub calls through this wrapper to use local files only."""
    token = _LOCAL_ONLY.set(True)
    try:
        yield
    finally:
        _LOCAL_ONLY.reset(token)


def _can_recover_partial(options: dict) -> bool:
    """별도 인증이나 강제 다운로드가 필요한 요청은 Hub가 직접 처리한다."""
    return bool(
        options.get('local_dir')
        and not options.get('force_download')
        and not options.get('local_files_only')
        and options.get('token') in (None, False)
        and options.get('repo_type') in (None, MODEL_REPOSITORY)
        and not options.get('headers')
    )


def _reports_file_bytes(operation: str, options: dict) -> bool:
    """스냅샷에서는 파일 개수와 혼동하지 않도록 Hub의 재구성 바이트만 집계한다."""
    if options.get('unit') != BYTE_UNIT:
        return False
    return operation == FILE_DOWNLOAD or str(options.get('desc', '')).startswith(RECONSTRUCTION_PREFIX)


def execute_huggingface_download(current_function_name, current_argument_values, current_keyword_values):
    """사전 조회 실패 시 Hub 호출을 유지하되 검증 지점 손상이 확인되면 복구 오류를 전달한다."""
    from huggingface_hub import hf_hub_download, snapshot_download
    current_keyword_values = dict(current_keyword_values)
    if _LOCAL_ONLY.get():
        current_keyword_values['local_files_only'] = True
    backup_local_root = current_keyword_values.pop('backup_local_dir', None)
    current_download_function = {FILE_DOWNLOAD: hf_hub_download, SNAPSHOT_DOWNLOAD: snapshot_download}[current_function_name]
    current_repo_name = current_keyword_values.get('repo_id', current_argument_values[0] if current_argument_values else '')
    current_file_name = current_keyword_values.get('filename', current_argument_values[1] if len(current_argument_values) > 1 else '')
    current_model_name = str(current_repo_name) + ('/' + str(current_file_name) if current_file_name else '')
    current_record_lock = threading.RLock()
    with track_model_download(current_model_name) as current_download_record:
        current_snapshot_total = None
        current_cached_bytes = 0
        if not current_keyword_values.get('dry_run') and 'dry_run' in inspect.signature(current_download_function).parameters:
            try:
                current_probe_options = dict(current_keyword_values)
                current_probe_options['dry_run'] = True
                current_probe_options.pop('tqdm_class', None)
                current_probe_result = current_download_function(*current_argument_values, **current_probe_options)
                current_probe_records = current_probe_result if isinstance(current_probe_result, list) else [current_probe_result]
                if isinstance(current_probe_records, list) and current_probe_records and all(isinstance(getattr(current_file_record, 'file_size', None), int) and current_file_record.file_size >= 0 for current_file_record in current_probe_records):
                    current_snapshot_total = sum(current_file_record.file_size for current_file_record in current_probe_records)
                    current_cached_bytes = sum(current_file_record.file_size for current_file_record in current_probe_records if current_file_record.is_cached and not current_file_record.will_download)
                    current_download_record.update(stage=TRANSFER_STAGE, bytes=current_cached_bytes, total_bytes=current_snapshot_total, resumed_bytes=None)
                    if _can_recover_partial(current_keyword_values):
                        from workflow.common.model_huggingface_recovery import recover_huggingface_partial

                        def report_file_resume(resumed_bytes):
                            if current_function_name == FILE_DOWNLOAD:
                                current_download_record.update(bytes=resumed_bytes, resumed_bytes=resumed_bytes)

                        recovery_options = {'resume_report_callback': report_file_resume}
                        if backup_local_root is not None:
                            recovery_options['backup_local_root'] = backup_local_root
                        for file_record in current_probe_records:
                            if not file_record.will_download:
                                continue
                            try:
                                if recover_huggingface_partial(
                                    current_repo_name, file_record.commit_hash, current_keyword_values['local_dir'],
                                    file_record, current_keyword_values.get('endpoint'), **recovery_options,
                                ):
                                    current_cached_bytes += file_record.file_size
                                    current_download_record.update(bytes=current_cached_bytes)
                            except ModelRecoveryError:
                                raise
                            except Exception as error:
                                logging.getLogger(__name__).warning(
                                    '기존 부분 파일 복구 건너뜀: %s · %s', file_record.filename, type(error).__name__,
                                )
            except ModelRecoveryError:
                raise
            except Exception:
                # 메타데이터를 얻지 못해도 실제 다운로드와 기존 캐시 계약을 유지한다.
                pass
        class ModelDownloadProgress(tqdm):
            def __init__(self, *current_progress_args, **current_progress_kwargs):
                self.current_byte_progress = _reports_file_bytes(current_function_name, current_progress_kwargs)
                self.current_received_bytes = int(current_progress_kwargs.get('initial') or 0)
                self.current_report_time = 0.0
                self.current_resume_bytes = self.current_received_bytes if current_function_name == FILE_DOWNLOAD else None
                super().__init__(*current_progress_args, **current_progress_kwargs)
                if self.current_byte_progress:
                    self.publish_download_progress(True)

            def publish_download_progress(self, force_report_value=False):
                current_clock_value = time.monotonic()
                if force_report_value or current_clock_value - self.current_report_time >= 1:
                    with current_record_lock:
                        received = self.current_received_bytes + current_cached_bytes
                        total = current_snapshot_total
                        if total is not None:
                            received = min(received, total)
                        elif self.total:
                            total = int(self.total)
                        current_download_record.update(
                            stage=TRANSFER_STAGE, bytes=received, total_bytes=total, resumed_bytes=self.current_resume_bytes,
                        )
                    self.current_report_time = current_clock_value

            def update(self, current_increment_value=1):
                if self.current_byte_progress:
                    with current_record_lock:
                        self.current_received_bytes += int(current_increment_value or 0)
                        self.publish_download_progress()
                return super().update(current_increment_value)

            def close(self):
                if getattr(self, 'current_byte_progress', False):
                    self.publish_download_progress(True)
                    self.current_byte_progress = False
                return super().close()

        current_download_options = dict(current_keyword_values)
        if 'tqdm_class' in current_download_options:
            raise ValueError('공용 다운로드 기록과 별도 진행률 클래스는 함께 사용할 수 없습니다.')
        current_download_options['tqdm_class'] = ModelDownloadProgress
        current_download_result = current_download_function(*current_argument_values, **current_download_options)
        if current_snapshot_total is not None:
            current_download_record.update(bytes=current_snapshot_total, total_bytes=current_snapshot_total)
        elif current_function_name == SNAPSHOT_DOWNLOAD and current_keyword_values.get('local_dir'):
            # The Hub can return a nonempty local directory without confirming
            # its contents or revision when the provider is unavailable.
            current_download_record.update(stage='파일 완전성 확인 필요',
                integrity_warning='공급처 파일 목록을 확인하지 못했습니다. 기존 로컬 디렉터리의 완전성과 리비전은 별도 검증하세요.')
        return current_download_result


def tracked_hf_hub_download(*current_argument_values, **current_keyword_values):
    return execute_huggingface_download(FILE_DOWNLOAD, current_argument_values, current_keyword_values)


def tracked_snapshot_download(*current_argument_values, **current_keyword_values):
    return execute_huggingface_download(SNAPSHOT_DOWNLOAD, current_argument_values, current_keyword_values)
