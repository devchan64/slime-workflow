#!/usr/bin/env bash
# 현재 셸의 격리 실행 가능 여부와 게이트웨이의 관측 정보를 구분한다.
set -u
port="${1:-8771}"
if [[ ! "$port" =~ ^[0-9]+$ ]] || (( port < 1 || port > 65535 )); then
  printf '%s\n' '포트는 1~65535 사이의 숫자여야 합니다.' >&2
  exit 2
fi
if command -v bwrap >/dev/null 2>&1 && bwrap --die-with-parent --unshare-all --ro-bind /usr /usr --ro-bind /bin /bin --ro-bind /lib /lib --ro-bind /lib64 /lib64 --proc /proc --dev /dev -- /bin/true; then
  printf '%s\n' '현재 셸: bubblewrap 네임스페이스 생성 성공'
  sandbox_result=0
else
  printf '%s\n' '현재 셸: bubblewrap 네임스페이스 생성 실패 (게이트웨이 결과는 별도)' >&2
  sandbox_result=1
fi
python3 - "$port" <<'PY'
import json
from pathlib import Path
import sys
from urllib.request import urlopen

GATEWAY_ROLE = 'management-gateway'

try:
    with urlopen(f'http://127.0.0.1:{int(sys.argv[1])}/management/health', timeout=3) as response:
        record = json.load(response)
    pid = record.get('pid')
    if record.get('role') != GATEWAY_ROLE or type(pid) is not int or pid <= 1:
        raise ValueError('게이트웨이 상태 응답 형식 오류')
    print(f'게이트웨이 자체 보고 PID: {pid} (프로세스 소유권 증명 아님)')
    status = Path(f'/proc/{pid}/status').read_text()
    for line in status.splitlines():
        if line.startswith(('NSpid:', 'NoNewPrivs:', 'Seccomp:')):
            print('게이트웨이 ' + line)
    print('이 상태값만으로 게이트웨이의 bubblewrap 실행 성공 여부를 확정할 수 없습니다.')
except (OSError, ValueError, json.JSONDecodeError) as error:
    print(f'게이트웨이 상태 확인 불가: {error}', file=sys.stderr)
    sys.exit(1)
PY
gateway_result=$?
if (( gateway_result != 0 )); then
  exit "$gateway_result"
fi
exit "$sandbox_result"
