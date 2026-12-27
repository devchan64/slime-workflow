"""공식 Hermes의 로컬 소유자 게이트웨이에 인증된 연결을 만든다.

공식 설치의 Python 환경에서 실행해야 한다. 기존 실행본만 탐색하며 시작하거나
재시작하지 않는다. 아직 운영 게이트웨이에 연결되지 않았다.
"""
from contextlib import asynccontextmanager
import asyncio
import importlib.util
import os
from pathlib import Path
import sys

from workflow.domains.hermes_agent.official_install import OFFICIAL_REVISION
from workflow.domains.hermes_agent.runtime_integrity import verify_hermes_source_checkout

GATEWAY_DISCOVERY_READY = 'ready'


def _require_committed_environment(prefix, committed):
    if committed is None or Path(prefix).resolve() != Path(committed).resolve():
        raise ValueError('공식 Hermes가 현재 선택한 Python 환경이 아닙니다.')


class VerifiedOfficialGateway:
    """검증된 연결 수명 안에서만 허용된 RPC를 제공한다."""
    def __init__(self, client, endpoint, *, verify_install=None):
        self._client = client
        self._verify_install = verify_install
        self.profile_id = endpoint.profile_id
        self.principal_id = f'uid:{os.getuid()}'
        self.instance_id = endpoint.instance_id
        self.authority_epoch = endpoint.authority_epoch

    async def rpc(self, method, **params):
        if self._client is None:
            raise ValueError('공식 Hermes 연결이 종료되었습니다.')
        if method not in ('ping', 'runtime.describe', 'session.create', 'prompt.submit', 'prompt.receipt'):
            raise ValueError('허용되지 않은 공식 Hermes RPC입니다.')
        return await self._client.rpc(method, **params)

    async def verify_current(self):
        """생성 요청 전후 연결된 인스턴스·프로필·세대를 다시 확인한다."""
        if self._verify_install is not None:
            await asyncio.to_thread(self._verify_install)
        info = await self.rpc('runtime.describe')
        pong = await self.rpc('ping')
        if (not isinstance(info, dict) or not isinstance(pong, dict) or pong.get('pong') is not True
                or info.get('profile_id') != self.profile_id or info.get('instance_id') != self.instance_id
                or info.get('authority_epoch') != self.authority_epoch
                or not isinstance(info.get('capabilities'), list)
                or 'durable-admission-v1' not in info.get('capabilities', [])):
            raise ValueError('공식 Hermes 게이트웨이 신원 또는 기능이 변경되었습니다.')
        if self._verify_install is not None:
            await asyncio.to_thread(self._verify_install)

    def _invalidate(self):
        self._client = None


@asynccontextmanager
async def connect_existing_official_gateway():
    """기본 공식 홈의 실행 중인 같은 사용자 게이트웨이에만 연결한다."""
    if os.name != 'posix' or not hasattr(os, 'getuid'):
        raise ValueError('지원하지 않는 공식 Hermes 소유자 인증 환경입니다.')
    home = Path.home() / '.hermes'
    source = home / 'hermes-agent'
    verify_hermes_source_checkout(source, prepared=False, revision=OFFICIAL_REVISION)
    spec = importlib.util.find_spec('hermes_cli')
    if spec is None or not spec.submodule_search_locations or Path(next(iter(spec.submodule_search_locations))).resolve() != (source / 'hermes_cli').resolve():
        raise ValueError('공식 Hermes Python 모듈 경로가 다릅니다.')
    from pm.environments import committed_venv_under
    def verify_install():
        verify_hermes_source_checkout(source, prepared=False, revision=OFFICIAL_REVISION)
        try:
            committed = committed_venv_under(source, home)
        except (OSError, RuntimeError, ValueError) as error:
            raise ValueError('공식 Hermes 의존성 환경을 확인할 수 없습니다.') from error
        _require_committed_environment(sys.prefix, committed)
    await asyncio.to_thread(verify_install)
    from hermes_cli.gateway_runtime import discover_gateway_endpoint
    from hermes_cli.gateway_client import connect_gateway
    discovery = discover_gateway_endpoint(home)
    endpoint = discovery.endpoint
    if (discovery.state != GATEWAY_DISCOVERY_READY or endpoint is None or endpoint.runtime_protocol != 1
            or endpoint.code_sha != OFFICIAL_REVISION):
        raise ValueError('검증된 실행 중인 공식 Hermes 게이트웨이를 찾을 수 없습니다.')
    # endpoint를 지정하면 공식 클라이언트가 없던 게이트웨이를 자동으로 시작하지 않는다.
    async with connect_gateway(endpoint=endpoint) as client:
        verified = VerifiedOfficialGateway(client, endpoint, verify_install=verify_install)
        try:
            await verified.verify_current()
            yield verified
        finally:
            verified._invalidate()
