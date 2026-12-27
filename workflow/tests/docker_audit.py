"""비동기 Docker 전체 회귀 접수와 완료 보고서 조회."""
import fcntl
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from workflow.common.engine_distribution import CHECKSUM_FILE, ENGINE_VENDOR, REQUIREMENTS, management_engine_wheel
from workflow.tests.audit_timing import stage, write_stages
from workflow.tests.audit_options import container_options

RUNS = ROOT / '.tmp/test/docker-audit'
AUDIT_USER_ENV = 'USER=regression'
NPM_PACKAGE_ROOT = 'package'
IMAGE_FILES = (
    f'{ENGINE_VENDOR}/{CHECKSUM_FILE}', f'{ENGINE_VENDOR}/engine_distribution.py',
    'workflow/domains/hermes_agent/documents/requirements-ontology.txt',
    REQUIREMENTS, 'workflow/requirements.txt', 'generators/hermes_agent/requirements-mcp.lock',
    'gui/package.json', 'gui/package-lock.json',
)


def prepare_image_context(root: Path, build: Path) -> None:
    """작업 접수 후 배포본이 바뀔 수 있으므로 복사 시점에 선택하고 복사본도 대조한다."""
    wheel = management_engine_wheel(root)
    for name in (*IMAGE_FILES, wheel.relative_to(root)):
        (build / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / name, build / name)
    shutil.copyfile(root / 'workflow/tests/docker/Dockerfile', build / 'Dockerfile')
    management_engine_wheel(build)


def publish(path, record):
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(record, ensure_ascii=False, indent=2) + '\n')
    temporary.replace(path)


def submit():
    run = RUNS / uuid4().hex
    run.mkdir(parents=True, mode=0o700)
    report = run / 'report.json'
    record = dict(submitted_at=time.monotonic(), run_id=run.name, scope='all', status='queued', report_path=str(report))
    with (run / 'worker.lock').open('w') as lock, (run / 'runner.log').open('w') as log:
        fcntl.flock(lock, fcntl.LOCK_EX)
        publish(report, record)
        try:
            subprocess.Popen([sys.executable, str(Path(__file__).resolve()), run.name],
                             start_new_session=True, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                             pass_fds=(lock.fileno(),))
        except OSError as error:
            record.update(status='error', reason=str(error), exit_code=1)
            publish(report, record)
    print(json.dumps(record, ensure_ascii=False))
    return record.get('exit_code', 0)


def result(run_id):
    if not re.fullmatch('[a-f0-9]{32}', run_id) or not (RUNS / run_id / 'report.json').is_file():
        print('등록된 회귀 실행 ID를 입력하세요.', file=sys.stderr)
        return 2
    run = RUNS / run_id
    with (run / 'worker.lock').open() as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            stopped = True
        except BlockingIOError:
            stopped = False
        report = run / 'report.json'
        record = json.loads(report.read_text())
        if stopped and record['status'] in ('queued', 'running'):
            record.update(status='error', reason='작업자가 최종 보고서 작성 전에 종료됐습니다.', exit_code=1)
            publish(report, record)
    print(json.dumps(record, ensure_ascii=False))
    return record.get('exit_code', 0)


def is_baseline_asset_link(repo, relative, link):
    # Only mirror relative links into the asset tree included in the same snapshot.
    if repo.name != 'slime-workflow' or not relative.is_relative_to('baseline'):
        return False
    assets = repo.parent / 'slime-assets' / 'assets'
    source = repo / relative
    target = Path(os.path.normpath(source.parent / link))
    return (not os.path.isabs(link) and target.is_relative_to(assets)
            and source.resolve() == target and target.is_file())


def use_parallel_workers():
    if os.environ.get('SLIME_AUDIT_SERIAL') == '1':
        return False
    try:
        available = next(int(row.split()[1]) for row in Path('/proc/meminfo').read_text().splitlines()
                         if row.startswith('MemAvailable:'))
        return len(os.sched_getaffinity(0)) >= 6 and available >= 8 * 1024 * 1024
    except (OSError, StopIteration, ValueError, AttributeError):
        return False


