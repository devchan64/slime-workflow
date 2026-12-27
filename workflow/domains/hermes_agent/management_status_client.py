"""격리된 Hermes의 고정 관리 상태 조회 명령."""
import json
import re
import socket
import sys

HERMES_OBSERVER_MAX_RESPONSE = 262144


# 이 파일만 격리 환경에 복사된다. 프로젝트 모듈을 가져오지 않는다.
OBSERVER_SOCKET_PATH = '/control/management-status.sock'
DEFAULT_QUEUE_COMMAND = 'gpu-queue'
IMAGE_REQUEST_COMMAND = 'openai-image'
BACKUP_MODELS_COMMAND = 'model-backup-models'
BACKUP_HISTORY_COMMAND = 'model-backup-history'
MODEL_COMPARE_COMMAND = 'model-backup-compare'
WORLD_MAP_COMMAND = 'world-map'
MAP_RECEIPT_COMMAND = 'map-database-receipt'
MAP_LOOKUP_COMMANDS = (WORLD_MAP_COMMAND, 'city-map', 'city-source')
CAPABILITY_LIST_COMMAND = 'capabilities'
SERVICE_LIST_COMMAND = 'service-registration'
NO_ARGUMENT_COMMANDS = (
    'agent-hub-read', 'minimax-forms', 'model-inventory', 'model-download-status',
    BACKUP_MODELS_COMMAND, BACKUP_HISTORY_COMMAND, SERVICE_LIST_COMMAND, CAPABILITY_LIST_COMMAND,
    WORLD_MAP_COMMAND, 'content-database-status', 'kimodo-build-status', 'writer-index-status',
    'sprite-pending-status',
)
PAGE_QUERY_COMMANDS = (
    'legacy-anchor-history', 'expression-catalog', 'billboard-catalog', 'building-catalog',
    'field-region', 'effect-catalog', 'sprite-catalog', 'sprite-detail', CAPABILITY_LIST_COMMAND,
    SERVICE_LIST_COMMAND, 'source-history', 'audio-source-status', 'video-source-status',
    'image-source-status', 'reservation-inspect', 'capture-status', 'writer-search-paths',
    'writer-job-search-paths', 'writer-job-review', 'design-references', 'relation-list',
    'story-scene', 'writer-job-material', 'capture-map-check', 'video-resume-preview', 'cleanup-preview',
)
JOB_IDENTIFIER_PATTERN = re.compile(r'\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8}')
MAP_IDENTIFIER_PATTERN = re.compile(r'[a-z0-9][a-z0-9-]{0,95}')
IDENTIFIER_REQUESTS = {
    'openai-image-status': (JOB_IDENTIFIER_PATTERN, '이미지 작업 ID 형식 오류'),
    'kimodo-resume-preview': (JOB_IDENTIFIER_PATTERN, 'Kimodo 작업 ID 형식 오류'),
    'effect-detail': (re.compile(r'[a-z][a-z0-9-]{0,95}'), '이펙트 ID 형식 오류'),
    'model-readiness': (re.compile(r'[a-z0-9-]{1,40}'), '모델 서비스 식별자 형식 오류'),
    **{name: (MAP_IDENTIFIER_PATTERN, '맵 ID 형식 오류') for name in MAP_LOOKUP_COMMANDS},
}
TEXT_REQUEST_LIMITS = {
    IMAGE_REQUEST_COMMAND: (15000, '이미지 요청 입력 형식 오류'),
    'agent-hub-send': (31000, '협업 메시지 입력 형식 오류'),
    'translation-evidence': (78000, '번역 근거 검색 입력 형식 오류'),
    MAP_RECEIPT_COMMAND: (4000, '맵 DB 접수 입력 형식 오류'),
    MODEL_COMPARE_COMMAND: (200, '모델 이름 형식 오류'),
    **{name: (800, '빌보드 검색 입력 형식 오류') for name in PAGE_QUERY_COMMANDS},
}
# 인자가 없으면 세부 형식 검사 전에 미지원 조회로 처리하던 명령들이다.
REJECT_MISSING_ARGUMENT = (MAP_RECEIPT_COMMAND, *MAP_LOOKUP_COMMANDS, *PAGE_QUERY_COMMANDS)


