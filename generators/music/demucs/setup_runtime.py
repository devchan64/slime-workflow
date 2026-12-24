"""기존 MiniMax 공용 환경에 MR 분리 의존성과 가중치를 준비한다."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from generators.common.setup_rocm import PYTORCH_INDEX, ROCM_CONSTRAINTS_PATH, read_rocm_constraints
from generators.music.demucs.separation import DEMUCS_PYTHON, MODEL_ROOT, prepare_separation_model
from workflow.common.management_process import ManagementLaunchLogger, run_logged_management_command


def prepare_demucs_runtime_environment():
    if not DEMUCS_PYTHON.is_file() or Path(sys.prefix) != ROOT / '.venv':
        raise ValueError('저장소의 공용 .venv/bin/python에서 실행하세요.')
    versions = read_rocm_constraints()
    from importlib.metadata import version
    if version('torch') != versions['torch']:
        raise ValueError('공용 PyTorch 버전이 다릅니다. 자동 교체하지 않습니다.')
    logger = ManagementLaunchLogger('demucs-rocm-setup')
    pip = [str(DEMUCS_PYTHON), '-m', 'pip', 'install', '-c', str(ROCM_CONSTRAINTS_PATH)]
    try:
        run_logged_management_command([*pip, '--index-url', PYTORCH_INDEX,
                                       'torchaudio==' + versions['torchaudio']], logger)
        run_logged_management_command([*pip, '-r', str(Path(__file__).with_name('requirements-rocm.txt'))], logger)
        run_logged_management_command([str(DEMUCS_PYTHON), '-c',
            'import torch,torchaudio,demucs.states,demucs.apply,lameenc,soundfile'], logger)
        prepare_separation_model(MODEL_ROOT, True)
        logger.emit_launch_trace('complete', '공용 .venv의 Demucs와 MR 분리 모델 준비 완료')
    finally:
        logger.close_launch_log()


if __name__ == '__main__':
    prepare_demucs_runtime_environment()
