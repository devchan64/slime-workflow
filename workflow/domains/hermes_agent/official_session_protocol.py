"""공식 Hermes gateway v1의 세션·접수 wire 계약.

이 모듈은 요청 데이터만 만들고 검증한다. 전송, 세션 소유권, 이력 이관,
GPU 예약 또는 실제 게이트웨이 연결을 수행하지 않는다.
"""
from workflow.domains.hermes_agent.session_contract import (
    OFFICIAL_LOCAL_PROVIDER, OFFICIAL_LOCAL_MODEL, OFFICIAL_RECEIPT_TERMINAL,
)
from dataclasses import dataclass
import hashlib
import json
import re
from urllib.parse import urlsplit

_SLIME_SESSION = re.compile(r'[0-9a-f]{32}')
_SLIME_REQUEST = re.compile(r'[A-Za-z0-9_-]{8,80}')
_OFFICIAL_LOCAL_SESSION = re.compile(r'local-[0-9a-f]{64}')


def _id(kind, session_id, request_id):
    if not isinstance(session_id, str) or not _SLIME_SESSION.fullmatch(session_id):
        raise ValueError('SLIME 세션 ID 형식 오류')
    if not isinstance(request_id, str) or not _SLIME_REQUEST.fullmatch(request_id):
        raise ValueError('SLIME 요청 ID 형식 오류')
    payload = json.dumps([kind, session_id, request_id], ensure_ascii=False, separators=(',', ':'))
    return 'slime-' + hashlib.sha256(payload.encode('utf-8')).hexdigest()


def create_params(session_id, request_id):
    """같은 SLIME 생성 요청에 같은 공식 생성 ID를 사용한다."""
    return {'request_id': _id('session-create-v1', session_id, request_id), 'source': 'tool'}


def create_qwen_params(session_id, request_id, credentials):
    """인증된 공식 연결에만 전달할 세션별 프록시 설정을 검증한다. 키를 기록하지 않는다."""
    if not isinstance(credentials, dict) or set(credentials) != {'provider', 'model', 'base_url', 'api_key'}:
        raise ValueError('Qwen 프록시 설정 형식 오류')
    if credentials['provider'] != OFFICIAL_LOCAL_PROVIDER or credentials['model'] != OFFICIAL_LOCAL_MODEL:
        raise ValueError('Qwen 프록시 공급자 또는 모델 오류')
    key, url = credentials['api_key'], credentials['base_url']
    if not isinstance(key, str) or not re.fullmatch(r'[a-f0-9]{64}', key) or not isinstance(url, str):
        raise ValueError('Qwen 프록시 주소 또는 토큰 오류')
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        raise ValueError('Qwen 프록시 주소 형식 오류') from None
    if (parts.scheme != 'http' or parts.hostname != '127.0.0.1' or not port
            or parts.username is not None or parts.password is not None
            or parts.path != '/v1' or parts.query or parts.fragment):
        raise ValueError('Qwen 프록시 주소는 세션별 루프백 주소여야 합니다.')
    return {**create_params(session_id, request_id), **credentials}


def local_session_id(profile_id, principal_id, session_id, request_id):
    """공식 버전의 로컬 세션 신원을 재현한다. 호출자는 두 신원의 출처를 인증해야 한다."""
    if any(not isinstance(value, str) or not value or len(value) > 256
           for value in (profile_id, principal_id)):
        raise ValueError('공식 프로필 또는 주체 ID 형식 오류')
    official_request = create_params(session_id, request_id)['request_id']
    identity = json.dumps([profile_id, principal_id, official_request], separators=(',', ':'))
    return 'local-' + hashlib.sha256(identity.encode('utf-8')).hexdigest()


def submit_params(session_id, request_id, official_session_id, text):
    """접수 ID는 메시지 본문과 무관하다. 본문 변경 검사는 별도 저장소 책임이다."""
    if not isinstance(official_session_id, str) or not _OFFICIAL_LOCAL_SESSION.fullmatch(official_session_id):
        raise ValueError('공식 로컬 세션 ID 형식 오류')
    if not isinstance(text, str) or not text.strip() or len(text) > 8000:
        raise ValueError('세션 메시지는 1~8000자여야 합니다.')
    return {'session_id': official_session_id,
            'submission_id': _id('prompt-submit-v1', session_id, request_id), 'text': text}


@dataclass(frozen=True)
class OfficialReceipt:
    admission_id: str
    profile_id: str
    session_id: str
    sequence: int
    status: str
    outcome: str | None
    authority_epoch: int
    execution_generation: int | None


def parse_receipt(data, *, expected_profile, expected_session):
    """확인된 세션·프로필의 접수만 읽는다. terminal도 자원 정리의 증거는 아니다."""
    if not isinstance(expected_profile, str) or not expected_profile:
        raise ValueError('공식 프로필 ID가 필요합니다.')
    if not isinstance(expected_session, str) or not _OFFICIAL_LOCAL_SESSION.fullmatch(expected_session):
        raise ValueError('공식 로컬 세션 ID 형식 오류')
    if not isinstance(data, dict) or not isinstance(data.get('ref'), dict):
        raise ValueError('공식 접수 응답 형식 오류')
    ref = data['ref']
    if ref.get('profile_id') != expected_profile or ref.get('session_id') != expected_session:
        raise ValueError('공식 접수의 프로필 또는 세션이 다릅니다.')
    admission, status, outcome = data.get('admission_id'), data.get('status'), data.get('outcome')
    sequence, epoch, generation = data.get('sequence'), data.get('authority_epoch'), data.get('execution_generation')
    if (not isinstance(admission, str) or not admission or len(admission) > 256
            or status not in ('queued', 'started', 'unknown', OFFICIAL_RECEIPT_TERMINAL)
            or outcome is not None and not isinstance(outcome, str)
            or type(sequence) is not int or sequence < 1
            or type(epoch) is not int or epoch < 0
            or generation is not None and (type(generation) is not int or generation < 0)):
        raise ValueError('공식 접수 응답 값 오류')
    return OfficialReceipt(admission, expected_profile, expected_session, sequence, status, outcome, epoch, generation)