def copy_snapshot_file(source, output):
    # Clone data only when the filesystem supports copy-on-write. Never hardlink originals.
    if not source.is_symlink() and hasattr(fcntl, 'FICLONE') and source.stat().st_size >= 65536:
        try:
            with source.open('rb') as src, output.open('xb') as dst:
                fcntl.ioctl(dst, fcntl.FICLONE, src.fileno())
        except OSError:
            pass
        else:
            shutil.copystat(source, output)
            return
    shutil.copy2(source, output, follow_symlinks=False)


def copy_repository(destination, name):
    repo = ROOT.parent / name
    files = subprocess.check_output(['git', '-C', str(repo), 'ls-files', '--cached', '--others',
                                     '--exclude-standard', '-z']).split(b'\0')
    target = destination / name
    target.mkdir()
    for entry in filter(None, files):
        relative = Path(os.fsdecode(entry))
        source = repo / relative
        if not source.parent.resolve().is_relative_to(repo):
            raise ValueError(f'저장소 밖을 가리키는 경로: {name}/{relative}')
        if source.is_symlink():
            link = os.readlink(source)
            if os.path.isabs(link) or (not source.resolve().is_relative_to(repo)
                                       and not is_baseline_asset_link(repo, relative, link)):
                raise ValueError(f'저장소 밖을 가리키는 링크: {name}/{relative}')
        elif not source.is_file():
            continue
        output = target / relative
        output.parent.mkdir(parents=True, exist_ok=True)
        copy_snapshot_file(source, output)
    subprocess.run(['git', 'init', '-q', str(target)], check=True)
    subprocess.run(['git', '-C', str(target), '-c', 'core.compression=1', 'add', '-A'], check=True)
    subprocess.run(['git', '-C', str(target), '-c', 'user.name=Regression',
                    '-c', 'user.email=test@localhost', 'commit', '-qm', 'Regression snapshot'], check=True)


def install_snapshot_engine(frontend):
    """호스트의 node_modules 없이 잠금 검증을 통과한 게임 엔진만 임시 작업공간에 설치한다."""
    from workflow.renderer_release import ENGINE, MODULES, VENDOR, pinned_runtime, verify_installed_engine

    version, _ = pinned_runtime(frontend)
    target = frontend / MODULES / ENGINE
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as staging:
        with tarfile.open(frontend / VENDOR / f'slime-engine-{version}.tgz') as archive:
            archive.extractall(staging, filter='data')
        (Path(staging) / NPM_PACKAGE_ROOT).rename(target)
    verify_installed_engine(frontend, version)


def prepare_workspace(destination):
    names = ('slime-workflow', 'slime-assets', 'slime-server', 'slime-frontend')
    with ThreadPoolExecutor(max_workers=4 if use_parallel_workers() else 1) as workers:
        tasks = [workers.submit(copy_repository, destination, name) for name in names]
        for task in tasks:
            task.result()

    from workflow.renderer_release import ADAPTER_REPOSITORY
    install_snapshot_engine(destination / ADAPTER_REPOSITORY)

    # Renderer bundles are gitignored. Only copy files pinned by the snapshot.
    for relative in ('gui/ui/map/vendor/field-renderer', 'gui/ui/battle/vendor/battle-renderer'):
        copy_renderer(destination, Path(relative))


def copy_renderer(destination, relative):
    import yaml
    source = ROOT / relative
    target = destination / 'slime-workflow' / relative
    manifest = yaml.safe_load((target / 'manifest.yaml').read_text())
    files = manifest.get('files') if isinstance(manifest, dict) else None
    if not isinstance(files, dict) or not files:
        raise ValueError('렌더러 manifest에 파일 목록이 없습니다.')
    for name, expected in files.items():
        if not isinstance(name, str) or Path(name).name != name or not isinstance(expected, str) or not re.fullmatch('[a-f0-9]{64}', expected):
            raise ValueError('렌더러 manifest 파일 또는 해시 형식 오류')
        path = source / name
        if path.is_symlink() or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f'렌더러 배포 파일 누락 또는 해시 불일치: {name}')
        shutil.copy2(path, target / name)


