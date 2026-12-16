"""임시 게이트웨이의 원본 상태 도구를 MCP 전용 Python에서 호출한다."""
import asyncio
import json
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def query_source(kind, service, job_id):
    params = StdioServerParameters(command=sys.executable,
                                   args=['workflow/domains/hermes_agent/mcp_server.py'],
                                   cwd=os.getcwd(), env=dict(os.environ))
    tool = f'read_hermes_{kind}_source_status'
    request = {f'{kind}_service_name': service, 'job_identifier_value': job_id}
    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            if tool not in {item.name for item in (await session.list_tools()).tools}:
                raise RuntimeError(f'MCP 도구 누락: {tool}')
            result = await session.call_tool(tool, request)
            if result.is_error:
                raise RuntimeError(str(result.content))
            value = result.structured_content or json.loads(result.content[0].text)
            invalid = {**request, 'job_identifier_value': '../invalid'}
            if not (await session.call_tool(tool, invalid)).is_error:
                raise RuntimeError('잘못된 작업 ID 허용')
            return value


if __name__ == '__main__':
    print(json.dumps(asyncio.run(query_source(*sys.argv[1:]))))
