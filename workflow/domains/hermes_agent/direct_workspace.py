"""실제 작업 트리와 별도 Git 기준 기록을 연결한다."""
import os
from pathlib import Path
import subprocess
import stat

from workflow.domains.hermes_agent.workspace_snapshot import list_snapshot_source_files, run_snapshot_git_command

WORKFLOW_REPOSITORY_NAME = 'slime-workflow'
WORKSPACE_RULES_FILENAME = 'AGENTS.md'
VIRTUAL_ENVIRONMENT_DIRECTORY = '.venv'
SINGLE_REPOSITORY_MODE = 'single-repository'
MULTIPLE_REPOSITORY_MODE = 'multi-repository'
DIRECT_WORKSPACE_SCOPE = 'direct_workspace'
SOURCE_HEAD_ARGUMENTS = ('rev-parse', '--verify', 'HEAD')
BASELINE_SETUP_COMMANDS = (
    ('init', '-q'),
    ('config', 'user.name', 'Hermes baseline'),
    ('config', 'user.email', 'hermes-baseline@localhost'),
)
BASELINE_COMMIT_ARGUMENTS = ('commit', '-q', '--allow-empty', '-m', 'Hermes 작업 전 기준')
BASELINE_HEAD_ARGUMENTS = ('rev-parse', 'HEAD')
REPOSITORIES = ('slime-server', 'slime-backend', WORKFLOW_REPOSITORY_NAME, 'slime-assets', 'slime-frontend')


REPOSITORY_ROOT_ARGUMENTS = ('rev-parse', '--show-toplevel')
SINGLE_REPOSITORY_PREFIX = ''


def _validate_repository_root(source_repository_path: Path) -> None:
    """상위 저장소의 하위 폴더나 심볼릭 링크를 독립 저장소로 사용하지 않는다."""
    if source_repository_path.is_symlink() or not source_repository_path.is_dir():
        raise ValueError(f'작업 공간 저장소 경로 오류: {source_repository_path.name}')
    repository_root_bytes = run_snapshot_git_command(source_repository_path, REPOSITORY_ROOT_ARGUMENTS)
    actual_repository_root = Path(os.fsdecode(repository_root_bytes.strip())).resolve()
    if actual_repository_root != source_repository_path.resolve():
        raise ValueError(f'독립 Git 저장소가 아닙니다: {source_repository_path.name}')


def repositories(root: str | Path, multi: bool) -> list[tuple[str, Path]]:
    """단일 작업은 지정 경로를 그대로 사용한다. 다중 작업은 등록 순서대로 탐색하며 workflow가 필수다."""
    workspace_root_path = Path(root)
    if not multi:
        return [(SINGLE_REPOSITORY_PREFIX, workspace_root_path)]

    workspace_repository_paths = []
    for registered_repository_name in REPOSITORIES:
        source_repository_path = workspace_root_path / registered_repository_name
        if not source_repository_path.exists():
            continue
        _validate_repository_root(source_repository_path)
        workspace_repository_paths.append((registered_repository_name, source_repository_path))

    if not any(
        source_repository_name == WORKFLOW_REPOSITORY_NAME
        for source_repository_name, _ in workspace_repository_paths
    ):
        raise ValueError(f'작업 공간에 {WORKFLOW_REPOSITORY_NAME} 저장소가 없습니다.')
    return workspace_repository_paths


def names_for_repositories(repos: list[tuple[str, Path]]) -> list[str]:
    """여러 저장소의 동명 파일을 구분하도록 작업 공간 기준 상대 경로를 정렬해 반환한다."""
    workspace_file_names = set()
    for repository_path_prefix, source_repository_path in repos:
        for relative_file_name in list_snapshot_source_files(source_repository_path):
            if repository_path_prefix:
                relative_file_name = f'{repository_path_prefix}/{relative_file_name}'
            workspace_file_names.add(relative_file_name)
    return sorted(workspace_file_names)


GIT_METADATA_DIRECTORY = '.git'
GIT_EXECUTABLE_NAME = 'git'
GIT_DIRECTORY_OPTION = '--git-dir'
GIT_WORKTREE_OPTION = '--work-tree'
GIT_VARIABLE_PREFIX = 'GIT_'
BASELINE_GIT_ENVIRONMENT = {
    'GIT_CONFIG_NOSYSTEM': '1',
    'GIT_CONFIG_GLOBAL': os.devnull,
    'GIT_CONFIG_SYSTEM': os.devnull,
    'GIT_TERMINAL_PROMPT': '0',
}


def _baseline_git_environment() -> dict[str, str]:
    """부모 프로세스가 지정한 Git 저장소나 인덱스를 사용하지 않는다."""
    git_process_environment = {
        environment_variable_name: environment_variable_value
        for environment_variable_name, environment_variable_value in os.environ.items()
        if not environment_variable_name.startswith(GIT_VARIABLE_PREFIX)
    }
    git_process_environment.update(BASELINE_GIT_ENVIRONMENT)
    return git_process_environment


