"""관리 실행 설정과 편집기가 공유하는 콘텐츠 저장 방식."""
import os

CONTENT_STORAGE_VARIABLE = 'SLIME_CONTENT_STORAGE'
CONTENT_ORIGIN_VARIABLE = 'SLIME_CONTENT_SERVICE_ORIGIN'
DATABASE_STORAGE_MODE = 'database'
FILE_STORAGE_MODE = 'files'

# 저장 차단 사유는 저장 방식과 별도로 프론트엔드에 전달하는 값이다.
SAVE_BLOCKED_DATABASE = 'database'
SAVE_BLOCKED_INTERRUPTED = 'interrupted'


def uses_content_database() -> bool:
    """요청 시점의 설정만 읽는다. DB 연결 가능 여부나 쓰기 권한은 호출부에서 확인한다."""
    return os.environ.get(CONTENT_STORAGE_VARIABLE) == DATABASE_STORAGE_MODE
