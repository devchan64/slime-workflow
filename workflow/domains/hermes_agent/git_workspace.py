"""실제 저장소의 제한된 Git 작업. 원격 주소와 자격 증명은 출력하지 않는다."""
import os
import hashlib
from pathlib import Path
import re
import subprocess
from urllib.parse import urlsplit

from workflow.domains.hermes_agent.direct_workspace import repositories

ALLOWED_PUSH_REMOTE = 'origin'


def run_git(repo, args, *, ok=False):
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
    env.update(GIT_TERMINAL_PROMPT='0', GIT_OPTIONAL_LOCKS='0', GIT_CONFIG_NOSYSTEM='1')
    try:
        result = subprocess.run(['git', '-C', str(repo), *args], env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, timeout=120)
    except subprocess.TimeoutExpired:
        raise ValueError('Git 작업 시간이 초과됐습니다. 저장소와 원격 상태를 확인하세요.') from None
    if result.returncode and not ok:
        raise ValueError('Git 작업이 실패했습니다. 저장소 상태와 원격을 확인하세요.')
    return result


def resolve_repos(root, multi):
    return {name or 'slime-workflow': repo for name, repo in repositories(root, multi)}


def remote_identity(repo, name):
    raw = run_git(repo, ['remote', 'get-url', name], ok=True)
    if raw.returncode:
        return {'name': name, 'destination': None}
    value = raw.stdout.decode('utf-8', 'replace').strip()
    if value.startswith(('https://', 'http://', 'ssh://')):
        parsed = urlsplit(value)
        destination = f'{parsed.hostname}{parsed.path}' if parsed.hostname else None
    else:
        match = re.fullmatch(r'[^@/:\s]+@([^/:\s]+):([^\s?#]+)', value)
        destination = match.group(1) + '/' + match.group(2) if match else None
    return {'name': name, 'destination': destination}


def inspect(root, multi):
    result = []
    for name, repo in resolve_repos(root, multi).items():
        branch = run_git(repo, ['branch', '--show-current']).stdout.decode().strip()
        head = run_git(repo, ['rev-parse', 'HEAD']).stdout.decode().strip()
        status = run_git(repo, ['status', '--porcelain=v1', '-z', '--untracked-files=all']).stdout
        remotes = [remote_identity(repo, name) for name in run_git(repo, ['remote']).stdout.decode().splitlines()]
        upstream = run_git(repo, ['rev-parse', '--abbrev-ref', '--symbolic-full-name', '@{upstream}'], ok=True)
        result.append({'repository': name, 'branch': branch, 'head': head,
                       'status': os.fsdecode(status).split('\0')[:-1], 'remotes': remotes,
                       'upstream': upstream.stdout.decode().strip() if not upstream.returncode else None})
    return result


