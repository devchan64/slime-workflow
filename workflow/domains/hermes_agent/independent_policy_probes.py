"""고정 Hermes Python에서 실행할 정책 검사 코드와 종료 코드 계약.

검사 프로세스는 워크플로 패키지를 가져올 수 없다. 고정된 상수만 코드에 넣고
운영 경로와 설정은 실행 인자, 환경 또는 파일 디스크립터로 받는다.
"""
from workflow.domains.hermes_agent.independent_sandbox_command import SANDBOX_HOME_PATH
from workflow.domains.hermes_agent.independent_sandbox_entry import (
    CONFIG_BACKUP_TARGET, GATEWAY_CONFIG_LOADER, HERMES_CONFIG_NAME, HERMES_HOME_VARIABLE,
)
from workflow.domains.hermes_agent.runtime_home import MAX_BYTES

PROBE_EXIT_DISABLED = 0
PROBE_EXIT_ENABLED = 10
PROBE_EXIT_OVERLAY = 11
PROBE_EXIT_PROFILE_MISMATCH = 12
PROBE_EXIT_CONFIG_BACKEND = 13
CONFIG_BACKEND_VARIABLE = 'HERMES_CONFIG_BACKEND'
SUPPORTED_CONFIG_BACKENDS = ('', 'file')

# 원본 파일과 격리 마운트는 설치본의 설정 로더를 사용하되 검사로 백업을 만들지 않는다.
_FILE_POLICY_CHECK = f'''
with patch({CONFIG_BACKUP_TARGET!r}, return_value=None):
    effective_user_config = load_user_config_effective(active_config_path, fail_closed=True)
with patch.object(server, {GATEWAY_CONFIG_LOADER!r}, return_value=effective_user_config):
    auto_continue_enabled = server._auto_continue_config()[0]
sys.exit({PROBE_EXIT_ENABLED} if auto_continue_enabled else {PROBE_EXIT_DISABLED})
'''

HOME_POLICY_PROGRAM = f'''
from pathlib import Path
import sys
from unittest.mock import patch
import tui_gateway.server as server
from hermes_cli.config_effective import load_user_config_effective

expected_config_path = Path(sys.argv[1]) / {HERMES_CONFIG_NAME!r}
active_config_path = server._active_config_path()
if active_config_path.resolve() != expected_config_path.resolve():
    sys.exit({PROBE_EXIT_PROFILE_MISMATCH})
''' + _FILE_POLICY_CHECK

ISOLATED_POLICY_PROGRAM = f'''
from pathlib import Path
import sys
from unittest.mock import patch
import tui_gateway.server as server
from hermes_cli import managed_scope
from hermes_cli.config_effective import load_user_config_effective
from agent.safe_worker_policy import worker_config_snapshot

if managed_scope.get_managed_dir() is not None or worker_config_snapshot() is not None:
    sys.exit({PROBE_EXIT_OVERLAY})
active_config_path = server._active_config_path()
if active_config_path != Path({SANDBOX_HOME_PATH!r}) / {HERMES_CONFIG_NAME!r}:
    sys.exit({PROBE_EXIT_PROFILE_MISMATCH})
''' + _FILE_POLICY_CHECK

# 설치본을 가져오는 동안 환경이 바뀔 수 있으므로 전후에 모두 확인한다.
SEALED_POLICY_PROGRAM = f'''
from pathlib import Path
import os
import sys

def require_file_backend():
    if os.environ.get({CONFIG_BACKEND_VARIABLE!r}, '').strip().lower() not in {SUPPORTED_CONFIG_BACKENDS!r}:
        sys.exit({PROBE_EXIT_CONFIG_BACKEND})

require_file_backend()
from unittest.mock import patch
import hermes_yaml
from hermes_cli import managed_scope
from hermes_cli.config_effective import _effective
from agent.safe_worker_policy import worker_config_snapshot
import tui_gateway.server as server

require_file_backend()
if managed_scope.get_managed_dir() is not None or worker_config_snapshot() is not None:
    sys.exit({PROBE_EXIT_OVERLAY})
expected_config_path = Path(os.environ[{HERMES_HOME_VARIABLE!r}]) / {HERMES_CONFIG_NAME!r}
if server._active_config_path().resolve() != expected_config_path.resolve():
    sys.exit({PROBE_EXIT_PROFILE_MISMATCH})
sealed_config_bytes = os.pread(int(sys.argv[1]), {MAX_BYTES + 1}, 0)
parsed_config_data = hermes_yaml.safe_load(sealed_config_bytes)
with patch.object(server, {GATEWAY_CONFIG_LOADER!r}, return_value=_effective(parsed_config_data)):
    auto_continue_enabled = server._auto_continue_config()[0]
sys.exit({PROBE_EXIT_ENABLED} if auto_continue_enabled else {PROBE_EXIT_DISABLED})
'''
