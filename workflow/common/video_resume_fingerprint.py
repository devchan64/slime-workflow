"""영상 재개 검토에 쓰일 저장 요청과 모든 입력 파일의 지문."""
from generators.minimax_h3.video_contract import FIRST_FRAME, valid_video_reference_count
from workflow.common.gpu_job_contract import (
    MINIMAX_REFERENCE_SERVICE,
    MINIMAX_VIDEO_SERVICE,
    WORKER_CANCELLED_STATE,
    WORKER_COMMAND_FILENAME,
    WORKER_FAILED_STATE,
    WORKER_PAUSED_STATE,
    WORKER_REQUEST_FILENAME,
    WORKER_STATUS_FILENAME,
)
import hashlib
import json
import os
import stat
from pathlib import Path


VIDEO_RESUME_SERVICES = (MINIMAX_VIDEO_SERVICE, MINIMAX_REFERENCE_SERVICE, 'dwpose')


def fingerprint_video_resume_inputs(current_job_directory, current_service_name):
    """작업을 실행하지 않고 저장된 일반 파일의 내용을 스트리밍 해시한다."""
    if current_service_name not in VIDEO_RESUME_SERVICES:
        raise ValueError('영상 재개 서비스 오류')
    current_result_hash = hashlib.sha256()
    current_result_hash.update(b'video-resume-v1\0' + current_service_name.encode('ascii') + b'\0')
    try:
        current_directory_descriptor = os.open(Path(current_job_directory), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            def hash_saved_video_file(current_file_name, optional_file_value=False, parse_json_value=False, maximum_file_bytes=None):
                try:
                    current_file_descriptor = os.open(current_file_name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=current_directory_descriptor)
                except FileNotFoundError:
                    if not optional_file_value:
                        raise
                    current_result_hash.update(current_file_name.encode('ascii') + b'\0missing\0')
                    return None
                with os.fdopen(current_file_descriptor, 'rb') as current_file_stream:
                    initial_file_stat = os.fstat(current_file_stream.fileno())
                    if parse_json_value and maximum_file_bytes is None:
                        maximum_file_bytes = 8 * 1024 * 1024
                    if not stat.S_ISREG(initial_file_stat.st_mode) or (maximum_file_bytes is not None and initial_file_stat.st_size > maximum_file_bytes):
                        raise ValueError('영상 재개 실행 명령 기록 오류' if current_file_name == WORKER_COMMAND_FILENAME else '영상 재개 기록은 크기가 제한된 일반 파일이어야 합니다.')
                    current_file_hash = hashlib.sha256()
                    current_json_parts = []
                    current_total_bytes = 0
                    for current_file_chunk in iter(lambda: current_file_stream.read(1024 * 1024), b''):
                        current_total_bytes += len(current_file_chunk)
                        if maximum_file_bytes is not None and current_total_bytes > maximum_file_bytes:
                            raise ValueError('영상 재개 실행 명령 기록 오류' if current_file_name == WORKER_COMMAND_FILENAME else '영상 재개 기록은 크기가 제한된 일반 파일이어야 합니다.')
                        current_file_hash.update(current_file_chunk)
                        if parse_json_value:
                            current_json_parts.append(current_file_chunk)
                    final_file_stat = os.fstat(current_file_stream.fileno())
                    current_path_stat = os.stat(current_file_name, dir_fd=current_directory_descriptor, follow_symlinks=False)
                    def stable_file_identity(current_stat_record):
                        return (current_stat_record.st_dev, current_stat_record.st_ino, current_stat_record.st_size, current_stat_record.st_mtime_ns, current_stat_record.st_ctime_ns)
                    if stable_file_identity(initial_file_stat) != stable_file_identity(final_file_stat) or stable_file_identity(final_file_stat) != stable_file_identity(current_path_stat):
                        raise ValueError('영상 재개 입력이 조회 중 변경됐습니다.')
                    current_result_hash.update(current_file_name.encode('ascii') + b'\0present\0' + current_file_hash.digest())
                    return json.loads(b''.join(current_json_parts)) if parse_json_value else None

            saved_request_record = hash_saved_video_file(WORKER_REQUEST_FILENAME, parse_json_value=True)
            saved_status_record = hash_saved_video_file(WORKER_STATUS_FILENAME, parse_json_value=True)
            if (
                not isinstance(saved_request_record, dict)
                or not isinstance(saved_status_record, dict)
                or saved_status_record.get('status') not in (WORKER_FAILED_STATE, WORKER_CANCELLED_STATE, WORKER_PAUSED_STATE)
            ):
                raise ValueError('실패·취소·일시정지 영상 작업만 재개를 검토할 수 있습니다.')
            if current_service_name == MINIMAX_VIDEO_SERVICE:
                mode = saved_request_record.get('mode', FIRST_FRAME)
                references = saved_request_record.get('references')
                if not isinstance(references, list) or not valid_video_reference_count(mode, len(references)):
                    raise ValueError('MiniMax 영상 재개 입력 모드 또는 참조 이미지 목록 오류')
                expected_image_count = len(references)
                selected_field_names = ()
            elif current_service_name == MINIMAX_REFERENCE_SERVICE:
                references = saved_request_record.get('references')
                if not isinstance(references, list) or len(references) > 9:
                    raise ValueError('Ref2VA 참조 이미지 목록 오류')
                expected_image_count = len(references)
                selected_field_names = ('edit_video',)
                from workflow.common.video_masks import MASK_HASH, MASK_FILE, MAX_MASK_BYTES
                if MASK_HASH in saved_request_record:
                    hash_saved_video_file(MASK_FILE, maximum_file_bytes=MAX_MASK_BYTES)
            else:
                selected_field_names = ()
                expected_image_count = 1
            current_reference_names = saved_request_record.get('references')
            if current_reference_names != [f'reference-{current_index}.png' for current_index in range(1, expected_image_count + 1)]:
                raise ValueError('영상 재개 참조 이미지 목록 오류')
            for current_reference_name in current_reference_names:
                hash_saved_video_file(current_reference_name)
            for current_field_name in selected_field_names:
                expected_file_name = current_field_name.replace('_','-') + '.mp4'
                if saved_request_record.get(current_field_name + '_file') != expected_file_name:
                    raise ValueError('영상 재개 첨부 파일 이름 오류')
                hash_saved_video_file(expected_file_name)
            hash_saved_video_file(WORKER_COMMAND_FILENAME, optional_file_value=True, maximum_file_bytes=1024 * 1024)
            return {'status': saved_status_record['status'], 'fingerprint': current_result_hash.hexdigest()}
        finally:
            os.close(current_directory_descriptor)
    except (OSError, UnicodeError, json.JSONDecodeError) as current_read_error:
        raise ValueError('영상 재개 기록을 확인할 수 없습니다.') from current_read_error
