"""Hermes와 작가 AI가 공유하는 고정 Qwen 모델을 준비한다."""
import hashlib
import json
from pathlib import Path

from workflow.common.generation_records import write_record_atomically
from workflow.common.model_http_download import download_verified_http
from workflow.common.model_storage_layout import resolve_hermes_model_directory

WORKFLOW_ROOT_DIRECTORY = Path(__file__).resolve().parents[2]
HERMES_MODEL_DIRECTORY = resolve_hermes_model_directory(WORKFLOW_ROOT_DIRECTORY / '.model')
_INITIAL_MODEL_DIRECTORY = HERMES_MODEL_DIRECTORY
HERMES_MODEL_FILENAME = 'Qwen3.8-27B-UD-IQ4_XS.gguf'
HERMES_MODEL_REVISION = '4af51b3542f775b0a8e4b310bfb3f17e01c306c9'
HERMES_MODEL_SHA256 = '4b194b34ecec99fdfb74caef84445ccd01c987de87d96ae8ca50dc434b4b0a38'
HERMES_MODEL_DOWNLOAD_URL = f'https://huggingface.co/unsloth/Qwen3.8-27B-GGUF/resolve/{HERMES_MODEL_REVISION}/{HERMES_MODEL_FILENAME}'

QWEN_PROJECTOR_FILENAME = "mmproj-F16.gguf"
QWEN_PROJECTOR_SHA256 = "cbb841a9ee0636b2ec172f5bb8df2ea8dfeb01e90fe7c6126581d662a0b4e43e"


def current_hermes_model_directory():
    """Resolve again so long-lived management processes observe a completed move."""
    if HERMES_MODEL_DIRECTORY != _INITIAL_MODEL_DIRECTORY:
        return HERMES_MODEL_DIRECTORY
    return resolve_hermes_model_directory(WORKFLOW_ROOT_DIRECTORY / '.model')


def inspect_hermes_model_files():
    """마지막 해시 검증 이후 파일 속성이 유지됐는지 확인한다."""
    current_directory = current_hermes_model_directory()
    current_model_path = current_directory / HERMES_MODEL_FILENAME
    current_marker_path = current_directory / 'ready.sha256'
    try:
        if current_model_path.is_symlink() or current_marker_path.is_symlink():
            return False
        current_model_stat = current_model_path.stat()
        current_marker_record = json.loads(current_marker_path.read_text(encoding='utf-8'))
        return current_marker_record == {'sha256': HERMES_MODEL_SHA256, 'size': current_model_stat.st_size, 'mtime_ns': current_model_stat.st_mtime_ns}
    except (OSError, ValueError):
        return False


def verify_hermes_model_integrity():
    """실행 전 전체 파일을 읽어 고정 해시와 비교한다."""
    current_model_path = current_hermes_model_directory() / HERMES_MODEL_FILENAME
    if current_model_path.is_symlink() or not current_model_path.is_file():
        raise ValueError('Hermes 모델 파일이 없거나 심볼릭 링크입니다.')
    with current_model_path.open('rb') as current_model_stream:
        if hashlib.file_digest(current_model_stream, 'sha256').hexdigest() != HERMES_MODEL_SHA256:
            raise ValueError('Hermes 모델 SHA-256 불일치')


def prepare_hermes_model_files():
    current_directory = current_hermes_model_directory()
    current_model_path = current_directory / HERMES_MODEL_FILENAME
    download_verified_http(HERMES_MODEL_DOWNLOAD_URL, current_model_path, HERMES_MODEL_SHA256, 'hermes-agent/' + HERMES_MODEL_FILENAME)
    verify_hermes_model_integrity()
    current_model_stat = current_model_path.stat()
    write_record_atomically(current_directory / 'ready.sha256', {'sha256': HERMES_MODEL_SHA256, 'size': current_model_stat.st_size, 'mtime_ns': current_model_stat.st_mtime_ns})
    prepare_qwen_projector()


def prepare_qwen_projector():
    directory = current_hermes_model_directory()
    path = directory / QWEN_PROJECTOR_FILENAME
    url = HERMES_MODEL_DOWNLOAD_URL.rsplit('/', 1)[0] + '/' + QWEN_PROJECTOR_FILENAME
    download_verified_http(url, path, QWEN_PROJECTOR_SHA256, 'hermes-agent/' + QWEN_PROJECTOR_FILENAME,
                           expected_total_bytes=927607488)
    stat = path.stat()
    write_record_atomically(directory / 'mmproj-ready.json',
                            {'sha256': QWEN_PROJECTOR_SHA256, 'size': stat.st_size, 'mtime_ns': stat.st_mtime_ns})


def inspect_qwen_projector():
    directory = current_hermes_model_directory()
    path = directory / QWEN_PROJECTOR_FILENAME
    marker = directory / 'mmproj-ready.json'
    try:
        stat = path.stat()
        return (not path.is_symlink() and not marker.is_symlink() and stat.st_size == 927607488
                and json.loads(marker.read_text()) == {'sha256': QWEN_PROJECTOR_SHA256,
                    'size': stat.st_size, 'mtime_ns': stat.st_mtime_ns})
    except (OSError, ValueError):
        return False
