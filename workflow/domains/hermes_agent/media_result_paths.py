"""생성 서비스와 대화 화면이 공유하는 미디어 결과 경로 검증."""
import re

from generators.music.service_constants import MUSIC_SERVICE_NAMES
from workflow.common.gpu_job_contract import WORKER_COMPLETED_STATE

AUDIO_WAVE_FORMAT = 'wav'
MUSIC_OUTPUT_FILENAME = 'music.wav'
EFFECT_OUTPUT_FILENAME = 'sound.wav'
MEDIA_ATTEMPT_DIRECTORY = 'attempts'
VIDEO_OUTPUT_FILES = {
    'video': 'preview.mp4',
    'image': 'output-000.png',
    'download': 'frames.zip',
}


def _match_attempt_path(service_name: str, job_identifier: str, file_name: str, path_value: object):
    """서비스와 작업 ID를 문자 그대로 대조하고 경로에서 시도 ID만 추출한다."""
    if not isinstance(path_value, str):
        return None
    path_pattern = (
        f'/{re.escape(service_name)}/jobs/{re.escape(job_identifier)}/{MEDIA_ATTEMPT_DIRECTORY}/'
        r'([a-f0-9]{32})/' + re.escape(file_name)
    )
    return re.fullmatch(path_pattern, path_value)


def validate_hermes_video_result_paths(current_service_name, current_job_identifier, current_job_record):
    """완료된 한 시도의 경로만 반환한다. 시도가 섞이면 모든 경로를 비운다."""
    result_paths = dict.fromkeys(VIDEO_OUTPUT_FILES)
    if (not isinstance(current_job_record, dict)
            or current_job_record.get('status') != WORKER_COMPLETED_STATE
            or current_job_record.get('result_error')):
        return result_paths

    attempt_identifiers = set()
    for field_name, file_name in VIDEO_OUTPUT_FILES.items():
        path_value = current_job_record.get(field_name)
        path_match = _match_attempt_path(current_service_name, current_job_identifier, file_name, path_value)
        if path_match:
            result_paths[field_name] = path_value
            attempt_identifiers.add(path_match.group(1))
    if len(attempt_identifiers) > 1:
        return dict.fromkeys(VIDEO_OUTPUT_FILES)
    return result_paths


def validate_hermes_audio_result_path(current_service_name, current_job_identifier, current_job_record):
    if not isinstance(current_job_record, dict) or current_job_record.get('status') != WORKER_COMPLETED_STATE:
        return None
    audio_path = current_job_record.get('audio')
    file_name = MUSIC_OUTPUT_FILENAME if current_service_name in MUSIC_SERVICE_NAMES else EFFECT_OUTPUT_FILENAME
    if _match_attempt_path(current_service_name, current_job_identifier, file_name, audio_path):
        return audio_path
    return None
