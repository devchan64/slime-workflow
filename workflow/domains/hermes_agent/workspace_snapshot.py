"""사용자의 현재 파일을 별도 저장소에 복사해 검토 가능한 변경 기준을 만든다."""
from collections.abc import Iterator, Sequence
import os
from pathlib import Path
import shutil
import stat
import subprocess
from tempfile import TemporaryDirectory
from typing import NamedTuple

SNAPSHOT_SIZE_KEY = 'size_bytes'
MAXIMUM_SNAPSHOT_BYTES = 2 * 1024 * 1024 * 1024


class SnapshotSourceChanged(ValueError):
    """스냅샷 준비 중 원본이 바뀌어 일관된 복사본을 만들지 못했다."""


COMPATIBILITY_LINKS = {
    'gui': 'tools/management/gui',
    'generators': 'tools/management/generators',
    'baseline': 'tools/management/baseline',
    'tools/management/ui': 'gui/ui',
}


GIT_EXECUTABLE_NAME = 'git'
GIT_WORKING_DIRECTORY_OPTION = '-C'
GIT_PATH_TERMINATOR = b'\0'
SNAPSHOT_SOURCE_ARGUMENTS = ('ls-files', '--cached', '--others', '--exclude-standard', '-z')
GIT_VARIABLE_PREFIX = 'GIT_'
WORKSPACE_GIT_ENVIRONMENT = {
    'GIT_CONFIG_NOSYSTEM': '1',
    'GIT_CONFIG_GLOBAL': os.devnull,
    'GIT_CONFIG_SYSTEM': os.devnull,
    'GIT_TERMINAL_PROMPT': '0',
}


def workspace_git_environment() -> dict[str, str]:
    """부모 프로세스가 지정한 Git 저장소나 인덱스를 사용하지 않는다."""
    git_process_environment = {
        environment_variable_name: environment_variable_value
        for environment_variable_name, environment_variable_value in os.environ.items()
        if not environment_variable_name.startswith(GIT_VARIABLE_PREFIX)
    }
    git_process_environment.update(WORKSPACE_GIT_ENVIRONMENT)
    return git_process_environment


