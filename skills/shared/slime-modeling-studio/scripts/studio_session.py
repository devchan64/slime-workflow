"""저장소 루트에서 전용 MCP 파이썬으로 사용한다. 기존 세션을 종료하거나 요청을 재전송하지 않는다."""

import json
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from mcp.client.stdio import stdio_client

from mcp import ClientSession, StdioServerParameters

SERVER = Path("mcp/hermes_server.py")
SERVICE = "modeling-studio"
LIST = "list_management_gateway_commands"
EXECUTE = "execute_management_gateway_command"


@asynccontextmanager
async def studio_session():
    """새 stdio 세션과 게이트웨이의 명령 목록을 확인하고 블록 종료 시 새 연결만 닫는다."""
    # stdio 기본 환경은 사용자 지정 게이트웨이 주소를 제외한다. 다른 환경 변수는 전달하지 않는다.
    from workflow.common.management_commands import CLI_GATEWAY_ENVIRONMENT_KEY
    from workflow.common.management_environment import validate_gateway_address

    address = os.environ.get(CLI_GATEWAY_ENVIRONMENT_KEY)
    environment = {CLI_GATEWAY_ENVIRONMENT_KEY: validate_gateway_address(address)} if address else None
    server = StdioServerParameters(
        command=sys.executable, args=[str(SERVER.resolve(strict=True))], env=environment
    )
    async with stdio_client(server) as streams, ClientSession(*streams) as session:
        await session.initialize()

        async def call(tool, **fields):
            reply = await session.call_tool(tool, dict(service=SERVICE, **fields))
            if reply.is_error:
                raise RuntimeError(reply.content[0].text)
            return reply.structured_content or json.loads(reply.content[0].text)

        commands = (await call(LIST))["commands"]

        async def execute(command, payload):
            if command not in commands:
                raise ValueError("게이트웨이에 등록되지 않은 스튜디오 명령입니다.")
            return (await call(EXECUTE, command=command, payload=payload))["result"]

        yield commands, execute