def _valid_cli_arguments(arguments: list[str]) -> bool:
    """기본 대기열은 인자 없이 호출한다. 명령별 입력 형식은 전송 전에 검사한다."""
    if len(arguments) == 1:
        return True
    if len(arguments) == 2:
        return arguments[1] in NO_ARGUMENT_COMMANDS
    return len(arguments) == 3 and (arguments[1] in IDENTIFIER_REQUESTS or arguments[1] in TEXT_REQUEST_LIMITS)


def _validated_request_line(command_name: str, argument: str | None) -> str:
    """입력값에 줄바꿈이 섞여 추가 요청이 전송되지 않도록 단일 요청만 구성한다."""
    if not isinstance(command_name, str):
        raise ValueError('지원하지 않는 관리 조회')
    if argument is None:
        if command_name in (DEFAULT_QUEUE_COMMAND, *NO_ARGUMENT_COMMANDS):
            return command_name
        if command_name in REJECT_MISSING_ARGUMENT:
            raise ValueError('지원하지 않는 관리 조회')
    if command_name in IDENTIFIER_REQUESTS:
        pattern, error_message = IDENTIFIER_REQUESTS[command_name]
        if not isinstance(argument, str) or not pattern.fullmatch(argument):
            raise ValueError(error_message)
    elif command_name in TEXT_REQUEST_LIMITS:
        byte_limit, error_message = TEXT_REQUEST_LIMITS[command_name]
        if (not isinstance(argument, str) or (command_name == MODEL_COMPARE_COMMAND and not argument)
                or len(argument.encode('utf-8')) > byte_limit or '\n' in argument):
            raise ValueError(error_message)
    else:
        raise ValueError('지원하지 않는 관리 조회')
    return command_name + ' ' + argument