def run_snapshot_git_command(snapshot_repository_path: str | Path, snapshot_argument_values: Sequence[str]) -> bytes:
    """지정한 저장소에서 실행하고 경로를 손실 없이 읽을 수 있도록 표준 출력을 바이트로 반환한다."""
    snapshot_git_command = [
        GIT_EXECUTABLE_NAME, GIT_WORKING_DIRECTORY_OPTION, str(snapshot_repository_path), *snapshot_argument_values,
    ]
    snapshot_git_result = subprocess.run(
        snapshot_git_command,
        env=workspace_git_environment(),
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    return snapshot_git_result.stdout


def decode_git_paths(git_output_bytes: bytes) -> Iterator[str]:
    """Git -z 출력의 NUL만 구분자로 사용해 파일명의 탭과 줄바꿈을 보존한다."""
    for relative_path_bytes in git_output_bytes.split(GIT_PATH_TERMINATOR):
        if relative_path_bytes:
            yield os.fsdecode(relative_path_bytes)


def list_snapshot_source_files(source_repository_path: str | Path) -> list[str]:
    """삭제 여부를 비교할 수 있도록 작업 트리에서 사라진 추적 파일도 목록에 남긴다."""
    snapshot_file_bytes = run_snapshot_git_command(source_repository_path, SNAPSHOT_SOURCE_ARGUMENTS)
    return sorted(set(decode_git_paths(snapshot_file_bytes)))


FORBIDDEN_SOURCE_COMPONENTS = ('', '..', '.git')
SNAPSHOT_HEAD_ARGUMENTS = ('rev-parse', 'HEAD')


class SnapshotSourceState(NamedTuple):
    source_device_id: int
    source_inode_number: int
    file_size_bytes: int
    modification_time_ns: int
    metadata_change_time_ns: int
    source_file_mode: int


def _snapshot_source_state(source_file_stat: os.stat_result) -> SnapshotSourceState:
    return SnapshotSourceState(
        source_device_id=source_file_stat.st_dev,
        source_inode_number=source_file_stat.st_ino,
        file_size_bytes=source_file_stat.st_size,
        modification_time_ns=source_file_stat.st_mtime_ns,
        metadata_change_time_ns=source_file_stat.st_ctime_ns,
        source_file_mode=source_file_stat.st_mode,
    )


def read_snapshot_source_state(
    source_repository_path: Path,
    snapshot_relative_name: str,
    *,
    workspace_links: dict[str, str] | None = None,
) -> tuple[Path, SnapshotSourceState | None]:
    """허용된 링크는 대상 대신 링크 자체를 기록한다. 삭제됐거나 이전 경로에만 남은 항목은 상태가 없다."""
    snapshot_relative_path = Path(snapshot_relative_name)
    if snapshot_relative_path.is_absolute() or any(
        snapshot_path_component in FORBIDDEN_SOURCE_COMPONENTS for snapshot_path_component in snapshot_relative_path.parts
    ):
        raise ValueError('허용되지 않는 작업 공간 경로입니다.')

    source_current_path = source_repository_path
    for snapshot_path_component in snapshot_relative_path.parts:
        source_current_path = source_current_path / snapshot_path_component
        if not source_current_path.is_symlink():
            continue
        current_link_name = source_current_path.relative_to(source_repository_path).as_posix()
        allowed_link_targets = {**COMPATIBILITY_LINKS, **(workspace_links or {})}
        if current_link_name not in allowed_link_targets or os.readlink(source_current_path) != allowed_link_targets[current_link_name]:
            raise ValueError(f'심볼릭 링크는 격리 작업에 포함할 수 없습니다: {snapshot_relative_name}')
        if current_link_name != snapshot_relative_name:
            # 이전 추적 파일은 이동된 원본이 새 경로에서 별도로 복사된다.
            return source_current_path, None
        return source_current_path, _snapshot_source_state(source_current_path.lstat())

    try:
        source_current_stat = source_current_path.stat()
    except FileNotFoundError:
        return source_current_path, None
    # 링크가 디렉터리로 바뀌어도 Git은 이전 링크와 새 파일을 함께 나열할 수 있다.
    if snapshot_relative_name in COMPATIBILITY_LINKS and stat.S_ISDIR(source_current_stat.st_mode):
        return source_current_path, None
    if not stat.S_ISREG(source_current_stat.st_mode):
        raise ValueError(f'일반 파일이 아닙니다: {snapshot_relative_name}')
    return source_current_path, _snapshot_source_state(source_current_stat)


def _verify_source_unchanged(
    source_repository_path: Path,
    snapshot_relative_name: str,
    source_original_state: SnapshotSourceState | None,
    workspace_link_targets: dict[str, str] | None,
) -> None:
    """처음에 없던 추적 파일이 복사 도중 다시 생긴 경우도 원본 변경으로 처리한다."""
    _, source_finished_state = read_snapshot_source_state(
        source_repository_path, snapshot_relative_name, workspace_links=workspace_link_targets,
    )
    if source_original_state != source_finished_state:
        raise SnapshotSourceChanged(f'격리 작업 복사 중 원본이 변경됐습니다: {snapshot_relative_name}')


SNAPSHOT_BASELINE_COMMANDS = (
    ('init', '-q'),
    ('config', 'user.name', 'Hermes Sandbox'),
    ('config', 'user.email', 'hermes-sandbox@localhost'),
    ('add', '-f', '--all'),
    ('commit', '-q', '--allow-empty', '-m', 'chore: 격리 작업 기준 생성'),
)
SNAPSHOT_STAGE_CHANGES = ('add', '--all')
SNAPSHOT_DIFF_ARGUMENTS = ('diff', '--cached', '--binary', '--no-ext-diff')
GIT_PATH_SEPARATOR = '--'
SNAPSHOT_COMMIT_LENGTH = 40
SNAPSHOT_COMMIT_DIGITS = '0123456789abcdef'


def _create_snapshot_baseline(snapshot_workspace_path: Path) -> str:
    """원본에서 이미 선별한 파일은 무시 규칙과 관계없이 모두 기준에 포함한다.

    Git 명령이 실패하면 즉시 중단하며 그때까지 생성된 격리 사본과 Git 기록은 남는다.
    """
    for baseline_command_arguments in SNAPSHOT_BASELINE_COMMANDS:
        run_snapshot_git_command(snapshot_workspace_path, baseline_command_arguments)
    baseline_commit_bytes = run_snapshot_git_command(snapshot_workspace_path, SNAPSHOT_HEAD_ARGUMENTS)
    return baseline_commit_bytes.decode('ascii').strip()


def copy_snapshot_source_files(source_repository_path, snapshot_workspace_path, *, workspace_links=None):
    """추적 파일과 무시되지 않은 신규 파일의 현재 내용을 복사한다.

    고정된 호환 링크만 링크 자체로 복사하고 그 외 심볼릭 링크와 특수 파일은 거부한다.
    복사 중 바뀐 파일과 목록 변경은 조용히 부분 상태를 만들지 않고 실패한다.
    """
    source_repository_path = Path(source_repository_path).resolve(strict=True)
    snapshot_workspace_path = Path(snapshot_workspace_path)
    if snapshot_workspace_path.exists():
        raise ValueError('격리 작업 공간이 이미 존재합니다.')
    snapshot_source_head = run_snapshot_git_command(source_repository_path, SNAPSHOT_HEAD_ARGUMENTS).strip()
    snapshot_source_names = list_snapshot_source_files(source_repository_path)
    snapshot_workspace_path.mkdir(parents=True)
    snapshot_total_bytes = 0
    snapshot_source_states = {}
    for snapshot_relative_name in snapshot_source_names:
        snapshot_relative_path = Path(snapshot_relative_name)
        source_current_path, source_original_state = read_snapshot_source_state(source_repository_path, snapshot_relative_name, workspace_links=workspace_links)
        snapshot_source_states[snapshot_relative_name] = source_original_state
        if source_original_state is None:
            continue
        snapshot_total_bytes += source_original_state.file_size_bytes
        if snapshot_total_bytes > MAXIMUM_SNAPSHOT_BYTES:
            raise ValueError('격리 작업 파일이 최대 크기를 초과했습니다.')
        snapshot_current_path = snapshot_workspace_path / snapshot_relative_path
        snapshot_current_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_current_path, snapshot_current_path, follow_symlinks=False)
        _verify_source_unchanged(source_repository_path, snapshot_relative_name, source_original_state, workspace_links)

    if (
        snapshot_source_names != list_snapshot_source_files(source_repository_path)
        or snapshot_source_head != run_snapshot_git_command(source_repository_path, SNAPSHOT_HEAD_ARGUMENTS).strip()
    ):
        raise SnapshotSourceChanged('격리 작업 복사 중 원본 목록 또는 HEAD가 변경됐습니다.')
    # 앞서 복사를 마친 파일도 후속 파일을 복사하는 동안 바뀔 수 있다.
    for snapshot_relative_name, source_original_state in snapshot_source_states.items():
        _verify_source_unchanged(source_repository_path, snapshot_relative_name, source_original_state, workspace_links)
    snapshot_baseline_commit = _create_snapshot_baseline(snapshot_workspace_path)
    snapshot_copied_count = sum(snapshot_state_value is not None for snapshot_state_value in snapshot_source_states.values())
    return {
        'source_head': snapshot_source_head.decode('ascii'),
        'baseline_commit': snapshot_baseline_commit,
        'file_count': snapshot_copied_count,
        'deleted_file_count': len(snapshot_source_names) - snapshot_copied_count,
        SNAPSHOT_SIZE_KEY: snapshot_total_bytes,
    }