def run_groups(command, artifacts, *, parallel):
    from workflow.tests.audit_groups import combine
    def launch(name, args):
        with stage(artifacts, name):
            return subprocess.run(args, cwd=ROOT)

    host_args = [str(ROOT / '.venv/bin/python'), '-m', 'workflow.tests.audit_groups', str(artifacts)]
    with ThreadPoolExecutor(max_workers=1) as pool:
        task = pool.submit(launch, 'host-hermes', host_args)
        if not parallel:
            task.result()
        container = launch('container', command)
        host = task.result()
    try:
        with stage(artifacts, 'aggregate'):
            return combine(artifacts, container.returncode or host.returncode)
    except (OSError, ValueError, KeyError) as error:
        if container.returncode:
            raise subprocess.CalledProcessError(container.returncode, f'docker run (집계 불가: {error})') from error
        raise


def worker(run_id):
    run = RUNS / run_id
    report = run / 'report.json'
    record = json.loads(report.read_text())
    started = record.get('submitted_at', time.monotonic())
    artifacts = run / 'artifacts'
    try:
        artifacts.mkdir()
        parallel = use_parallel_workers()
        record['parallel'] = parallel
        record.update(status='running', runner_log=str(run / 'runner.log'))
        publish(report, record)
        with tempfile.TemporaryDirectory(dir=run) as scratch:
            work = Path(scratch)
            build = work / 'build'
            prepare_image_context(ROOT, build)
            image_id = work / 'image-id'
            with stage(artifacts, 'image'):
                subprocess.run(['docker', 'build', '--iidfile', str(image_id), '-t', 'slime-workflow-audit:local',
                                str(build)], check=True)
            workspace = work / 'workspace'
            workspace.mkdir()
            with stage(artifacts, 'snapshot'):
                prepare_workspace(workspace)
            project = workspace / 'slime-workflow'
            (project / '.venv').symlink_to('/opt/runtime')
            (project / '.local').mkdir(exist_ok=True)
            (project / '.local/hermes-mcp').symlink_to('/opt/hermes-mcp')
            (project / 'gui/node_modules').symlink_to('/opt/deps/gui/node_modules')
            command = ['docker', 'run', '--rm', '--init', '--network', 'none', '--env', 'HOME=/tmp', '--env', AUDIT_USER_ENV,
                       *container_options(), '--user',
                       f'{os.getuid()}:{os.getgid()}', f'--env=SLIME_AUDIT_SERIAL={int(not parallel)}', '-v', f'{workspace}:/workspace',
                       '-v', f'{artifacts}:/report', image_id.read_text().strip(),
                       'python', '-m', 'workflow.tests.docker_audit', '--inside']
            summary = run_groups(command, artifacts, parallel=parallel)
            record.update(summary, status='failed' if summary['exit_code'] else 'passed', result_path=str(artifacts))
            cleanup = time.monotonic()
        record['stages'] = write_stages(artifacts, started)
        record['cleanup_seconds'] = round(time.monotonic() - cleanup, 4)
    except Exception as error:
        record.update(status='error', reason=str(error), exit_code=getattr(error, 'returncode', 1))
    record['elapsed_seconds'] = round(time.monotonic() - started, 2)
    publish(report, record)
    return record['exit_code']


if __name__ == '__main__':
    if sys.argv[1:] == ['--inside']:
        from workflow.tests.audit_groups import run_base
        from workflow.tests.audit_assets import run_assets, CASES
        base_code = run_base(Path('/report'))
        with stage(Path('/report'), 'assets'):
            asset_code = run_assets(CASES)
        sys.exit(base_code or asset_code)
    sys.exit(worker(sys.argv[1]))
