"""환경 준비의 변경 범위를 설치 전에 읽기 전용으로 설명한다."""
import json
import os
from pathlib import Path
import shutil
from workflow.common.management_launch_contract import (
    DEMUCS_RUNTIME_SCOPE, HERMES_AGENT_SCOPE, HERMES_INDEPENDENT_SCOPE,
    HERMES_MCP_SCOPE, HERMES_OFFICIAL_SCOPE, HERMES_RUNTIME_SCOPE,
    IMAGE_SCOPE, KIMODO_RUNTIME_SCOPE, LEGACY_SCOPE,
    MANAGEMENT_SCOPE, RENDERER_SCOPE, SFX_RUNTIME_SCOPE,
    SHARED_ROCM_SCOPE, UPDATE_PLAN_SCOPES, WRITER_RUNTIME_SCOPE,
)
from workflow.common.engine_distribution import management_engine_wheel
from workflow.common.management_environment import WORKFLOW_ROOT_DIRECTORY, resolve_management_environment, resolve_management_ui_environment
from workflow.common.model_storage_layout import resolve_writer_embedding_directory


from generators.common.setup_rocm import ROCM_ENVIRONMENT_PATH

ENGINE_SETUP_SCOPES = frozenset((MANAGEMENT_SCOPE, LEGACY_SCOPE))
ENGINE_PLAN_FIELD = 'engine_wheel'


