"""모델별 고정 저장 위치의 파일 존재 여부를 읽기 전용으로 조회한다."""
import os
from pathlib import Path

MODEL_INVENTORY_ROOT = Path(__file__).resolve().parents[2]
MODEL_INVENTORY_LIMIT = 500


def resolve_model_inventory_paths():
    """생성기 계약에 등록된 모델만 조회하며 실행 환경·시험 파일은 제외한다."""
    from workflow.generators.qwen_image_layered.lightx2v_runtime import DIRECTORY as LIGHTX2V_RUNTIME
    from generators.kimodo.contracts import KIMODO_MODEL_ROOT
    from generators.kimodo.dwpose_runtime import DWPOSE_MODEL_DIRECTORY, DWPOSE_MODEL_NAMES, pose_model_path
    from generators.music.contracts import resolve_music_paths
    from generators.music.heartmula.runtime import resolve_heart_component, resolve_heart_bundle
    from generators.music.heartmula.separation import resolve_demucs_directory
    from generators.sound_effects.runtime import resolve_effects_component
    from generators.writer_agent.prepare import embedding_model_directory
    from workflow.domains.translation.service import current_translation_model_root
    from workflow.common.hermes_model_download import current_hermes_model_directory
    from workflow.common.animationgpt_model_download import ANIMATIONGPT_MODEL_DIRECTORY, AUTHOR_T5_DIRECTORY
    from workflow.generators.minimax_h3_ref2va.assets import REF as REF2VA_MODEL_ROOT, FILES as MINIMAX_SHARED_FILES
    from generators.minimax_h3.assets import current_files as minimax_shared_paths
    from generators.minimax_h3.assets import ASSETS as MINIMAX_I2V_CONFIG
    from generators.minimax_h3_image.contracts import BASE as MINIMAX_IMAGE_CONFIG, current_files as minimax_image_paths
    return {
        'animationgpt': [ANIMATIONGPT_MODEL_DIRECTORY, AUTHOR_T5_DIRECTORY, MODEL_INVENTORY_ROOT / '.model/animationgpt-author'],
        'lightx2v-runtime': [LIGHTX2V_RUNTIME / 'lightx2v/infer.py'],
        'lightx2v-qwen-layered': [MODEL_INVENTORY_ROOT / '.model/lightx2v-qwen-layered/qwen_image_i2i_layered.json'],
        'qwen-image-layered': [MODEL_INVENTORY_ROOT / '.model/qwen-image-layered'],
        'see-through': [MODEL_INVENTORY_ROOT / '.model/see-through'],
        'kimodo': [KIMODO_MODEL_ROOT, *(pose_model_path(Path(name).with_suffix('.cuda.onnx').name) for name in DWPOSE_MODEL_NAMES)],
        'dwpose': [pose_model_path(Path(name).with_suffix('.cuda.onnx').name) for name in DWPOSE_MODEL_NAMES],
        'music-heartmula': [resolve_heart_component(resolve_music_paths('music-heartmula')[1], name) for name in ('HeartMuLa-oss-3B','HeartCodec-oss')] + [resolve_heart_bundle(resolve_music_paths('music-heartmula')[1]), resolve_demucs_directory(resolve_music_paths('music-heartmula')[1])],
        'sfx-dasheng-audiogen': [resolve_effects_component(resolve_music_paths('sfx-dasheng-audiogen')[1], name) for name in ('model','text-encoder','audio-tokenizer')],
        'writer-agent': [embedding_model_directory(), current_hermes_model_directory()],
        'prompt-translation': [current_translation_model_root()],
        'hermes-model': [current_hermes_model_directory()],
        'minimax-h3-ref2va': [REF2VA_MODEL_ROOT, *(entry[0] for entry in minimax_shared_paths(MINIMAX_SHARED_FILES)[1:6])],
        'minimax-h3-i2v': [MINIMAX_I2V_CONFIG, *(entry[0] for entry in minimax_shared_paths(MINIMAX_SHARED_FILES))],
        'minimax-h3-image': [MINIMAX_IMAGE_CONFIG, *(entry[0] for entry in minimax_image_paths())],
        'minimax-h3-int8-encoder': [minimax_shared_paths(MINIMAX_SHARED_FILES)[1][0]],
    }


def list_model_inventory_files(current_model_paths=None, current_workspace_root=MODEL_INVENTORY_ROOT):
    """파일명·크기만 반환한다. 존재 여부는 다운로드 완료나 해시 검증을 뜻하지 않는다."""
    current_model_paths = current_model_paths if current_model_paths is not None else resolve_model_inventory_paths()
    current_model_root = (current_workspace_root / '.model').resolve()
    current_inventory_records = {}
    for current_service_name, current_root_paths in current_model_paths.items():
        current_file_records = {}
        current_scan_errors = []
        for current_root_path in current_root_paths:
            current_root_path = Path(current_root_path)
            try:
                if current_root_path.is_symlink() or not current_root_path.resolve().is_relative_to(current_model_root):
                    continue
                if current_root_path.is_file():
                    current_walk_entries = [(current_root_path.parent, (), (current_root_path.name,))]
                elif current_root_path.is_dir():
                    current_walk_entries = os.walk(current_root_path, followlinks=False, onerror=current_scan_errors.append)
                else:
                    continue
                for current_directory_name, current_directory_names, current_file_names in current_walk_entries:
                    current_directory_path = Path(current_directory_name)
                    if isinstance(current_directory_names, list):
                        current_directory_names[:] = [current_name for current_name in current_directory_names
                                                      if not current_name.startswith('.') and not (current_directory_path/current_name).is_symlink()]
                    for current_file_name in current_file_names:
                        if (current_file_name.startswith('.') or current_file_name.endswith(('.partial', '.verified', '.incomplete', '.lock', '.tmp', '.checkpoint.bin', '.checkpoint.json'))
                                or current_file_name in ('prepared.json', 'ready.sha256', 'PINNED_REVISION')):
                            continue
                        current_file_path = current_directory_path / current_file_name
                        try:
                            if current_file_path.is_symlink() or not current_file_path.is_file():
                                continue
                            current_relative_name = current_file_path.relative_to(current_model_root).as_posix()
                            current_file_records[current_relative_name] = current_file_path.stat().st_size
                        except OSError as current_scan_error:
                            current_scan_errors.append(current_scan_error)
                            continue
                        except ValueError:
                            continue
            except OSError as current_scan_error:
                current_scan_errors.append(current_scan_error)
                continue
        current_sorted_files = sorted(current_file_records.items(), key=lambda current_item: current_item[0].casefold())
        current_inventory_records[current_service_name] = {
            'count': len(current_sorted_files),
            'total_bytes': sum(current_file_bytes for _, current_file_bytes in current_sorted_files),
            'files': [{'path': current_path_name, 'bytes': current_file_bytes}
                      for current_path_name, current_file_bytes in current_sorted_files[:MODEL_INVENTORY_LIMIT]],
            'truncated': len(current_sorted_files) > MODEL_INVENTORY_LIMIT,
            'incomplete': bool(current_scan_errors),
        }
    return current_inventory_records