def record_git(control: Path, root: Path, args: list[str] | tuple[str, ...], data: bytes | None = None) -> bytes:
    """원본 작업 트리와 별도 Git 저장소를 연결한다. 실패하면 CalledProcessError를 호출자에게 전달한다."""
    baseline_git_command = [
        GIT_EXECUTABLE_NAME,
        GIT_DIRECTORY_OPTION, str(control / GIT_METADATA_DIRECTORY),
        GIT_WORKTREE_OPTION, str(root),
        *args,
    ]
    baseline_git_result = subprocess.run(
        baseline_git_command,
        input=data,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=_baseline_git_environment(),
        cwd=root,
        check=True,
    )
    return baseline_git_result.stdout


GIT_REGULAR_FILE_MODE = '100644'
GIT_EXECUTABLE_FILE_MODE = '100755'
GIT_SYMBOLIC_LINK_MODE = '120000'
GIT_DELETED_FILE_ENTRY = ('0', '0' * 40)
GIT_HASH_LINK_ARGUMENTS = ('hash-object', '-w', '--stdin')
GIT_HASH_FILES_ARGUMENTS = ('hash-object', '-w', '--no-filters', '--stdin-paths')
GIT_UPDATE_INDEX_ARGUMENTS = ('update-index', '-z', '--index-info')
UNSUPPORTED_FILENAME_CHARACTERS = ('\n', '\r')


def _has_symlink_parent(workspace_root_path: Path, relative_file_name: str) -> bool:
    """링크 자체는 기록하되 링크를 거쳐 하위 파일을 읽지 않는다."""
    return any(
        (workspace_root_path / relative_parent_path).is_symlink()
        for relative_parent_path in Path(relative_file_name).parents
        if relative_parent_path != Path()
    )


def _record_symbolic_link(baseline_control_path: Path, workspace_root_path: Path, symbolic_link_path: Path) -> str:
    link_target_bytes = os.fsencode(os.readlink(symbolic_link_path))
    git_object_bytes = record_git(
        baseline_control_path, workspace_root_path, GIT_HASH_LINK_ARGUMENTS, link_target_bytes,
    )
    return git_object_bytes.strip().decode('ascii')


def _record_regular_files(
    baseline_control_path: Path,
    workspace_root_path: Path,
    regular_file_modes: dict[str, str],
) -> dict[str, tuple[str, str]]:
    """Git은 입력 경로 순서대로 객체 ID를 반환한다. 개수가 다르면 인덱스 갱신 전에 중단한다."""
    if not regular_file_modes:
        return {}
    file_path_bytes = b''.join(os.fsencode(relative_file_name) + b'\n' for relative_file_name in regular_file_modes)
    git_object_ids = record_git(
        baseline_control_path, workspace_root_path, GIT_HASH_FILES_ARGUMENTS, file_path_bytes,
    ).splitlines()
    if len(git_object_ids) != len(regular_file_modes):
        raise ValueError('작업 공간 파일 기준을 기록하지 못했습니다.')
    return {
        relative_file_name: (git_file_mode, git_object_id.decode('ascii'))
        for (relative_file_name, git_file_mode), git_object_id in zip(regular_file_modes.items(), git_object_ids)
    }


def _encode_index_entries(private_index_entries: dict[str, tuple[str, str]]) -> bytes:
    """Git update-index -z의 입력은 경로 뒤에 NUL을 붙여 탭이 든 파일명도 보존한다."""
    return b''.join(
        f'{git_file_mode} {git_object_id}\t'.encode('ascii') + os.fsencode(relative_file_name) + b'\0'
        for relative_file_name, (git_file_mode, git_object_id) in private_index_entries.items()
    )


def stage_names(control: Path, root: Path, names: list[str]) -> None:
    """중첩 저장소가 서브모듈로 기록되지 않도록 파일별 객체를 별도 인덱스에 일괄 반영한다.

    파일 처리 중 실패하면 생성한 Git 객체는 남지만 인덱스는 갱신하지 않는다.
    """
    private_index_entries = {}
    regular_file_modes = {}
    for relative_file_name in sorted(set(names)):
        if any(line_break_character in relative_file_name for line_break_character in UNSUPPORTED_FILENAME_CHARACTERS):
            raise ValueError('줄바꿈이 포함된 작업 공간 파일명은 지원하지 않습니다.')
        if _has_symlink_parent(root, relative_file_name):
            continue
        workspace_file_path = root / relative_file_name
        try:
            source_file_mode = workspace_file_path.lstat().st_mode
        except FileNotFoundError:
            private_index_entries[relative_file_name] = GIT_DELETED_FILE_ENTRY
            continue
        if stat.S_ISLNK(source_file_mode):
            link_object_id = _record_symbolic_link(control, root, workspace_file_path)
            private_index_entries[relative_file_name] = (GIT_SYMBOLIC_LINK_MODE, link_object_id)
        elif stat.S_ISREG(source_file_mode):
            regular_file_modes[relative_file_name] = (
                GIT_EXECUTABLE_FILE_MODE if source_file_mode & 0o111 else GIT_REGULAR_FILE_MODE
            )

    private_index_entries.update(_record_regular_files(control, root, regular_file_modes))
    if private_index_entries:
        record_git(control, root, GIT_UPDATE_INDEX_ARGUMENTS, _encode_index_entries(private_index_entries))