def describe_management_setup(selected_setup_scope, *, update=False, register_bashrc=False):
    if update and selected_setup_scope not in UPDATE_PLAN_SCOPES:
        raise ValueError('--update는 hermes-agent 또는 hermes-official 범위에서만 사용할 수 있습니다.')
    if register_bashrc and selected_setup_scope != HERMES_OFFICIAL_SCOPE:
        raise ValueError('--register-bashrc는 hermes-official 범위에서만 사용할 수 있습니다.')
    current_management_path = resolve_management_environment('VIRTUAL_ENVIRONMENT_PATH', '.venv')
    current_ui_path = resolve_management_ui_environment()
    current_frontend_path = Path(os.environ.get('FRONTEND_REPOSITORY_PATH', WORKFLOW_ROOT_DIRECTORY.parent / 'slime-frontend')).expanduser().resolve()
    current_renderer_paths = [str(current_frontend_path / '.tmp/field-renderer'), 'gui/ui/map/vendor/field-renderer', str(current_frontend_path / '.tmp/battle-renderer'), 'gui/ui/battle/vendor/battle-renderer']
    current_scope_records = {
        MANAGEMENT_SCOPE: ([str(current_management_path), str(current_ui_path)], '관리 Python 패키지', '없음'),
        IMAGE_SCOPE: (['.venv'], 'AMD ROCm 및 이미지 Python 패키지와 고정 소스', '없음'),
        RENDERER_SCOPE: (current_renderer_paths, '없음; 기존 Node 의존성 사용', '없음'),
        SHARED_ROCM_SCOPE: ([str(ROCM_ENVIRONMENT_PATH)], 'MiniMax·DWPose 공용 ROCm Python 패키지', '없음'),
        SFX_RUNTIME_SCOPE: (['.venv-sfx-dasheng'], 'AMD ROCm 및 효과음 Python 패키지', '없음'),
        KIMODO_RUNTIME_SCOPE: (['.local/venvs/kimodo-rocm', '.local/kimodo/upstream', '.tmp/kimodo-source-build-*'], 'AMD ROCm 및 Kimodo Python 패키지, 부재 시 공식 고정 소스', '없음'),
        DEMUCS_RUNTIME_SCOPE: (['.venv', '.model/demucs'], '공용 환경의 Demucs·오디오 Python 패키지', 'Demucs htdemucs 가중치'),
        WRITER_RUNTIME_SCOPE: (['.local/writer-agent', str(resolve_writer_embedding_directory(WORKFLOW_ROOT_DIRECTORY / '.model').relative_to(WORKFLOW_ROOT_DIRECTORY)), '.local/model-preparation/writer-model'], 'llama.cpp 고정 소스와 작가 Python 패키지', '작가 생성 모델과 임베딩 모델 두 개 (기존 파일 검증 후 재사용)'),
        HERMES_RUNTIME_SCOPE: (['.local/hermes-agent-runtime'], '고정 Hermes 소스와 잠금 Python 패키지', '없음'),
        HERMES_OFFICIAL_SCOPE: ([str(Path.home() / '.hermes'), str(Path.home() / '.local/bin')], '공식 고정 설치기·Hermes 소스·Python 및 도구 의존성', '없음'),
        HERMES_AGENT_SCOPE: (['.local/hermes-agent-runtime', '.local/hermes-independent/venv'], '고정 Hermes 소스와 잠금 Python 패키지 및 MCP 선택 의존성', '없음'),
        HERMES_INDEPENDENT_SCOPE: (['.local/hermes-independent/venv'], '고정 Hermes 잠금 Python 패키지와 MCP 선택 의존성', '없음'),
        HERMES_MCP_SCOPE: (['.local/hermes-mcp'], 'MCP 잠금 Python 패키지', '없음'),
        LEGACY_SCOPE: ([str(current_management_path), str(current_ui_path), '.venv', *current_renderer_paths], '관리 및 이미지 Python 패키지와 고정 소스', '없음'),
    }
    current_target_paths, current_download_description, current_model_description = current_scope_records[selected_setup_scope]
    if selected_setup_scope == HERMES_OFFICIAL_SCOPE:
        current_target_paths = [*current_target_paths, str(Path.home() / '.bashrc'), str(Path.home() / '.profile')]
    if update and selected_setup_scope == HERMES_AGENT_SCOPE:
        from workflow.domains.hermes_agent.runtime_integrity import HERMES_RUNTIME_REVISION
        current_target_paths = ['.local/hermes-independent/releases/' + HERMES_RUNTIME_REVISION]
        current_download_description = '고정 Hermes 소스와 잠금 Python 패키지 및 MCP 선택 의존성'
    current_missing_requirements = []
    current_existing_blockers = []
    if selected_setup_scope == HERMES_OFFICIAL_SCOPE:
        for executable in ('git', 'curl', 'bash', 'tar'):
            if not shutil.which(executable):
                current_missing_requirements.append(f'공식 Hermes 설치에 필요한 실행 파일이 없습니다: {executable}')
        if os.geteuid() == 0:
            current_existing_blockers.append('시스템 설치를 방지하기 위해 일반 사용자로 실행하세요.')
        official = Path.home() / '.hermes/hermes-agent'
        if official.is_symlink() or (official.exists() and not official.is_dir()):
            current_existing_blockers.append('공식 Hermes 설치 경로를 확인하세요: ' + str(official))
        elif official.is_dir() and not (official / '.hermes-bootstrap-complete').is_file():
            current_existing_blockers.append('미완료 또는 미관리 공식 Hermes 설치가 있습니다: ' + str(official))
    current_protected_paths = {KIMODO_RUNTIME_SCOPE: WORKFLOW_ROOT_DIRECTORY / '.local/venvs/kimodo-rocm'}
    current_protected_path = current_protected_paths.get(selected_setup_scope)
    if current_protected_path is not None and (current_protected_path.exists() or current_protected_path.is_symlink()):
        current_existing_blockers.append('기존 전용 환경은 자동 변경하지 않습니다: ' + str(current_protected_path))
    if (selected_setup_scope in (RENDERER_SCOPE, KIMODO_RUNTIME_SCOPE, DEMUCS_RUNTIME_SCOPE) or
            selected_setup_scope == WRITER_RUNTIME_SCOPE and not (WORKFLOW_ROOT_DIRECTORY / '.local/writer-agent/prepared.json').is_file()) and not (current_management_path / 'bin/python').is_file():
        current_missing_requirements.append('관리 Python이 없습니다: setup --scope management를 먼저 실행하세요.')
    if selected_setup_scope in (RENDERER_SCOPE, LEGACY_SCOPE):
        for current_renderer_name in ('field', 'battle'):
            if not (current_frontend_path / f'packages/{current_renderer_name}-renderer/package.json').is_file():
                current_missing_requirements.append(f'프론트엔드 {current_renderer_name} 렌더러 package.json이 없습니다.')
        if not shutil.which('npm'):
            current_missing_requirements.append('npm 실행 파일이 없습니다.')
        for current_package_name in ('esbuild', 'phaser', 'yaml'):
            if not (current_frontend_path / 'node_modules' / current_package_name / 'package.json').is_file():
                current_missing_requirements.append(f'프론트엔드 Node 의존성이 없습니다: {current_package_name}. 프론트엔드에서 npm ci를 실행하세요.')
    current_hermes_path = WORKFLOW_ROOT_DIRECTORY / '.local/hermes-agent-runtime'
    current_writer_manifest = WORKFLOW_ROOT_DIRECTORY / '.local/writer-agent/prepared.json'
    current_requires_uv = (selected_setup_scope in (KIMODO_RUNTIME_SCOPE, SFX_RUNTIME_SCOPE) or
        selected_setup_scope in (HERMES_INDEPENDENT_SCOPE, HERMES_AGENT_SCOPE) or
        selected_setup_scope == HERMES_RUNTIME_SCOPE and not (current_hermes_path.exists() or current_hermes_path.is_symlink()) or
        selected_setup_scope == WRITER_RUNTIME_SCOPE and not current_writer_manifest.is_file())
    if current_requires_uv:
        current_uv_path = current_management_path / 'bin/uv'
        if not (current_uv_path.is_file() and os.access(current_uv_path, os.X_OK)) and not shutil.which('uv'):
            current_missing_requirements.append('uv 실행 파일이 없습니다: setup --scope management를 확인하세요.')
    if selected_setup_scope in (KIMODO_RUNTIME_SCOPE, HERMES_RUNTIME_SCOPE, HERMES_INDEPENDENT_SCOPE, HERMES_AGENT_SCOPE, HERMES_OFFICIAL_SCOPE) and not shutil.which('git'):
        current_missing_requirements.append('git 실행 파일이 없습니다.')
    if selected_setup_scope == HERMES_INDEPENDENT_SCOPE and not (current_hermes_path / 'prepared-local.json').is_file():
        current_missing_requirements.append('고정 Hermes 소스가 없습니다: setup --scope hermes-runtime을 먼저 실행하세요.')
    try:
        current_workspace_free_mib = shutil.disk_usage(WORKFLOW_ROOT_DIRECTORY).free // (1024 * 1024)
    except OSError:
        current_workspace_free_mib = None
    result = {'scope': selected_setup_scope, 'targets': list(dict.fromkeys(current_target_paths)),
            'workspace_free_mib': current_workspace_free_mib,
            'downloads': current_download_description, 'models': current_model_description,
            'download_size': '설치 상태와 패키지 배포에 따라 달라 사전 확인 불가',
            'missing_requirements': current_missing_requirements, 'existing_blockers': current_existing_blockers,
            'limitations': ('업데이트 후보만 준비하며 운영 실행본에 적용하거나 서버를 재시작하지 않습니다. ' if update else
                            'SLIME 대화는 공식 사용자 경로의 Hermes를 기본으로 사용합니다. 공식 설치기가 사용자 셸 설정을 변경할 수 있습니다. ' if selected_setup_scope == HERMES_OFFICIAL_SCOPE else '') +
                           '경로는 저장소 기준이며 일부 로그·캐시·잠금 파일이 추가됩니다. 여유 공간은 워크플로우 저장소 기준이며 다른 저장 위치·캐시의 공간이나 설치 성공을 보장하지 않습니다.'}
    if selected_setup_scope in ENGINE_SETUP_SCOPES:
        try:
            wheel = management_engine_wheel(WORKFLOW_ROOT_DIRECTORY)
        except (OSError, ValueError) as error:
            current_missing_requirements.append(f'엔진 배포본 확인 실패 — {error}')
        else:
            result[ENGINE_PLAN_FIELD] = wheel.relative_to(WORKFLOW_ROOT_DIRECTORY).as_posix()
    if update and selected_setup_scope == HERMES_OFFICIAL_SCOPE:
        from workflow.domains.hermes_agent.official_install import describe_official_update
        result['downloads'] = '계획 조회에서 설치·업데이트 다운로드 없음'
        result['download_size'] = '해당 없음'
        result['official_update_plan'] = describe_official_update(Path.home())
        result['limitations'] = ('공식 계획은 Hermes 프로세스의 재시작 계획이며 SLIME 대화·GPU 작업의 안전을 보장하지 않습니다. '
                                 '공식 업데이트 적용은 아직 지원하지 않습니다. 조회 시 공식 설치 잠금이 사용될 수 있습니다.')
    return result


def print_management_setup_plan(selected_setup_scope, *, update=False, register_bashrc=False):
    print(json.dumps(describe_management_setup(selected_setup_scope, update=update, register_bashrc=register_bashrc), ensure_ascii=False, indent=2), flush=True)
