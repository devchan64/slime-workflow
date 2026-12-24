"""Cooperative restart of local development listeners, without process control."""
import socket
import time
from .service import ROOT, request_local

FRONT = ROOT.parent / 'slime-frontend' / '.local'
BACK = ROOT.parent / 'slime-server-private' / '.local'


def ready():
    checks = {}
    for name, port in [('frontend',8080), ('apiWorker',18080)]:
        try:
            checks[name] = request_local(port, '/readyz', timeout=2).get('ok') is True
        except (OSError, ValueError):
            checks[name] = False
    try:
        with socket.create_connection(('127.0.0.1',18765), timeout=1):
            checks['login'] = True
    except OSError:
        checks['login'] = False
    return dict(ready=all(checks.values()), services=checks)


def restart(job):
    markers = [base / ('review-' + name + '.ack') for base,name in
               [(FRONT,'vite'), (BACK,'api'), (BACK,'login')]]
    if not all(marker.is_file() for marker in markers) or not ready()['ready']:
        raise ValueError('개발 실행기와 로그인 서버를 최신 버전으로 시작한 뒤 준비 상태를 확인하세요.')
    for base in (BACK, FRONT):
        temporary = base / (job + '.tmp')
        temporary.write_text(job)
        temporary.replace(base / 'review-restart.request')
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        if all(marker.is_file() and marker.read_text().strip() == job for marker in markers):
            status = ready()
            if status['ready']:
                return status
        time.sleep(.5)
    raise ValueError('재기동 확인 시간 초과. review-ready와 실행기 로그를 확인하세요.')
