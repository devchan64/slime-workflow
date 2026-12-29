"""검수 서비스와 관리 화면이 공유하는 로컬 상태 조회 계약."""
from datetime import datetime
from http.client import HTTPConnection, HTTPException
from pathlib import Path
import json
import os
import tempfile

HOST = '127.0.0.1'
PORT = 8786
STATUS_PATH = '/management/review-health'
MONITOR_ID = 'review-monitor'
MONITOR_PATH = f'/management/frame/{MONITOR_ID}/'
OFFLINE = 'offline'
BUILDING = 'building'
READY = 'ready'
FAILED = 'failed'
WAITING = 'waiting'
ROOT = Path(__file__).resolve().parents[2]
LIVE = ROOT / '.tmp/manager-current'
SOURCE = 'manager-source.json'
ENTRY = 'preview.html'
UI_ONLY = 'SLIME_REVIEW_UI_ONLY'
BUILD_ONLY = 'SLIME_REVIEW_BUILD_ONLY'


def ensure_manager_root(root: Path = LIVE) -> Path:
    """최초 발행 전에도 기본 도구를 제공한다. 동시에 발행된 결과는 덮어쓰지 않는다."""
    root.mkdir(parents=True, exist_ok=True)
    if root.is_symlink():
        raise ValueError('검수 산출물 디렉터리 링크는 허용하지 않습니다.')
    initial = {SOURCE: json.dumps(dict(pages=[], assets=[])),
               ENTRY: '<meta charset="utf-8"><a href="/management/">관리 화면</a>'}
    for name, content in initial.items():
        target = root / name
        if target.is_symlink():
            raise ValueError('검수 산출물 링크는 허용하지 않습니다.')
        if target.is_file():
            continue
        with tempfile.NamedTemporaryFile(dir=root.parent, mode='w') as staged:
            staged.write(content)
            staged.flush()
            try:
                os.link(staged.name, target)
            except FileExistsError:
                if not target.is_file() or target.is_symlink():
                    raise
    return root


def last_publication(root=LIVE):
    source = root / SOURCE
    try:
        if json.loads(source.read_bytes()).get('frontendRepository'):
            return datetime.fromtimestamp(source.stat().st_mtime).astimezone().isoformat(timespec='seconds')
    except (OSError, ValueError, AttributeError):
        pass
    return None


def read_status() -> dict:
    """검수 프로세스가 내려가도 관리 화면 요청은 짧은 시간 안에 끝낸다."""
    connection = HTTPConnection(HOST, PORT, timeout=0.5)
    try:
        connection.request('GET', STATUS_PATH)
        with connection.getresponse() as response:
            if response.status == 200:
                data = json.loads(response.read(8192))
                if isinstance(data, dict) and data.get('state') in (WAITING, BUILDING, READY, FAILED):
                    return data
    except (HTTPException, OSError, ValueError):
        pass
    finally:
        connection.close()
    return dict(state=OFFLINE, lastSuccess=last_publication())
