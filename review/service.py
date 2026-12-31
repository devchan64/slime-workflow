"""검수 빌드 하나를 실행하면서 별도 스레드로 진행 상황을 제공한다."""
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import argparse
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gui import serve
from workflow.common.review_publication import (
    EXPECTED_PUBLICATION, PublicationChanged, publication_digest, publication_guard, publication_paths,
)
from workflow.common.management_environment import resolve_management_ui_environment
from workflow.common.review_service import (
    HOST, PORT, STATUS_PATH, BUILD_ONLY, UI_ONLY, BUILDING, FAILED, READY, WAITING, ROOT, last_publication,
)

FRONTEND_ENV = 'FRONTEND_REPOSITORY_PATH'
BUILD_SCRIPT = ROOT / 'gui/serve.py'
FRONTEND_OPTION = '--frontend-repo'
WATCH = '--watch'
REFERENCE_OPTION = '--server-reference-root'
ASSET_PROGRESS = re.compile(r'/frontend-review/heartbeat assets=(\d+)/(\d+)')
MISSING_LABEL = '/frontend-review/missing-animation-label '
RETRY_SECONDS = 60
POLL_SECONDS = 2
CONFLICT_STABLE_POLLS = 3
UI_DIRECTORIES = ('src',)
INPUTS = (*UI_DIRECTORIES, 'packages', 'package.json', 'package-lock.json', 'scripts')
WORKFLOW_INPUTS = ('gui/ui/map/vendor/field-renderer/manifest.yaml', 'workflow/build_map_review.py',
                   'workflow/build_frontend_review.py', 'workflow/import_ui_bundle.py',
                   'workflow/common/animation_labels.py', 'gui/serve.py')


def timestamp():
    return datetime.now().astimezone().isoformat(timespec='seconds')


class ReviewStatus:
    def __init__(self):
        self.data = dict(state=WAITING, lastSuccess=last_publication())

    def start(self):
        self.data = dict(state=BUILDING, started=timestamp(), lastSuccess=self.data['lastSuccess'],
                         completed=0, total=0, missingLabels=0)

    def observe(self, line):
        progress = ASSET_PROGRESS.search(line)
        if progress:
            self.data = dict(self.data, completed=int(progress[1]), total=int(progress[2]))
        if MISSING_LABEL in line:
            self.data = dict(self.data, missingLabels=self.data['missingLabels'] + 1)

    def finish(self, code):
        finished = timestamp()
        if not code:
            self.data = dict(self.data, completed=self.data['total'])
        state = FAILED if code else READY
        if code == os.EX_TEMPFAIL:
            state = WAITING
        self.data = dict(self.data, state=state, finished=finished,
                         exitCode=code, lastSuccess=self.data['lastSuccess'] if code else finished)


def build(frontend: Path, status: ReviewStatus, *, ui_only: bool = False, expected_publication: str | None = None) -> int:
    """빌드는 격리된 자식에서 수행한다. 종료 요청 시 실행 중인 빌드도 정리한다."""
    python = resolve_management_ui_environment() / 'bin/python'
    command = [str(python), str(BUILD_SCRIPT), FRONTEND_OPTION, str(frontend)]
    status.start()
    environment = {**os.environ, BUILD_ONLY: '1', UI_ONLY: '1' if ui_only else '0'}
    if expected_publication:
        environment[EXPECTED_PUBLICATION] = expected_publication
    with subprocess.Popen(command, env=environment, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, errors='replace') as child:
        try:
            for line in child.stdout:
                status.observe(line)
                print(line, end='', flush=True)
            code = child.wait()
        finally:
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    child.kill()
    status.finish(code)
    print(f'{timestamp()}/review/finish {json.dumps(status.data, ensure_ascii=False)}', flush=True)
    return code


def only_ui_changed(frontend: Path, changes: list[str]) -> bool:
    """잠금 파일, 공용 렌더러, 원장 등 공유 입력이 섞이면 전체를 다시 검증한다."""
    roots = tuple(frontend / name for name in UI_DIRECTORIES) + serve.GAME_REVIEW_INPUTS
    return bool(changes) and all(any(Path(path).is_relative_to(root) for root in roots)
                                 for path in changes)


