"""소유자 전용 프로세스 등록부의 SQLite 연결과 파일 디스크립터를 함께 관리한다."""
from contextlib import ExitStack, contextmanager
import os
import sqlite3
import stat

REGISTRY_DIRECTORY_NAME = 'state'
REGISTRY_DATABASE_NAME = 'process.sqlite3'
REGISTRY_DESCRIPTOR_ROOT = '/proc/self/fd'
DIRECTORY_OPEN_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
EXISTING_FILE_FLAGS = os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK
CREATE_DATABASE_FLAGS = os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC
SQLITE_HEADER_SIZE = 100
SQLITE_HEADER_SIGNATURE = b'SQLite format 3\x00'
ROLLBACK_FORMAT_VERSIONS = b'\x01\x01'
REGISTRY_JOURNAL_MODE = 'delete'
FULL_SYNCHRONOUS_LEVEL = 2


def _open_private_directory(open_registry_resources, directory_entry_path, parent_directory_descriptor=None):
    directory_file_descriptor = os.open(directory_entry_path, DIRECTORY_OPEN_FLAGS, dir_fd=parent_directory_descriptor)
    open_registry_resources.callback(os.close, directory_file_descriptor)
    directory_stat_result = os.fstat(directory_file_descriptor)
    if (
        not stat.S_ISDIR(directory_stat_result.st_mode)
        or directory_stat_result.st_uid != os.geteuid()
        or stat.S_IMODE(directory_stat_result.st_mode) & 0o077
    ):
        raise ValueError('Hermes 상태 디렉터리는 소유자 전용이어야 합니다.')
    return directory_file_descriptor


def _open_registry_file(state_directory_descriptor, *, allow_database_write):
    """쓰기 경로만 배타적 생성을 시도한다. 기존 파일의 권한은 변경하지 않는다."""
    if allow_database_write:
        try:
            created_file_descriptor = os.open(
                REGISTRY_DATABASE_NAME, CREATE_DATABASE_FLAGS, 0o600, dir_fd=state_directory_descriptor
            )
            return created_file_descriptor, True
        except FileExistsError:
            pass
    database_access_flags = os.O_RDWR if allow_database_write else os.O_RDONLY
    existing_file_descriptor = os.open(
        REGISTRY_DATABASE_NAME, database_access_flags | EXISTING_FILE_FLAGS, dir_fd=state_directory_descriptor
    )
    return existing_file_descriptor, False


def _validate_registry_file(database_file_descriptor):
    database_stat_result = os.fstat(database_file_descriptor)
    if (
        not stat.S_ISREG(database_stat_result.st_mode)
        or database_stat_result.st_uid != os.geteuid()
        or stat.S_IMODE(database_stat_result.st_mode) & 0o077
        or database_stat_result.st_nlink != 1
    ):
        raise ValueError('Hermes 상태 파일 권한 또는 형식 오류')
    return database_stat_result


def _require_rollback_header(database_file_descriptor):
    """WAL 부속 파일이 생기지 않도록 SQLite 연결 전에 읽기·쓰기 형식 버전을 확인한다."""
    database_header_bytes = os.pread(database_file_descriptor, SQLITE_HEADER_SIZE, 0)
    if (
        len(database_header_bytes) != SQLITE_HEADER_SIZE
        or not database_header_bytes.startswith(SQLITE_HEADER_SIGNATURE)
        or database_header_bytes[18:20] != ROLLBACK_FORMAT_VERSIONS
    ):
        raise ValueError('Hermes 상태 파일 헤더를 확인할 수 없습니다.')


def _configure_durable_writes(registry_database_connection):
    selected_journal_mode = registry_database_connection.execute('PRAGMA journal_mode=DELETE').fetchone()
    if not selected_journal_mode or selected_journal_mode[0].lower() != REGISTRY_JOURNAL_MODE:
        raise ValueError('Hermes 상태 기록 저널을 확인할 수 없습니다.')
    registry_database_connection.execute('PRAGMA synchronous=FULL')
    if registry_database_connection.execute('PRAGMA synchronous').fetchone()[0] != FULL_SYNCHRONOUS_LEVEL:
        raise ValueError('Hermes 상태 기록 동기화를 확인할 수 없습니다.')


@contextmanager
def open_registry_database(registry_root_path, *, allow_database_write: bool):
    """연결 후 파일 신원을 다시 확인한다. 연결을 먼저 닫고 파일과 상위 디렉터리를 역순으로 닫는다."""
    with ExitStack() as open_registry_resources:
        root_directory_descriptor = _open_private_directory(open_registry_resources, registry_root_path)
        if allow_database_write:
            try:
                os.mkdir(REGISTRY_DIRECTORY_NAME, 0o700, dir_fd=root_directory_descriptor)
            except FileExistsError:
                pass
            else:
                os.fsync(root_directory_descriptor)
        state_directory_descriptor = _open_private_directory(
            open_registry_resources, REGISTRY_DIRECTORY_NAME, root_directory_descriptor
        )
        database_file_descriptor, database_was_created = _open_registry_file(
            state_directory_descriptor, allow_database_write=allow_database_write
        )
        open_registry_resources.callback(os.close, database_file_descriptor)
        original_file_stat = _validate_registry_file(database_file_descriptor)
        if database_was_created:
            os.fsync(database_file_descriptor)
            os.fsync(state_directory_descriptor)

        database_file_path = f'{REGISTRY_DESCRIPTOR_ROOT}/{state_directory_descriptor}/{REGISTRY_DATABASE_NAME}'
        if allow_database_write:
            # 감독기가 HTTP 작업 스레드 사이에서 이동할 수 있어 호출자가 연결을 직렬화한다.
            registry_database_connection = sqlite3.connect(database_file_path, timeout=10, check_same_thread=False)
        else:
            _require_rollback_header(database_file_descriptor)
            registry_database_connection = sqlite3.connect(f'file:{database_file_path}?mode=ro', uri=True, timeout=1)
        open_registry_resources.callback(registry_database_connection.close)

        current_file_stat = os.stat(REGISTRY_DATABASE_NAME, dir_fd=state_directory_descriptor, follow_symlinks=False)
        if not os.path.samestat(original_file_stat, current_file_stat):
            raise ValueError('Hermes 상태 파일이 변경되었습니다.')
        if allow_database_write:
            _configure_durable_writes(registry_database_connection)
        else:
            registry_database_connection.execute('PRAGMA query_only=ON')
        yield registry_database_connection