def collect_snapshot_change_diff(snapshot_workspace_path: str | Path, snapshot_baseline_commit: str) -> bytes:
    """기준 커밋 형식을 확인한 뒤 격리 인덱스를 갱신한다. 비교 실패 시에도 갱신된 인덱스는 남는다."""
    snapshot_workspace_path = Path(snapshot_workspace_path)
    if len(snapshot_baseline_commit) != SNAPSHOT_COMMIT_LENGTH or any(
        snapshot_hex_digit not in SNAPSHOT_COMMIT_DIGITS for snapshot_hex_digit in snapshot_baseline_commit
    ):
        raise ValueError('격리 작업 기준 커밋 형식 오류')
    run_snapshot_git_command(snapshot_workspace_path, SNAPSHOT_STAGE_CHANGES)
    return run_snapshot_git_command(
        snapshot_workspace_path, [*SNAPSHOT_DIFF_ARGUMENTS, snapshot_baseline_commit, GIT_PATH_SEPARATOR],
    )


WORKFLOW_REPOSITORY_NAME = 'slime-workflow'
WORKSPACE_RULES_FILENAME = 'AGENTS.md'
GIT_METADATA_DIRECTORY = '.git'
MULTIPLE_REPOSITORY_MODE = 'multi-repository'
REGISTERED_WORKSPACE_REPOSITORIES = (
    'slime-server',
    'slime-backend',
    WORKFLOW_REPOSITORY_NAME,
    'slime-assets',
    'slime-frontend',
)
REPOSITORY_ROOT_ARGUMENTS = ('rev-parse', '--show-toplevel')


