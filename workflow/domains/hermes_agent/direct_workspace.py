"""실제 작업 트리와 별도 Git 기준 기록을 연결한다."""
import os
from pathlib import Path
import subprocess
import stat

from workflow.domains.hermes_agent.workspace_snapshot import list_snapshot_source_files, run_snapshot_git_command

REPOSITORIES = ('slime-server', 'slime-server-private', 'slime-backend', 'slime-workflow', 'slime-assets', 'slime-frontend')


def repositories(root, multi):
    root = Path(root)
    if not multi:
        return [('', root)]
    result = []
    for name in REPOSITORIES:
        path = root / name
        if not path.exists():
            continue
        if path.is_symlink() or not path.is_dir():
            raise ValueError(f'작업 공간 저장소 경로 오류: {name}')
        top = Path(os.fsdecode(run_snapshot_git_command(path, ['rev-parse', '--show-toplevel']).strip())).resolve()
        if top != path.resolve():
            raise ValueError(f'독립 Git 저장소가 아닙니다: {name}')
        result.append((name, path))
    if not any(name == 'slime-workflow' for name, _ in result):
        raise ValueError('작업 공간에 slime-workflow 저장소가 없습니다.')
    return result


def names_for_repositories(repos):
    names = []
    for prefix, repo in repos:
        names.extend((prefix + '/' if prefix else '') + name for name in list_snapshot_source_files(repo))
    return sorted(set(names))


def record_git(control, root, args, data=None):
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
    env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_SYSTEM='/dev/null', GIT_TERMINAL_PROMPT='0')
    return subprocess.run(['git', '--git-dir', str(control / '.git'), '--work-tree', str(root), *args],
                          input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=root, check=True).stdout


def stage_names(control, root, names):
    # A workspace contains nested real Git repositories. git add would treat
    # them as submodules, so populate only our private index from file blobs.
    entries, regular = {}, []
    for name in sorted(set(names)):
        path = root / name
        if '\n' in name or '\r' in name:
            raise ValueError('줄바꿈이 포함된 작업 공간 파일명은 지원하지 않습니다.')
        if any((root / parent).is_symlink() for parent in Path(name).parents if str(parent) != '.'):
            continue
        try:
            mode = path.lstat().st_mode
        except FileNotFoundError:
            entries[name] = ('0', '0' * 40)
            continue
        if stat.S_ISLNK(mode):
            digest = record_git(control, root, ['hash-object', '-w', '--stdin'], os.fsencode(os.readlink(path))).strip().decode('ascii')
            entries[name] = ('120000', digest)
        elif stat.S_ISREG(mode):
            regular.append((name, '100755' if mode & 0o111 else '100644'))
    if regular:
        data = b''.join(os.fsencode(name) + b'\n' for name, _ in regular)
        hashes = record_git(control, root, ['hash-object', '-w', '--no-filters', '--stdin-paths'], data).splitlines()
        if len(hashes) != len(regular):
            raise ValueError('작업 공간 파일 기준을 기록하지 못했습니다.')
        entries.update((name, (mode, digest.decode('ascii'))) for (name, mode), digest in zip(regular, hashes))
    if entries:
        data = b''.join(f'{mode} {digest}\t'.encode() + os.fsencode(name) + b'\0' for name, (mode, digest) in entries.items())
        record_git(control, root, ['update-index', '-z', '--index-info'], data)


def prepare_direct_workspace(root, control, multi):
    root, control = Path(root), Path(control)
    repos = repositories(root, multi)
    # 작업 전 원본 커밋을 남겨 이후 변경이 반영된 사본도 대조할 수 있게 한다.
    original_source_heads = {}
    for current_repo_name, current_repo_path in repos:
        try:
            original_source_heads[current_repo_name] = run_snapshot_git_command(
                current_repo_path, ['rev-parse', '--verify', 'HEAD']).decode('ascii').strip()
        except subprocess.CalledProcessError:
            continue
    control.mkdir()
    if multi:
        for name, _ in repos:
            (control / name).mkdir()
        (control / 'slime-workflow' / '.venv').mkdir()
    (control / '.venv').mkdir(exist_ok=True)
    run_snapshot_git_command(control, ['init', '-q'])
    run_snapshot_git_command(control, ['config', 'user.name', 'Hermes baseline'])
    run_snapshot_git_command(control, ['config', 'user.email', 'hermes-baseline@localhost'])
    names = names_for_repositories(repos)
    if multi and (root / 'AGENTS.md').is_file() and not (root / 'AGENTS.md').is_symlink():
        names.append('AGENTS.md')
    names = [name for name in names if (root / name).exists() or (root / name).is_symlink()]
    stage_names(control, root, names)
    record_git(control, root, ['commit', '-q', '--allow-empty', '-m', 'Hermes 작업 전 기준'])
    commit = record_git(control, root, ['rev-parse', 'HEAD']).decode('ascii').strip()
    return {'source_heads': original_source_heads, 'baseline_commit': commit, 'workspace_mode': 'multi-repository' if multi else 'single-repository',
            'execution_scope': 'direct_workspace', 'file_count': len(names)}, repos


def collect_direct_diff(root, control, baseline, repos):
    tracked = record_git(control, root, ['ls-files', '-z']).split(b'\0')
    names = [os.fsdecode(name) for name in tracked if name] + names_for_repositories(repos)
    stage_names(control, root, names)
    return record_git(control, root, ['diff', '--cached', '--binary', '--no-ext-diff', baseline, '--'])


def direct_mounts(repos, control, multi, *, readonly=False):
    """실제 저장소를 바인드하고 무시 파일과 원본 Git 메타데이터를 가린다."""
    args = []
    for name, repo in repos:
        target = '/workspace/' + name if multi else '/workspace'
        args += ['--ro-bind' if readonly else '--bind', str(repo), target]
        ignored = run_snapshot_git_command(repo, ['ls-files', '--others', '--ignored', '--exclude-standard', '--directory', '-z'])
        ignored_names = {os.fsdecode(value).rstrip('/') for value in ignored.split(b'\0') if value}
        ignored_names.update(('.env', '.open-api-key'))
        for relative in sorted(ignored_names, key=lambda value: (value.count('/'), value)):
            path = repo / relative
            if not path.exists() and not path.is_symlink():
                continue
            if path.is_symlink():
                # Outside host paths are not mounted; internal targets are subject
                # to the same ignored-path masks as their real paths.
                continue
            if path.is_dir():
                args += ['--tmpfs', target + '/' + relative]
            elif path.is_file():
                args += ['--ro-bind', '/dev/null', target + '/' + relative]
        git_path = repo / '.git'
        if git_path.is_dir() and not git_path.is_symlink():
            args += ['--tmpfs', target + '/.git']
        else:
            raise ValueError(f'원본 Git 메타데이터를 보호할 수 없습니다: {name}')
    if not multi:
        args += ['--ro-bind', str(control / '.git'), '/workspace/.git']
    return args
