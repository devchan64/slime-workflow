"""오디오 실행 환경과 분리된 고정 모델 파일 다운로드."""
import fcntl
import json
import os
from pathlib import Path

from generators.music.contracts import resolve_music_paths
from generators.music.receipt_layout import DEMUCS_DIRECTORY, HEART_BUNDLE, HEART_COMPONENT_DIRECTORIES
from generators.music.service_constants import HEARTMULA_MUSIC_SERVICE, SOUND_EFFECT_SERVICE
from workflow.common.model_prepare_contract import PREPARATION_DIRECTORY
from workflow.common.generation_records import write_record_atomically

WORKFLOW_ROOT_DIRECTORY = Path(__file__).resolve().parents[2]
AUDIO_DOWNLOAD_PROFILES = {HEARTMULA_MUSIC_SERVICE: 'heartmula-model', SOUND_EFFECT_SERVICE: 'dasheng-model'}


RECEIPT_FILENAME = 'files.json'
PREPARE_LOCK = 'prepare.lock'
HEART_SETTINGS = ('tokenizer.json', 'gen_config.json')
COMPONENT_CONFIG = 'config.json'
WEIGHTS_INDEX = 'model.safetensors.index.json'


def _receipt_path(service: str) -> Path:
    return WORKFLOW_ROOT_DIRECTORY / PREPARATION_DIRECTORY / AUDIO_DOWNLOAD_PROFILES[service] / RECEIPT_FILENAME


def resolve_audio_receipt_file(service, model_root, relative_name):
    """이전 준비 기록의 상대 경로를 현재 설치 위치로 변환하고 모델 디렉터리 이탈을 거부한다."""
    relative = Path(relative_name)
    if relative.is_absolute() or not relative.parts or any(part in ('.', '..') for part in relative.parts):
        raise ValueError('오디오 준비 기록 경로가 올바르지 않습니다.')
    if service == HEARTMULA_MUSIC_SERVICE and relative.parts[0] == DEMUCS_DIRECTORY:
        from generators.music.demucs.separation import resolve_demucs_directory
        base = resolve_demucs_directory(model_root)
        file_path = base.joinpath(*relative.parts[1:])
    elif service == SOUND_EFFECT_SERVICE:
        from generators.sound_effects.runtime import resolve_effects_file
        return resolve_effects_file(model_root, relative)
    elif service == HEARTMULA_MUSIC_SERVICE and relative.parts[0] == HEART_BUNDLE:
        from generators.music.legacy_receipts import resolve_heart_bundle, resolve_heart_component

        if len(relative.parts) >= 2 and relative.parts[1] in HEART_COMPONENT_DIRECTORIES:
            base = resolve_heart_component(model_root, relative.parts[1])
            file_path = base.joinpath(*relative.parts[2:])
        else:
            base = resolve_heart_bundle(model_root)
            file_path = base.joinpath(*relative.parts[1:])
    else:
        base = model_root
        file_path = base / relative
    if file_path.is_symlink() or not file_path.resolve().is_relative_to(base.resolve()):
        raise ValueError('오디오 준비 기록이 모델 경로 밖을 가리킵니다.')
    return file_path


def resolve_audio_download_sources(current_service_name):
    if current_service_name == HEARTMULA_MUSIC_SERVICE:
        from generators.music.legacy_receipts import HEARTMULA_SOURCE_REVISIONS
        return HEARTMULA_SOURCE_REVISIONS
    if current_service_name == SOUND_EFFECT_SERVICE:
        from generators.sound_effects.runtime import DASHENG_MODEL_REVISIONS
        return DASHENG_MODEL_REVISIONS
    raise ValueError('지원하지 않는 오디오 모델입니다.')


def validate_dasheng_required_files(model_root, sources, receipt_files=None):
    from generators.sound_effects.runtime import resolve_effects_component
    from workflow.common.model_offline_audio_check import REQUIRED
    component_names = {'model': 'dasheng-audiogen', 'text-encoder': 'flan-t5-large',
                       'audio-tokenizer': 'dasheng-tokenizer'}
    for _, _, component in sources:
        model = component_names.get(component)
        if model is None:
            raise ValueError('알 수 없는 Dasheng 모델 구성요소입니다: ' + component)
        component_root = resolve_effects_component(model_root, component)
        for relative in REQUIRED[SOUND_EFFECT_SERVICE][model]:
            path = component_root / relative
            if (receipt_files is not None and f'{component}/{relative}' not in receipt_files):
                raise ValueError('Dasheng 준비 기록에 필수 파일이 없습니다: ' + relative)
            if (component_root.is_symlink() or path.is_symlink() or not path.is_file()
                    or not path.resolve().is_relative_to(component_root.resolve()) or path.stat().st_size == 0):
                raise ValueError('Dasheng 필수 모델 파일이 없거나 비어 있습니다: ' + relative)