def _validate_repository_root(source_repository_path: Path) -> None:
    """상위 저장소의 하위 폴더나 심볼릭 링크를 독립 저장소로 사용하지 않는다."""
    if source_repository_path.is_symlink() or not source_repository_path.is_dir():
        raise ValueError(f'작업 공간 저장소 경로 오류: {source_repository_path.name}')
    repository_root_bytes = run_snapshot_git_command(source_repository_path, REPOSITORY_ROOT_ARGUMENTS)
    actual_repository_root = Path(os.fsdecode(repository_root_bytes.strip())).resolve()
    if actual_repository_root != source_repository_path.resolve():
        raise ValueError(f'독립 Git 저장소가 아닙니다: {source_repository_path.name}')


def discover_workspace_repositories(workspace_root_path: Path) -> list[tuple[str, Path]]:
    """등록 순서대로 독립 저장소를 찾는다. workflow가 없거나 등록 경로가 잘못되면 복사 전에 중단한다."""
    workspace_repository_paths = []
    for registered_repository_name in REGISTERED_WORKSPACE_REPOSITORIES:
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


class SnapshotRepositoryState(NamedTuple):
    source_head_bytes: bytes
    source_file_states: dict[str, SnapshotSourceState | None]


def _read_repository_state(
    source_repository_path: Path,
    workspace_link_targets: dict[str, str],
) -> SnapshotRepositoryState:
    """파일 목록과 HEAD를 매번 다시 읽어 복사 도중 추가되거나 삭제된 파일도 감지한다."""
    snapshot_source_names = list_snapshot_source_files(source_repository_path)
    source_head_bytes = run_snapshot_git_command(source_repository_path, SNAPSHOT_HEAD_ARGUMENTS).strip()
    source_file_states = {}
    for snapshot_relative_name in snapshot_source_names:
        _, source_file_state = read_snapshot_source_state(
            source_repository_path, snapshot_relative_name, workspace_links=workspace_link_targets,
        )
        source_file_states[snapshot_relative_name] = source_file_state
    return SnapshotRepositoryState(source_head_bytes, source_file_states)


