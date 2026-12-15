"""격리 작업자의 고정 Git 중계 클라이언트."""
import json
import socket
import sys

if __name__ == '__main__':
    if not (len(sys.argv) == 2 and sys.argv[1] == 'status') and not (len(sys.argv) == 3 and sys.argv[1] == 'execute'):
        sys.exit('사용법: git-workspace.py status 또는 execute JSON')
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(180)
            client.connect('/control/git-workspace.sock')
            client.sendall((sys.argv[1] + (' ' + sys.argv[2] if len(sys.argv) == 3 else '')).encode() + b'\n')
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