def _read_source_heads(workspace_repository_paths: list[tuple[str, Path]]) -> dict[str, str]:
    """첫 커밋이 없는 경우 등 HEAD 조회가 실패한 저장소도 파일 기준에는 포함한다."""
    original_source_heads = {}
    for current_repo_name, current_repo_path in workspace_repository_paths:
        try:
            source_head_bytes = run_snapshot_git_command(current_repo_path, SOURCE_HEAD_ARGUMENTS)
        except subprocess.CalledProcessError:
            continue
        original_source_heads[current_repo_name] = source_head_bytes.decode('ascii').strip()
    return original_source_heads


def _initialize_baseline_repository(
    baseline_control_path: Path,
    workspace_repository_paths: list[tuple[str, Path]],
    has_multiple_repositories: bool,
) -> None:
    """기존 제어 디렉터리는 재사용하지 않는다. 초기화 도중 실패하면 생성된 파일은 남는다."""
    baseline_control_path.mkdir()
    if has_multiple_repositories:
        for current_repo_name, _ in workspace_repository_paths:
            (baseline_control_path / current_repo_name).mkdir()
        (baseline_control_path / WORKFLOW_REPOSITORY_NAME / VIRTUAL_ENVIRONMENT_DIRECTORY).mkdir()
    (baseline_control_path / VIRTUAL_ENVIRONMENT_DIRECTORY).mkdir(exist_ok=True)
    for baseline_setup_arguments in BASELINE_SETUP_COMMANDS:
        run_snapshot_git_command(baseline_control_path, baseline_setup_arguments)


def _select_baseline_files(
    workspace_root_path: Path,
    workspace_repository_paths: list[tuple[str, Path]],
    has_multiple_repositories: bool,
) -> list[str]:
    """다중 저장소의 루트 지침은 일반 파일만 추가하고 저장소 안의 끊어진 링크는 그대로 기록한다."""
    baseline_file_names = names_for_repositories(workspace_repository_paths)
    workspace_rules_path = workspace_root_path / WORKSPACE_RULES_FILENAME
    if has_multiple_repositories and workspace_rules_path.is_file() and not workspace_rules_path.is_symlink():
        baseline_file_names.append(WORKSPACE_RULES_FILENAME)
    return [
        relative_file_name for relative_file_name in baseline_file_names
        if (workspace_root_path / relative_file_name).exists() or (workspace_root_path / relative_file_name).is_symlink()
    ]


def prepare_direct_workspace(root, control, multi) -> tuple[dict, list[tuple[str, Path]]]:
    """원본 인덱스를 건드리지 않고 작업 전 파일을 별도 Git 커밋으로 남긴다."""
    workspace_root_path = Path(root)
    baseline_control_path = Path(control)
    workspace_repository_paths = repositories(workspace_root_path, multi)
    original_source_heads = _read_source_heads(workspace_repository_paths)
    _initialize_baseline_repository(baseline_control_path, workspace_repository_paths, multi)

    baseline_file_names = _select_baseline_files(workspace_root_path, workspace_repository_paths, multi)
    stage_names(baseline_control_path, workspace_root_path, baseline_file_names)
    record_git(baseline_control_path, workspace_root_path, BASELINE_COMMIT_ARGUMENTS)
    baseline_commit_bytes = record_git(baseline_control_path, workspace_root_path, BASELINE_HEAD_ARGUMENTS)
    return {
        'source_heads': original_source_heads,
        'baseline_commit': baseline_commit_bytes.decode('ascii').strip(),
        'workspace_mode': MULTIPLE_REPOSITORY_MODE if multi else SINGLE_REPOSITORY_MODE,
        'execution_scope': DIRECT_WORKSPACE_SCOPE,
        'file_count': len(baseline_file_names),
    }, workspace_repository_paths


TRACKED_FILE_ARGUMENTS = ('ls-files', '-z')
BASELINE_DIFF_ARGUMENTS = ('diff', '--cached', '--binary', '--no-ext-diff')
GIT_PATH_SEPARATOR = '--'


