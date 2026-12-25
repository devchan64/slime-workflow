"""개발 서비스 상태를 조회하고 재시작은 작업공간 실행기로 안내한다."""
import socket
from .service import request_local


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
    raise ValueError('분리 환경은 ./slime.sh에서 필요한 서비스만 직접 선택해 재시작하세요.')
