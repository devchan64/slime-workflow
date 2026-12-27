"""격리 작업자의 고정 Git 중계 클라이언트."""
import json
import socket
import sys

# 격리 환경에 이 파일만 복사한다. 호스트 중계기도 아래 명령을 가져다 쓴다.
STATUS_COMMAND = 'status'
EXECUTE_COMMAND = 'execute'
CONTROL_SOCKET = '/control/git-workspace.sock'


def encode_workspace_request(arguments):
    if len(arguments) == 1 and arguments[0] == STATUS_COMMAND:
        return STATUS_COMMAND.encode() + b'\n'
    if len(arguments) == 2 and arguments[0] == EXECUTE_COMMAND:
        return (EXECUTE_COMMAND + ' ' + arguments[1]).encode() + b'\n'
    raise SystemExit('사용법: git-workspace.py status 또는 execute JSON')


if __name__ == '__main__':
    request = encode_workspace_request(sys.argv[1:])
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(180)
            client.connect(CONTROL_SOCKET)
            client.sendall(request)
            with client.makefile('rb') as stream:
                data = stream.readline(1024 * 1024 + 1)
        if not data.endswith(b'\n') or len(data) > 1024 * 1024:
            raise ValueError('Git 응답 크기 또는 형식 오류')
        result = json.loads(data)
        print(json.dumps(result, ensure_ascii=False))
        if 'error' in result:
            sys.exit(1)
    except (OSError, ValueError):
        sys.exit('Git 중계에 연결할 수 없습니다.')
