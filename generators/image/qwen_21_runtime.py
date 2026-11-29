"""폐기된 Qwen 2.1의 실행 차단과 기존 모델 파일 상태 검사."""
import json
from pathlib import Path

WORKFLOW_ROOT_PATH = Path(__file__).resolve().parents[2]
QWEN_MODEL_IDENTIFIER = 'Qwen/Qwen-Image-2.1'
QWEN_MODEL_REVISION = 'd26bb61231c349cf6b7896fa83353113880e1ba3'
QWEN_MODEL_DIRECTORY = WORKFLOW_ROOT_PATH / '.model/qwen-image-2.1' / QWEN_MODEL_REVISION
QWEN_INFERENCE_STEPS = 40
QWEN_ALLOWED_INFERENCE_STEPS = (20, 30, 40, 50)


def reject_retired_qwen_usage():
    raise RuntimeError('Qwen 2.1은 라이선스 사유로 사용이 중단되었습니다. 기존 이력만 조회할 수 있습니다.')




def validate_qwen_model_assets():
    for required_component_name in ('model_index.json', 'transformer/config.json', 'vae/config.json', 'text_encoder/config.json'):
        if not (QWEN_MODEL_DIRECTORY / required_component_name).is_file():
            raise FileNotFoundError(f'Qwen 2.1 모델 준비 필요: {QWEN_MODEL_IDENTIFIER}, {QWEN_MODEL_DIRECTORY}, 누락 {required_component_name}')
    for required_component_name in ('transformer', 'text_encoder'):
        current_component_root = QWEN_MODEL_DIRECTORY / required_component_name
        current_index_paths = list(current_component_root.glob('*.safetensors.index.json'))
        if len(current_index_paths) != 1:
            raise ValueError(f'Qwen 2.1 가중치 인덱스 누락 또는 중복: {current_component_root}')
        current_weight_index = json.loads(current_index_paths[0].read_text())
        for current_shard_name in set(current_weight_index['weight_map'].values()):
            if not (current_component_root / current_shard_name).is_file():
                raise FileNotFoundError(f'Qwen 2.1 가중치 누락: {current_component_root / current_shard_name}')
    if not (QWEN_MODEL_DIRECTORY / 'vae/diffusion_pytorch_model.safetensors').is_file():
        raise FileNotFoundError(f'Qwen 2.1 VAE 가중치 누락: {QWEN_MODEL_DIRECTORY}')
    return QWEN_MODEL_DIRECTORY


def download_qwen_model_assets():
    """공식 비양자화 스냅샷을 기존 로컬 모델 경로에 준비한다."""
    reject_retired_qwen_usage()


def execute_qwen_reference_generation(current_job_root, current_request_record, reference_image_paths):
    """로컬 모델만 로드하며 실패 시 다른 모델로 대체하지 않는다."""
    reject_retired_qwen_usage()