def snapshot_status(root, multi, observed):
    """확인된 변경 목록과 각 파일의 내용을 고정한다. 불명확한 저장소는 제외한다."""
    repos = resolve_repos(root, multi)
    records = {}
    for row in observed:
        try:
            repo = repos[row['repository']]
            statuses = row['status']
            if not isinstance(statuses, list) or not 1 <= len(statuses) <= 100:
                continue
            files = {}
            for item in statuses:
                if not isinstance(item, str) or len(item) < 4 or item[:2] not in (' M', ' D', '??') or item[2] != ' ':
                    raise ValueError('지원하지 않는 Git 상태')
                name = item[3:]
                path = Path(name)
                if path.is_absolute() or not name or any(part in ('.', '..', '.git') for part in path.parts) or name in files:
                    raise ValueError('변경 경로 오류')
                current = repo / path
                if any((repo / parent).is_symlink() for parent in path.parents if str(parent) != '.') or current.is_symlink():
                    raise ValueError('링크 경로 오류')
                if item[:2] == ' D':
                    if current.exists(): raise ValueError('삭제 상태가 변경됐습니다.')
                    files[name] = {'status':item[:2], 'sha256':None, 'mode':None}
                    continue
                fd = os.open(current, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
                try:
                    before = os.fstat(fd)
                    import stat
                    if not stat.S_ISREG(before.st_mode) or before.st_size > 64 * 1024 * 1024:
                        raise ValueError('변경 파일 확인 한도 오류')
                    with os.fdopen(fd, 'rb', closefd=False) as stream:
                        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
                    after = os.fstat(fd)
                    if (before.st_ino, before.st_dev, before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (after.st_ino, after.st_dev, after.st_size, after.st_mtime_ns, after.st_ctime_ns):
                        raise ValueError('변경 파일 확인 중 수정됐습니다.')
                    files[name] = {'status':item[:2], 'sha256':digest, 'mode':before.st_mode}
                finally:
                    os.close(fd)
            records[row['repository']] = {'head':row['head'], 'branch':row['branch'], 'files':files}
        except (OSError, ValueError, KeyError, TypeError):
            continue
    # 상태 조회와 파일 해시 측정 사이에 목록이나 HEAD가 바뀌면 고정하지 않는다.
    latest = {item['repository']:item for item in inspect(root, multi)}
    return {name:record for name, record in records.items()
            if name in latest and latest[name]['head'] == record['head'] and latest[name]['branch'] == record['branch']
            and sorted(latest[name]['status']) == sorted(next(item for item in observed if item['repository'] == name)['status'])}


def commit_and_push(root, multi, request, *, expected_snapshot=None):
    """사용자 원문에 명시된 단일 저장소·경로만 커밋하고 현재 브랜치를 푸시한다."""
    if set(request) != {'repository', 'paths', 'message', 'branch', 'remote', 'head', 'push'}:
        raise ValueError('Git 요청 필드 오류')
    repos = resolve_repos(root, multi)
    repo = repos.get(request['repository']) if isinstance(request['repository'], str) else None
    if repo is None:
        raise ValueError('작업 공간 저장소를 확인하세요.')
    paths, message = request['paths'], request['message']
    if (
        not isinstance(paths, list)
        or not paths
        or len(paths) > 100
        or any((not isinstance(p, str) or not p or p.startswith(('-', ':')) or any((c in p for c in '\x00\n*?[')) or Path(p).is_absolute() or any((part in ('.', '..', '.git') for part in Path(p).parts)) for p in paths))
    ):
        raise ValueError('명시적 파일 경로가 필요합니다.')
    if len(paths) != len(set(paths)) or not isinstance(message, str) or not message.strip() or '\n' in message or len(message) > 200:
        raise ValueError('커밋 메시지 또는 경로 오류')
    if (
        type(request['push']) is not bool
        or request['remote'] != ALLOWED_PUSH_REMOTE
        or not isinstance(request['branch'], str)
        or not re.fullmatch('[A-Za-z0-9][A-Za-z0-9._/-]{0,150}', request['branch'])
        or not re.fullmatch('[0-9a-f]{40}', str(request['head']))
    ):
        raise ValueError('브랜치·원격·기준 커밋 오류')
    if (
        run_git(repo, ['branch', '--show-current']).stdout.decode().strip() != request['branch']
        or run_git(repo, ['rev-parse', 'HEAD']).stdout.decode().strip() != request['head']
    ):
        raise ValueError('저장소 브랜치 또는 HEAD가 변경됐습니다.')
    new_paths = []
    for path in paths:
        target = repo / path
        if target.name == '.env' or target.name.startswith('.env.') or target.name == '.open-api-key' or target.suffix in ('.pem', '.key'):
            raise ValueError('인증정보 경로는 커밋할 수 없습니다.')
        if (
            any(((repo / parent).is_symlink() for parent in Path(path).parents if str(parent) != '.'))
            or target.is_symlink()
            or (target.exists() and (not target.is_file()))
        ):
            raise ValueError('일반 파일 경로만 허용합니다.')
        ignored = run_git(repo, ['check-ignore', '-q', '--', path], ok=True).returncode
        if ignored == 0:
            raise ValueError('Git 무시 파일은 커밋할 수 없습니다.')
        if ignored != 1:
            raise ValueError('Git 무시 여부를 확인할 수 없습니다.')
        if run_git(repo, ['ls-files', '--error-unmatch', '--', path], ok=True).returncode:
            if not target.is_file():
                raise ValueError('선택한 새 파일을 확인할 수 없습니다.')
            new_paths.append(path)
    staged = run_git(repo, ['diff', '--cached', '--name-only', '-z', '--', *paths]).stdout
    if staged:
        raise ValueError('선택한 파일에 기존 스테이징이 있어 보존을 위해 중단합니다.')
    if expected_snapshot is not None:
        current = snapshot_status(root, multi, inspect(root, multi)).get(request['repository'])
        if current != expected_snapshot:
            raise ValueError('선택 이후 파일이나 Git 상태가 변경됐습니다. 다시 확인하세요.')
    if new_paths:
        run_git(repo, ['add', '--intent-to-add', '--', *new_paths])
    try:
        run_git(repo, ['-c', 'core.hooksPath=/dev/null', 'commit', '--only', '--no-verify', '-m', message, '--', *paths])
    except ValueError:
        # 실패 후 새 파일에 다른 스테이징이 생긴 경우는 손대지 않는다.
        if new_paths and run_git(repo, ['rev-parse', 'HEAD']).stdout.decode().strip() == request['head']:
            for path in new_paths:
                if not run_git(repo, ['diff', '--cached', '--name-only', '-z', '--', path]).stdout:
                    run_git(repo, ['reset', '-q', 'HEAD', '--', path])
        raise
    commit = run_git(repo, ['rev-parse', 'HEAD']).stdout.decode().strip()
    parent = run_git(repo, ['rev-parse', f'{commit}^']).stdout.decode().strip()
    if parent != request['head']:
        return {'repository': request['repository'], 'branch': request['branch'], 'commit': commit,
                'pushed': False, 'push_status': 'head_changed'}
    if expected_snapshot is not None:
        for path, expected in expected_snapshot['files'].items():
            blob = run_git(repo, ['show', f'{commit}:{path}'], ok=True)
            if expected['sha256'] is None:
                valid = blob.returncode != 0
            else:
                valid = blob.returncode == 0 and hashlib.sha256(blob.stdout).hexdigest() == expected['sha256']
                entry = run_git(repo, ['ls-tree', '-z', commit, '--', path], ok=True)
                expected_mode = b'100755 ' if expected['mode'] & 0o111 else b'100644 '
                valid = valid and entry.returncode == 0 and entry.stdout.startswith(expected_mode)
            if not valid:
                return {'repository': request['repository'], 'branch': request['branch'], 'commit': commit,
                        'pushed': False, 'push_status': 'content_changed'}
    pushed = False
    if request['push']:
        # Capture errors without exposing remote URLs, credentials or server output.
        pushed = run_git(repo, ['-c', 'core.hooksPath=/dev/null', 'push', ALLOWED_PUSH_REMOTE, f'{commit}:refs/heads/{request["branch"]}'], ok=True).returncode == 0
    return {'repository': request['repository'], 'branch': request['branch'], 'commit': commit, 'pushed': pushed,
            'push_status': ('completed' if pushed else 'unconfirmed') if request['push'] else 'not_requested'}