def _tracked_baseline_files(baseline_control_path: Path, workspace_root_path: Path) -> list[str]:
    tracked_file_bytes = record_git(baseline_control_path, workspace_root_path, TRACKED_FILE_ARGUMENTS)
    return [os.fsdecode(relative_path_bytes) for relative_path_bytes in tracked_file_bytes.split(b'\0') if relative_path_bytes]


def collect_direct_diff(root: Path, control: Path, baseline: str, repos: list[tuple[str, Path]]) -> bytes:
    """삭제된 파일까지 비교하도록 별도 인덱스와 현재 작업 트리 양쪽의 경로를 반영한다.

    비교 명령이 실패해도 갱신된 별도 인덱스는 남는다. 원본 인덱스는 수정하지 않는다.
    """
    comparison_file_names = _tracked_baseline_files(control, root)
    comparison_file_names.extend(names_for_repositories(repos))
    stage_names(control, root, comparison_file_names)
    return record_git(control, root, [*BASELINE_DIFF_ARGUMENTS, baseline, GIT_PATH_SEPARATOR])


DIRECT_WORKSPACE_MOUNT = '/workspace'
READ_ONLY_BIND = '--ro-bind'
WRITABLE_BIND_OPTION = '--bind'
EMPTY_DIRECTORY_MOUNT = '--tmpfs'
EMPTY_FILE_SOURCE = '/dev/null'
ALWAYS_MASKED_FILES = ('.env', '.open-api-key')
IGNORED_PATH_ARGUMENTS = ('ls-files', '--others', '--ignored', '--exclude-standard', '--directory', '-z')


def _repository_mask_paths(source_repository_path: Path) -> list[str]:
    """Git 무시 목록에 필수 보호 파일을 더하고 상위 디렉터리부터 마운트한다."""
    ignored_path_bytes = run_snapshot_git_command(source_repository_path, IGNORED_PATH_ARGUMENTS)
    repository_mask_paths = {
        os.fsdecode(relative_path_bytes).rstrip('/')
        for relative_path_bytes in ignored_path_bytes.split(b'\0') if relative_path_bytes
    }
    repository_mask_paths.update(ALWAYS_MASKED_FILES)
    return sorted(repository_mask_paths, key=lambda relative_file_path: (relative_file_path.count('/'), relative_file_path))


def _repository_mask_arguments(source_repository_path: Path, repository_mount_path: str) -> list[str]:
    """링크를 따라 마운트하지 않는다. 작업 공간 내부 대상은 실제 경로에서 가린다."""
    file_mask_arguments = []
    for relative_file_path in _repository_mask_paths(source_repository_path):
        source_file_path = source_repository_path / relative_file_path
        if source_file_path.is_symlink():
            continue
        sandbox_file_path = f'{repository_mount_path}/{relative_file_path}'
        if source_file_path.is_dir():
            file_mask_arguments.extend([EMPTY_DIRECTORY_MOUNT, sandbox_file_path])
        elif source_file_path.is_file():
            file_mask_arguments.extend([READ_ONLY_BIND, EMPTY_FILE_SOURCE, sandbox_file_path])
    return file_mask_arguments


def direct_mounts(repos, control, multi, *, readonly=False) -> list[str]:
    """원본 Git 디렉터리를 가릴 수 없으면 명령 생성을 중단한다.

    단일 저장소만 원본을 가린 자리에 작업 전 기준을 읽기 전용으로 연결한다.
    """
    workspace_mount_arguments = []
    repository_bind_option = READ_ONLY_BIND if readonly else WRITABLE_BIND_OPTION
    for source_repository_name, source_repository_path in repos:
        repository_mount_path = DIRECT_WORKSPACE_MOUNT
        if multi:
            repository_mount_path = f'{DIRECT_WORKSPACE_MOUNT}/{source_repository_name}'
        workspace_mount_arguments.extend([repository_bind_option, str(source_repository_path), repository_mount_path])
        workspace_mount_arguments.extend(_repository_mask_arguments(source_repository_path, repository_mount_path))

        source_metadata_path = source_repository_path / GIT_METADATA_DIRECTORY
        if not source_metadata_path.is_dir() or source_metadata_path.is_symlink():
            raise ValueError(f'원본 Git 메타데이터를 보호할 수 없습니다: {source_repository_name}')
        workspace_mount_arguments.extend([EMPTY_DIRECTORY_MOUNT, f'{repository_mount_path}/{GIT_METADATA_DIRECTORY}'])

    if not multi:
        workspace_mount_arguments.extend([
            READ_ONLY_BIND, str(control / GIT_METADATA_DIRECTORY), f'{DIRECT_WORKSPACE_MOUNT}/{GIT_METADATA_DIRECTORY}',
        ])
    return workspace_mount_arguments