def read_sandbox_management_status(current_request_kind=DEFAULT_QUEUE_COMMAND, current_service_name=None):
    """고정 소켓과 고정 요청만 사용한다."""
    current_request_kind = _validated_request_line(current_request_kind, current_service_name)
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as current_client_socket:
        current_client_socket.settimeout(270 if current_request_kind.startswith(IMAGE_REQUEST_COMMAND + ' ') else 30)
        current_client_socket.connect(OBSERVER_SOCKET_PATH)
        current_client_socket.sendall((current_request_kind + '\n').encode('utf-8'))
        current_response_bytes = b''
        while b'\n' not in current_response_bytes and len(current_response_bytes) <= HERMES_OBSERVER_MAX_RESPONSE:
            current_next_bytes = current_client_socket.recv(min(65536, HERMES_OBSERVER_MAX_RESPONSE + 1 - len(current_response_bytes)))
            if not current_next_bytes:
                break
            current_response_bytes += current_next_bytes
        if len(current_response_bytes) > HERMES_OBSERVER_MAX_RESPONSE or not current_response_bytes.endswith(b'\n'):
            raise ValueError('관리 상태 응답 크기 또는 종료 형식 오류')
        current_response_record = json.loads(current_response_bytes)
        if not isinstance(current_response_record, dict):
            raise ValueError('관리 상태 응답 형식 오류')
        if 'error' in current_response_record:
            current_allowed_errors = ('Agent Hub 요청 실패: 세션, 입력과 게이트웨이를 확인하세요.', '표정 목록 조회 실패: 검색어와 페이지를 확인하세요.', '원본 이력 조회 실패: 서비스와 페이지를 확인하세요.', '스프라이트 조회 실패: 등록 원본과 입력을 확인하세요.', '이펙트 조회 실패: 콘텐츠 서비스 연결과 입력을 확인하세요.', '야외 맵 영역 조회 실패: 맵 ID·리비전·범위를 확인하세요.', '건물 목록 조회 실패: 콘텐츠 서비스 연결을 확인하세요.', '빌보드 카탈로그 조회 실패', '월드맵 원본 확인 실패', '지원하지 않는 모델 서비스', '지원하지 않는 조회 요청', '기능 검색 실패: 검색어와 페이지를 확인하세요.', '서비스 검색 실패: 검색어와 페이지를 확인하세요.', '예약 신원 조회 실패: 서비스와 작업 ID를 확인하세요.', '캡처 상태 조회 실패: 접수 ID와 서비스를 확인하세요.')
            current_allowed_errors += ('캡처 맵 등록 조회 실패: 맵 ID와 등록 원본을 확인하세요.',)
            current_allowed_errors += ('모델 백업 조회 실패: 게이트웨이와 백업 연결을 확인하세요.',)
            current_allowed_errors += ('맵 DB 접수 조회 실패: 요청 ID·해시와 에셋 서비스를 확인하세요.',)
            current_allowed_errors += ('Kimodo 재개 검토 실패: 작업과 원 서비스 상태를 확인하세요.','영상 재개 검토 실패: 작업과 원 서비스 상태를 확인하세요.','정리 미리보기를 확인할 수 없습니다. 원 서비스 상태를 확인하세요.')
            current_allowed_errors += ('도시 원본 조회 실패: 맵 ID와 등록 원본을 확인하세요.', '도시 맵 조회 실패: 맵 ID와 콘텐츠 DB 상태를 확인하세요.', '조회 응답 크기 제한 초과: 원 도구에서 확인하세요.')
            current_allowed_errors += ('작가 작업 조회 실패: 작업 ID와 원 서비스를 확인하세요.', '작가 검색 경로 조회 실패: 접수 ID를 확인하세요.', '작가 검색 경로 조회 실패: 작업 ID와 검색 기록을 확인하세요.', '작가 자료 조회 실패: 작업 ID·자료 종류·페이지 지문을 확인하세요.', '작가 색인 상태 조회 실패: 작가 서비스를 확인하세요.', '모델 다운로드 상태 조회 실패', '번역 근거 조회 실패: 검색 원문과 작가 색인 상태를 확인하세요.', '번역 근거 조회 실패: 작가 색인이 오래되어 갱신이 필요합니다.', '번역 근거 조회 실패: 작가 색인이 준비되지 않았습니다.')
            current_allowed_errors += ('오디오 원본 상태 조회 실패: 서비스와 작업 ID를 확인하세요.',)
            current_allowed_errors += ('영상 원본 상태 조회 실패: 서비스와 작업 ID를 확인하세요.', '이미지 원본 상태 조회 실패: 서비스와 작업 ID를 확인하세요.')
            current_allowed_errors += ('과거 앵커 이력 조회 실패: 대상과 페이지를 확인하세요.',)
            current_allowed_errors += ('OpenAI 이미지 요청 실패: 입력과 요청 권한을 확인하세요.',)
            current_allowed_errors += ('지정한 참조 PNG를 찾을 수 없습니다. 작업 공간 또는 slime-workflow 기준 경로를 확인하세요.',)
            current_allowed_errors += ('OpenAI 이미지 상태 조회 실패: 작업과 세션을 확인하세요.',)
            current_allowed_errors += ('작가 문서 폴더에 접근할 수 없습니다. 작업 공간 설정을 확인하세요.', '장면 조회 실패: 현행 장면 ID와 작가 서비스 상태를 확인하세요.', '설계 참조 조회 실패: 규칙 ID와 작가 문서 연결을 확인하세요.', '문서 관계 조회 실패: 작가 문서 연결을 확인하세요.', '문서 조회 실패: 작가 문서 연결을 확인하세요.')
            current_error_message = current_response_record['error']
            raise ValueError(current_error_message if current_error_message in current_allowed_errors else '관리 상태 조회가 거절됐습니다.')
        return current_response_record


if __name__ == '__main__':
    if not _valid_cli_arguments(sys.argv):
        sys.exit('지원하지 않는 관리 조회입니다.')
    try:
        print(json.dumps(read_sandbox_management_status(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_QUEUE_COMMAND, sys.argv[2] if len(sys.argv) == 3 else None), ensure_ascii=False))
    except (OSError, ValueError, TypeError) as current_observer_error:
        sys.exit('관리 상태 조회 실패: ' + str(current_observer_error))
