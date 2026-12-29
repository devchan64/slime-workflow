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
from workflow.common.management_environment import resolve_management_ui_environment
from workflow.common.review_service import (
    HOST, PORT, STATUS_PATH, BUILD_ONLY, BUILDING, FAILED, READY, WAITING, ROOT, last_publication,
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
INPUTS = ('src', 'review', 'packages', 'package.json', 'package-lock.json', 'scripts',
          'sprite-assets.lock.yaml', 'ui-assets.lock.yaml')
WORKFLOW_INPUTS = ('workflow/build_frontend_review.py', 'workflow/import_ui_bundle.py',
                   'workflow/common/animation_labels.py', 'gui/serve.py')
ASSET_INPUTS = ('slime-assets/ledger/manifest.yaml', 'slime-assets/assets/ui/animation-labels.yaml')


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
        self.data = dict(self.data, state=FAILED if code else READY, finished=finished,
                         exitCode=code, lastSuccess=self.data['lastSuccess'] if code else finished)


def build(frontend: Path, status: ReviewStatus) -> int:
    """빌드는 격리된 자식에서 수행한다. 종료 요청 시 실행 중인 빌드도 정리한다."""
    python = resolve_management_ui_environment() / 'bin/python'
    command = [str(python), str(BUILD_SCRIPT), FRONTEND_OPTION, str(frontend)]
    status.start()
    with subprocess.Popen(command, env={**os.environ, BUILD_ONLY: '1'}, text=True,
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
    return code


def watch(frontend, status):
    """빌드 시작 시점과 비교해 빌드 중 변경을 다음 한 번의 실행으로 모은다."""
    paths = [frontend / name for name in INPUTS]
    paths.extend(ROOT / name for name in WORKFLOW_INPUTS)
    paths.extend(frontend.parent / name for name in ASSET_INPUTS)
    previous = None
    retry_at = None
    while True:
        try:
            snapshot = serve.snapshot_review_watch_paths(paths)
        except FileNotFoundError:
            time.sleep(POLL_SECONDS)
            continue
        if snapshot != previous or (retry_at is not None and time.monotonic() >= retry_at):
            previous = snapshot
            code = build(frontend, status)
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
