"""이미 인증된 일회성 Unix 연결을 통해 리스너와 봉인된 인증값을 함께 전달한다."""
import array
import fcntl
import os
import re
import socket

_BUNDLE_MAGIC = b'SLIME-HERMES-BUNDLE-1'


def _valid_secret(fd):
    required = fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL
    return (fcntl.fcntl(fd, fcntl.F_GET_SEALS) & required == required
            and re.fullmatch(b'[0-9a-f]{64}\n', os.pread(fd, 66, 0)) is not None)


def send_listener_and_secret(connection, listener, secret_fd):
    """인증된 상대에게 Unix 리스너와 봉인 비밀 fd를 한 메시지로 보낸다."""
    if (listener.family != socket.AF_UNIX or listener.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE) != socket.SOCK_STREAM
            or listener.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN) != 1 or not _valid_secret(secret_fd)):
        raise ValueError('리스너 또는 봉인 비밀이 잘못되었습니다.')
    descriptors = array.array('i', [listener.fileno(), secret_fd])
    if connection.sendmsg([_BUNDLE_MAGIC], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, descriptors)]) != len(_BUNDLE_MAGIC):
        raise OSError('핸드오프 결과가 불완전합니다.')


def receive_listener_and_secret(connection):
    """리스너와 봉인 비밀 fd를 받는다. 호출자는 둘 다 닫아야 한다."""
    received = []
    listener = None
    try:
        data, ancillary, flags, _ = connection.recvmsg(len(_BUNDLE_MAGIC) + 1, socket.CMSG_SPACE(4 * array.array('i').itemsize), socket.MSG_CMSG_CLOEXEC)
        invalid = False
        for level, kind, payload in ancillary:
            if level != socket.SOL_SOCKET or kind != socket.SCM_RIGHTS:
                invalid = True
                continue
            descriptors = array.array('i')
            invalid |= len(payload) % descriptors.itemsize != 0
            descriptors.frombytes(payload[:len(payload) - len(payload) % descriptors.itemsize])
            received.extend(descriptors)
        if data != _BUNDLE_MAGIC or invalid or flags & (socket.MSG_CTRUNC | socket.MSG_TRUNC) or len(received) != 2:
            raise ValueError('핸드오프 형식 오류')
        for fd in received:
            os.set_inheritable(fd, False)
        listener = socket.socket(fileno=received[0])
        received.pop(0)
        secret_fd = received[0]
        if (listener.family != socket.AF_UNIX or listener.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE) != socket.SOCK_STREAM
                or listener.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN) != 1 or not _valid_secret(secret_fd)):
            raise ValueError('리스너 또는 봉인 비밀이 잘못되었습니다.')
        os.lseek(secret_fd, 0, os.SEEK_SET)
        received.clear()
        result, listener = listener, None
        return result, secret_fd
    finally:
        if listener is not None:
            listener.close()
        for fd in received:
            os.close(fd)
