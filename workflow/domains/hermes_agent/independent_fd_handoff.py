"""이미 인증된 일회성 Unix 연결을 통해 리스너와 봉인된 인증값을 함께 전달한다."""
import array
import fcntl
import os
import re
import socket

HANDOFF_BUNDLE_HEADER = b'SLIME-HERMES-BUNDLE-1'
BUNDLE_DESCRIPTOR_COUNT = 2
DESCRIPTOR_ARRAY_TYPE = 'i'
# 초과 전달도 감지하도록 정상 개수보다 넉넉하게 받고 잘린 메시지는 거절한다.
ANCILLARY_BUFFER_SIZE = socket.CMSG_SPACE(4 * array.array(DESCRIPTOR_ARRAY_TYPE).itemsize)
TRUNCATED_MESSAGE_FLAGS = socket.MSG_CTRUNC | socket.MSG_TRUNC
REQUIRED_SECRET_SEALS = fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL
SEALED_SECRET_PATTERN = re.compile(b'[0-9a-f]{64}\n')
SEALED_SECRET_SIZE = 65


def _valid_sealed_secret(secret_file_descriptor: int) -> bool:
    current_file_seals = fcntl.fcntl(secret_file_descriptor, fcntl.F_GET_SEALS)
    if current_file_seals & REQUIRED_SECRET_SEALS != REQUIRED_SECRET_SEALS:
        return False
    # 파일 위치를 바꾸지 않고 한 바이트 더 읽어 정상 인증값 뒤의 추가 데이터도 거절한다.
    sealed_secret_bytes = os.pread(secret_file_descriptor, SEALED_SECRET_SIZE + 1, 0)
    return SEALED_SECRET_PATTERN.fullmatch(sealed_secret_bytes) is not None


def _validate_handoff_bundle(unix_listener_socket: socket.socket, secret_file_descriptor: int) -> None:
    if (
        unix_listener_socket.family != socket.AF_UNIX
        or unix_listener_socket.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE) != socket.SOCK_STREAM
        or unix_listener_socket.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN) != 1
        or not _valid_sealed_secret(secret_file_descriptor)
    ):
        raise ValueError('리스너 또는 봉인 비밀이 잘못되었습니다.')


def send_listener_and_secret(connection, listener, secret_fd):
    """한 번만 전송한다. 전송 결과가 불완전해도 원본 리스너와 인증값은 호출자가 관리한다."""
    _validate_handoff_bundle(listener, secret_fd)
    outgoing_file_descriptors = array.array(DESCRIPTOR_ARRAY_TYPE, [listener.fileno(), secret_fd])
    descriptor_control_message = (socket.SOL_SOCKET, socket.SCM_RIGHTS, outgoing_file_descriptors)
    sent_header_bytes = connection.sendmsg([HANDOFF_BUNDLE_HEADER], [descriptor_control_message])
    if sent_header_bytes != len(HANDOFF_BUNDLE_HEADER):
        raise OSError('핸드오프 결과가 불완전합니다.')


def _collect_received_descriptors(ancillary_messages, pending_file_descriptors: list[int]) -> None:
    """형식 오류가 있어도 뒤따르는 SCM_RIGHTS까지 수집해야 호출자가 모두 닫을 수 있다."""
    invalid_control_message = False
    for message_level, message_type, message_payload in ancillary_messages:
        if message_level != socket.SOL_SOCKET or message_type != socket.SCM_RIGHTS:
            invalid_control_message = True
            continue
        received_descriptor_array = array.array(DESCRIPTOR_ARRAY_TYPE)
        trailing_byte_count = len(message_payload) % received_descriptor_array.itemsize
        if trailing_byte_count:
            invalid_control_message = True
            message_payload = message_payload[:-trailing_byte_count]
        received_descriptor_array.frombytes(message_payload)
        pending_file_descriptors.extend(received_descriptor_array)
    if invalid_control_message or len(pending_file_descriptors) != BUNDLE_DESCRIPTOR_COUNT:
        raise ValueError('핸드오프 형식 오류')


def receive_listener_and_secret(connection):
    """성공하면 호출자가 리스너와 인증값을 모두 닫는다. 실패하면 여기서 수신한 자원만 닫는다."""
    pending_file_descriptors = []
    received_listener_socket = None
    try:
        received_header_bytes, ancillary_messages, message_flags, _ = connection.recvmsg(
            len(HANDOFF_BUNDLE_HEADER) + 1, ANCILLARY_BUFFER_SIZE, socket.MSG_CMSG_CLOEXEC
        )
        _collect_received_descriptors(ancillary_messages, pending_file_descriptors)
        if received_header_bytes != HANDOFF_BUNDLE_HEADER or message_flags & TRUNCATED_MESSAGE_FLAGS:
            raise ValueError('핸드오프 형식 오류')
        for received_file_descriptor in pending_file_descriptors:
            os.set_inheritable(received_file_descriptor, False)

        listener_file_descriptor, secret_file_descriptor = pending_file_descriptors
        received_listener_socket = socket.socket(fileno=listener_file_descriptor)
        pending_file_descriptors.pop(0)  # 이제 소켓 객체가 리스너 디스크립터를 닫는다.
        _validate_handoff_bundle(received_listener_socket, secret_file_descriptor)
        os.lseek(secret_file_descriptor, 0, os.SEEK_SET)
    except BaseException:
        if received_listener_socket is not None:
            received_listener_socket.close()
        raise
    else:
        pending_file_descriptors.clear()
        return received_listener_socket, secret_file_descriptor
    finally:
        for received_file_descriptor in pending_file_descriptors:
            os.close(received_file_descriptor)
