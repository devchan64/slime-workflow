"""공식 Hermes의 향후 Qwen 프록시를 위한 예약 소유 연결.

이 함수는 TCP 서버를 열거나 모델을 시작하지 않는다. 호출자는 별도로 인증된
공식 대화와 SLIME 세션의 연결 및 요청 권한을 확인해야 한다.
"""
from contextlib import contextmanager
from pathlib import Path

from workflow.domains.hermes_agent.resident_queue import RESIDENT_ROOT, hold_verified_resident_lease
from workflow.domains.hermes_agent.resident_client import connect_resident_socket


@contextmanager
def connect_verified_qwen(session_id, resident_id, *, root=None):
    """같은 SLIME 세션의 검증된 상주 GPU 사용권과 모델 소켓을 함께 보유한다.

    HTTP 요청 및 스트리밍 응답이 끝나거나 중단될 때까지 이 문맥을 유지해야 한다.
    시작·대기·대체 예약은 이 함수가 수행하지 않는다.
    """
    root = Path(RESIDENT_ROOT if root is None else root)
    with hold_verified_resident_lease(resident_id, session_id, root=root):
        with connect_resident_socket(root / resident_id, 'resident-model.sock', timeout=15) as client:
            client.settimeout(None)
            yield client
