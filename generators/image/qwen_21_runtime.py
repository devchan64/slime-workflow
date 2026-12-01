"""폐기된 Qwen 2.1의 실행 차단과 기존 모델 경로."""
from pathlib import Path

WORKFLOW_ROOT_PATH = Path(__file__).resolve().parents[2]
QWEN_MODEL_IDENTIFIER = 'Qwen/Qwen-Image-2.1'
QWEN_MODEL_REVISION = 'd26bb61231c349cf6b7896fa83353113880e1ba3'
QWEN_MODEL_DIRECTORY = WORKFLOW_ROOT_PATH / '.model/qwen-image-2.1' / QWEN_MODEL_REVISION
QWEN_ALLOWED_INFERENCE_STEPS = (20, 30, 40, 50)


def reject_retired_qwen_usage():
    raise RuntimeError('Qwen 2.1은 라이선스 사유로 사용이 중단되었습니다. 기존 이력만 조회할 수 있습니다.')


def download_qwen_model_assets():
    """이전 모델 준비 요청을 거절한다."""
    reject_retired_qwen_usage()