def _validate_workspace_link(
    workspace_root_path: Path,
    source_link_path: Path,
    repository_file_names: dict[str, set[str]],
) -> str:
    """실제 대상이 복사 목록에 있을 때만 링크에 기록된 원래 상대 경로를 반환한다."""
    workspace_link_name = source_link_path.relative_to(workspace_root_path).as_posix()
    original_link_target = os.readlink(source_link_path)
    if os.path.isabs(original_link_target):
        raise ValueError(f'절대 심볼릭 링크는 허용되지 않습니다: {workspace_link_name}')
    resolved_link_target = source_link_path.resolve(strict=True)
    if not resolved_link_target.is_file() or not resolved_link_target.is_relative_to(workspace_root_path):
        raise ValueError(f'작업 공간 밖 심볼릭 링크입니다: {workspace_link_name}')

    workspace_relative_target = resolved_link_target.relative_to(workspace_root_path)
    target_repository_name = workspace_relative_target.parts[0]
    target_file_names = repository_file_names.get(target_repository_name)
    repository_relative_target = workspace_relative_target.relative_to(target_repository_name).as_posix()
    if target_file_names is None or repository_relative_target not in target_file_names:
        raise ValueError(f'스냅샷에 포함되지 않은 링크 대상입니다: {workspace_link_name}')
    return original_link_target


def _collect_workspace_links(
    workspace_root_path: Path,
    workspace_repository_paths: list[tuple[str, Path]],
) -> dict[str, dict[str, str]]:
    """저장소 간 링크도 확인할 수 있도록 모든 저장소의 복사 목록을 먼저 수집한다."""
    repository_file_names = {
        source_repository_name: set(list_snapshot_source_files(source_repository_path))
        for source_repository_name, source_repository_path in workspace_repository_paths
    }
    workspace_link_targets = {}
    for source_repository_name, source_repository_path in workspace_repository_paths:
        repository_link_targets = {}
        for snapshot_relative_name in repository_file_names[source_repository_name]:
            source_link_path = source_repository_path / snapshot_relative_name
            if not source_link_path.is_symlink() or snapshot_relative_name in COMPATIBILITY_LINKS:
                continue
            repository_link_targets[snapshot_relative_name] = _validate_workspace_link(
                workspace_root_path, source_link_path, repository_file_names,
            )
        workspace_link_targets[source_repository_name] = repository_link_targets
    return workspace_link_targets


SNAPSHOT_PREPARATION_PREFIX = 'workspace-preparation-'
SNAPSHOT_CANDIDATE_DIRECTORY = 'workspace'


def _copy_workspace_repositories(
    snapshot_root_path: Path,
    workspace_repository_paths: list[tuple[str, Path]],
    workspace_link_targets: dict[str, dict[str, str]],
) -> tuple[dict[str, dict], int]:
    """전체 기준 커밋에 파일이 직접 포함되도록 복사본의 저장소별 Git 기록만 제거한다."""
    repository_copy_results = {}
    total_snapshot_bytes = 0
    for source_repository_name, source_repository_path in workspace_repository_paths:
        repository_snapshot_path = snapshot_root_path / source_repository_name
        repository_copy_result = copy_snapshot_source_files(
            source_repository_path,
            repository_snapshot_path,
            workspace_links=workspace_link_targets[source_repository_name],
        )
        total_snapshot_bytes += repository_copy_result[SNAPSHOT_SIZE_KEY]
        if total_snapshot_bytes > MAXIMUM_SNAPSHOT_BYTES:
            raise ValueError('전체 격리 작업 파일이 최대 크기를 초과했습니다.')
        repository_copy_results[source_repository_name] = repository_copy_result
        shutil.rmtree(repository_snapshot_path / GIT_METADATA_DIRECTORY)
    return repository_copy_results, total_snapshot_bytes


