"""공용 포즈 가중치만 독립적으로 준비한다."""
import subprocess
from generators.dwpose.contracts import DWPOSE_WORKSPACE_ROOT, validate_pose_assets
from generators.common.setup_rocm import ROCM_PYTHON_EXECUTABLE
from workflow.common.management_setup import hold_shared_environment_reservation


def prepare_dwpose_model_files():
    if not ROCM_PYTHON_EXECUTABLE.is_file():
        raise ValueError('DWPose ROCm 환경이 없습니다. workflow.sh setup --scope shared-rocm을 먼저 실행하세요.')
    with hold_shared_environment_reservation():
        try:
            validate_pose_assets()
        except (OSError, ValueError):
            subprocess.run([str(ROCM_PYTHON_EXECUTABLE), '-m', 'generators.dwpose.prepare_pose'], cwd=DWPOSE_WORKSPACE_ROOT, check=True)
            validate_pose_assets()
