"""통합 워크플로 MCP: Hermes 및 Agent Hub 도구의 공용 진입점."""
from __future__ import annotations

from mcp.server import MCPServer

from hermes_server import hermes_mcp_server
from agent_hub_server import hub_mcp


def build_unified_server() -> MCPServer:
    server = MCPServer(
        'slime-workflow',
        instructions=(
            'Hermes 워크플로 도구와 Agent Hub 협업 도구를 함께 제공합니다. '
            'Hermes 위임은 각 도구의 영향 범위와 게이트웨이 정책을 따르며, '
            'Agent Hub 메시지는 열린 앱 채팅에 자동 배달되지 않습니다. '
            '피어 파일 수정 위임은 게이트웨이에서 기본 비활성화되어 있습니다.'
        ),
    )
    names = set()
    for source in (hermes_mcp_server, hub_mcp):
        for tool in source._tool_manager.list_tools():
            if tool.name in names:
                raise ValueError(f'중복 MCP 도구 이름: {tool.name}')
            names.add(tool.name)
            server.add_tool(
                tool.fn, name=tool.name, title=tool.title,
                description=tool.description, annotations=tool.annotations,
                icons=tool.icons, meta=tool.meta,
                structured_output=tool.output_schema is not None,
            )
    return server


unified_mcp_server = build_unified_server()

if __name__ == '__main__':
    import os
    os.environ.setdefault('AGENT_HUB_AGENT', 'codex')
    unified_mcp_server.run(transport='stdio')