def watch(frontend, status):
    """빌드 시작 시점과 비교해 빌드 중 변경을 다음 한 번의 실행으로 모은다."""
    paths = [frontend / name for name in INPUTS]
    paths.extend(serve.GAME_REVIEW_INPUTS)
    paths.extend(ROOT / name for name in WORKFLOW_INPUTS)
    shared = publication_paths(frontend)
    paths.extend(shared)
    publication_names = {str(path) for path in shared}
    digest_cache = {}
    pending = ()
    waiting = False
    previous = None
    retry_at = None
    interrupted = False
    stable_polls = 0
    while True:
        try:
            snapshot = serve.snapshot_review_watch_paths(paths, digest_cache=digest_cache)
            with publication_guard(frontend):
                publication = tuple(row for row in snapshot if row[0] in publication_names)
        except (FileNotFoundError, PublicationChanged) as error:
            if not waiting:
                print(f'{timestamp()}/review/wait {error}', flush=True)
            waiting = True
            pending = None
            time.sleep(POLL_SECONDS)
            continue
        # 원장과 잠금의 순차 발행을 묶되, UI 저장이 이어져도 대기를 연장하지 않는다.
        waiting = False
        if publication != pending:
            pending = publication
            stable_polls = 0
            time.sleep(POLL_SECONDS)
            continue
        # 연속 발행 직후에는 공유 입력이 안정될 때까지 기다린다. UI 저장은 카운트를 초기화하지 않는다.
        if interrupted:
            stable_polls += 1
            if stable_polls < CONFLICT_STABLE_POLLS:
                time.sleep(POLL_SECONDS)
                continue
        if snapshot != previous or (retry_at is not None and time.monotonic() >= retry_at):
            changes = serve.collect_changed_review_paths(previous, snapshot) if previous is not None else []
            # 실패한 입력이 아직 발행되지 않았으므로 변경이 추가돼도 전체 재시도한다.
            ui_only = retry_at is None and only_ui_changed(frontend, changes)
            mode = 'UI만' if ui_only else '전체'
            reason = '입력 변경'
            if previous is None:
                reason = '초기 실행'
            elif interrupted:
                reason = '발행 변경 후 재시도'
            elif retry_at is not None:
                reason = '실패 후 재시도'
            print(f'{timestamp()}/review/watch {mode} 빌드 ({reason}) 변경 {len(changes)}개', flush=True)
            for path in changes:
                print(f'{timestamp()}/review/changed {json.dumps(path, ensure_ascii=False)}', flush=True)
            previous = snapshot
            expected = publication_digest(shared, {name: digest for name, digest, _ in publication})
            code = build(frontend, status, ui_only=ui_only, expected_publication=expected)
            interrupted = code == os.EX_TEMPFAIL
            if interrupted:
                # 발행 중단 후 같은 내용으로 돌아와도 UI 부분 빌드로 건너뛰지 않는다.
                pending = None
                retry_at = time.monotonic()
            else:
                retry_at = time.monotonic() + RETRY_SECONDS if code else None
        time.sleep(POLL_SECONDS)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(WATCH, action='store_true')
    parser.add_argument(FRONTEND_OPTION, type=Path,
                        default=Path(os.getenv(FRONTEND_ENV) or serve.DEFAULT_FRONTEND_REPOSITORY))
    parser.add_argument(REFERENCE_OPTION, type=Path, help='맵 검수용 읽기 전용 서버 참조본')
    args = parser.parse_args()
    if args.server_reference_root:
        from workflow.common.map_asset_sources import SERVER_REFERENCE_VARIABLE
        os.environ[SERVER_REFERENCE_VARIABLE] = str(args.server_reference_root.resolve(strict=True))
    frontend = args.frontend_repo.resolve()
    status = ReviewStatus()
    if not args.watch:
        return build(frontend, status)

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != STATUS_PATH:
                self.send_error(404)
                return
            body = json.dumps(status.data).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_request(self, *args):
            pass

    def stop(signum, frame):
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, stop)
    with ThreadingHTTPServer((HOST, PORT), Handler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            watch(frontend, status)
        finally:
            server.shutdown()


if __name__ == '__main__':
    sys.exit(main())