def validate_heartmula_required_files(model_root, receipt_files=None):
    from generators.music.demucs.separation import DEMUCS_CHECKPOINT_NAME

    def required(name):
        if receipt_files is not None and name not in receipt_files:
            raise ValueError('HeartMuLa 준비 기록에 필수 파일이 없습니다: ' + name)
        path = resolve_audio_receipt_file(HEARTMULA_MUSIC_SERVICE, model_root, name)
        if not path.is_file() or path.stat().st_size == 0:
            raise ValueError('HeartMuLa 필수 모델 파일이 없거나 비어 있습니다: ' + name)
        return path

    for name in HEART_SETTINGS:
        required(f'{HEART_BUNDLE}/{name}')
    required(f'{DEMUCS_DIRECTORY}/{DEMUCS_CHECKPOINT_NAME}')
    for component in HEART_COMPONENT_DIRECTORIES:
        prefix = f'{HEART_BUNDLE}/{component}/'
        required(prefix + COMPONENT_CONFIG)
        index = required(prefix + WEIGHTS_INDEX)
        if index.stat().st_size > 16 * 1024 * 1024:
            raise ValueError('HeartMuLa 가중치 목록이 너무 큽니다.')
        index_data = json.loads(index.read_text(encoding='utf-8'))
        weights = index_data.get('weight_map') if isinstance(index_data, dict) else None
        if not isinstance(weights, dict) or not weights or any(not isinstance(name, str) or not name for name in weights.values()):
            raise ValueError('HeartMuLa 가중치 목록이 올바르지 않습니다.')
        for name in set(weights.values()):
            required(prefix + name)


def inspect_audio_download_files(current_service_name):
    """다운로드한 파일이 완료 확인 이후 바뀌지 않았는지 확인한다."""
    current_receipt_path = _receipt_path(current_service_name)
    current_model_root = resolve_music_paths(current_service_name)[1]
    try:
        current_receipt_record = json.loads(current_receipt_path.read_text())
        if current_receipt_record['sources'] != [list(current_source) for current_source in resolve_audio_download_sources(current_service_name)]:
            return False
        current_files_record = current_receipt_record['files']
        if not isinstance(current_files_record, dict) or not current_files_record:
            return False
        if current_service_name == SOUND_EFFECT_SERVICE:
            validate_dasheng_required_files(current_model_root, resolve_audio_download_sources(current_service_name), current_files_record)
        elif current_service_name == HEARTMULA_MUSIC_SERVICE:
            validate_heartmula_required_files(current_model_root, current_files_record)
        for current_relative_name, current_file_record in current_files_record.items():
            current_file_path = resolve_audio_receipt_file(current_service_name, current_model_root, current_relative_name)
            if not current_file_path.is_file():
                return False
            current_file_stat = current_file_path.stat()
            if current_file_record != [current_file_stat.st_size, current_file_stat.st_mtime_ns, current_file_stat.st_ctime_ns]:
                return False
        return True
    except (OSError, ValueError, KeyError, TypeError):
        return False


def download_audio_model_files(current_service_name):
    """고정 리비전 파일만 공용 다운로더로 받으며 GPU를 사용하지 않는다."""
    if current_service_name != SOUND_EFFECT_SERVICE:
        raise ValueError('사용 중단되었거나 지원하지 않는 오디오 모델입니다.')
    os.environ['HF_HUB_DISABLE_XET'] = '1'
    import huggingface_hub.constants as current_hub_constants
    current_hub_constants.HF_HUB_DISABLE_XET = True
    from workflow.common.model_huggingface_download import tracked_snapshot_download
    current_model_root = resolve_music_paths(current_service_name)[1]
    current_model_root.mkdir(parents=True, exist_ok=True)
    with (current_model_root / PREPARE_LOCK).open('a') as current_lock_stream:
        fcntl.flock(current_lock_stream, fcntl.LOCK_EX)
        current_source_records = resolve_audio_download_sources(current_service_name)
        from generators.sound_effects.runtime import resolve_effects_component
        current_source_paths = []
        for current_repository_name, current_revision_value, current_directory_name in current_source_records:
            current_destination = resolve_effects_component(current_model_root, current_directory_name)
            current_source_paths.append(current_destination)
            tracked_snapshot_download(repo_id=current_repository_name, revision=current_revision_value,
                local_dir=str(current_destination),
                allow_patterns=['*.json', '*.py', '*.safetensors', '*.model', '*.txt', 'README.md', 'LICENSE*'])
        validate_dasheng_required_files(current_model_root, current_source_records)
        current_file_records = {}
        for current_source_index, current_source_path in enumerate(current_source_paths):
            current_source_count = 0
            for current_file_path in current_source_path.rglob('*'):
                if (not current_file_path.is_file() or current_file_path.is_symlink() or
                        not current_file_path.resolve().is_relative_to(current_source_path.resolve()) or
                        any(current_part.startswith('.') for current_part in current_file_path.relative_to(current_source_path).parts) or
                        current_file_path.name.endswith(('.partial', '.verified', '.incomplete', '.lock', '.tmp'))):
                    continue
                current_file_stat = current_file_path.stat()
                receipt_name = (Path(current_source_records[current_source_index][2]) / current_file_path.relative_to(current_source_path)).as_posix()
                current_file_records[receipt_name] = [current_file_stat.st_size, current_file_stat.st_mtime_ns, current_file_stat.st_ctime_ns]
                current_source_count += 1
            if not current_source_count:
                raise ValueError('다운로드한 모델 구성 요소가 비어 있습니다: ' + current_source_path.name)
        if not current_file_records:
            raise ValueError('다운로드한 모델 파일이 없습니다.')
        current_receipt_path = _receipt_path(current_service_name)
        current_receipt_path.parent.mkdir(parents=True, exist_ok=True)
        write_record_atomically(current_receipt_path, {'sources': current_source_records, 'files': current_file_records})


def download_dasheng_model_files():
    download_audio_model_files(SOUND_EFFECT_SERVICE)