def copy_multi_repository_workspace(source_root: str | Path, snapshot_root: str | Path) -> dict:
    """여러 독립 저장소를 하나의 격리 기준으로 고정한다.

    복사 중 실패하면 일부 파일이 남을 수 있다. 임시 사본 정리와 재시도는
    copy_multi_repository_workspace_with_retry에서 담당한다.
    """
    source_root = Path(source_root).resolve(strict=True)
    snapshot_root = Path(snapshot_root)
    workspace_repository_paths = discover_workspace_repositories(source_root)
    if snapshot_root.exists():
        raise ValueError('격리 작업 공간이 이미 존재합니다.')
    workspace_rules_path = source_root / WORKSPACE_RULES_FILENAME
    if workspace_rules_path.is_symlink() or not workspace_rules_path.is_file():
        raise ValueError('작업 공간 지침을 확인할 수 없습니다.')
    workspace_rules_bytes = workspace_rules_path.read_bytes()
    workspace_link_targets = _collect_workspace_links(source_root, workspace_repository_paths)
    initial_repository_states = {
        source_repository_name: _read_repository_state(
            source_repository_path, workspace_link_targets[source_repository_name],
        )
        for source_repository_name, source_repository_path in workspace_repository_paths
    }

    snapshot_root.mkdir(parents=True)
    (snapshot_root / WORKSPACE_RULES_FILENAME).write_bytes(workspace_rules_bytes)
    repository_copy_results, total_snapshot_bytes = _copy_workspace_repositories(
        snapshot_root, workspace_repository_paths, workspace_link_targets,
    )

    if workspace_rules_path.read_bytes() != workspace_rules_bytes:
        raise SnapshotSourceChanged('작업 공간 지침이 복사 중 변경되었습니다.')
    for source_repository_name, source_repository_path in workspace_repository_paths:
        final_repository_state = _read_repository_state(
            source_repository_path, workspace_link_targets[source_repository_name],
        )
        if final_repository_state != initial_repository_states[source_repository_name]:
            raise SnapshotSourceChanged('다중 저장소 스냅샷 복사 중 원본이 변경되었습니다.')

    snapshot_baseline_commit = _create_snapshot_baseline(snapshot_root)
    return {
        'source_heads': {
            source_repository_name: repository_copy_result['source_head']
            for source_repository_name, repository_copy_result in repository_copy_results.items()
        },
        'baseline_commit': snapshot_baseline_commit,
        'file_count': sum(repository_copy_result['file_count'] for repository_copy_result in repository_copy_results.values()),
        'deleted_file_count': sum(
            repository_copy_result['deleted_file_count'] for repository_copy_result in repository_copy_results.values()
        ),
        SNAPSHOT_SIZE_KEY: total_snapshot_bytes,
        'workspace_mode': MULTIPLE_REPOSITORY_MODE,
    }


def _prepare_snapshot_candidate(source_root_path: str | Path, snapshot_root_path: Path) -> dict:
    """완성된 사본만 최종 경로로 옮긴다. 준비 중 대상이 생기면 임시 사본만 폐기한다."""
    with TemporaryDirectory(prefix=SNAPSHOT_PREPARATION_PREFIX, dir=snapshot_root_path.parent) as temporary_directory_path:
        snapshot_candidate_path = Path(temporary_directory_path) / SNAPSHOT_CANDIDATE_DIRECTORY
        snapshot_baseline_record = copy_multi_repository_workspace(source_root_path, snapshot_candidate_path)
        if snapshot_root_path.exists() or snapshot_root_path.is_symlink():
            raise ValueError('격리 작업 공간이 준비 중 생성되었습니다.')
        snapshot_candidate_path.rename(snapshot_root_path)
        return snapshot_baseline_record


def copy_multi_repository_workspace_with_retry(source_root: str | Path, snapshot_root: str | Path) -> dict:
    """원본 변경에 한해 새 임시 경로에서 한 번 더 시도한다. 두 번째 실패는 호출자에게 전달한다."""
    snapshot_root_path = Path(snapshot_root)
    if snapshot_root_path.exists() or snapshot_root_path.is_symlink():
        raise ValueError('격리 작업 공간이 이미 존재합니다.')
    try:
        return _prepare_snapshot_candidate(source_root, snapshot_root_path)
    except SnapshotSourceChanged:
        print('작업 공간이 복사 중 변경되어 격리 사본을 한 번 다시 준비합니다.', flush=True)
    return _prepare_snapshot_candidate(source_root, snapshot_root_path)
