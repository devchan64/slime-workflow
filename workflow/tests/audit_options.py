"""호스트와 격리 컨테이너에서 동일한 검사 목록을 선택한다."""
import os
from pathlib import Path

ROCM_TEST = 'H3_ROCM_TEST'
WORKSPACE_TEST = 'SLIME_AUDIT_WORKSPACE'
ENABLED = '1'
LEGACY_ROOT = 'ASSET_TEST_LEGACY_BACKEND_ROOT'
LEGACY_APP = 'app'
LEGACY_ENTRY = 'content_internal_api.py'
LEGACY_MOUNT = Path('/legacy-backend')
ROCM_CASE = 'workflow.tests.test_minimax_numeric_recovery.RocmProbeTests'
WORKSPACE_MODULES = ('workflow.tests.test_story_episode', 'workflow.tests.test_effective_policy_probes')


def host_selections():
    """실제 장치와 작업공간 자료를 요구하는 검사만 명시적으로 호스트에 배정한다."""
    selections = []
    if os.environ.get(ROCM_TEST) == ENABLED:
        selections.append(ROCM_CASE)
    if os.environ.get(WORKSPACE_TEST) == ENABLED:
        selections.extend(WORKSPACE_MODULES)
    return tuple(selections)


def container_options():
    """컨테이너에는 배정 플래그만 전달하고 기존 API의 app 디렉터리만 읽기 전용으로 연결한다."""
    options = []
    for flag in (ROCM_TEST, WORKSPACE_TEST):
        if os.environ.get(flag) == ENABLED:
            options.extend(['--env', f'{flag}={ENABLED}'])
    if os.environ.get(LEGACY_ROOT):
        root = Path(os.environ[LEGACY_ROOT]).resolve(strict=True)
        app = root / LEGACY_APP
        entry = app / LEGACY_ENTRY
        if app.is_symlink() or entry.is_symlink() or not entry.is_file() or ',' in str(app):
            raise ValueError(f'기존 콘텐츠 API 원본 확인 필요: {entry}')
        options.extend(['--mount', f'type=bind,src={app},dst={LEGACY_MOUNT / LEGACY_APP},readonly',
                        '--env', f'{LEGACY_ROOT}={LEGACY_MOUNT}'])
    return options
