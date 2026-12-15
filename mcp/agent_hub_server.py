"""Agent Hub MCP adapter: all operations use the workflow gateway."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
from typing import Any
import urllib.error
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from workflow.common.management_environment import (
    DEFAULT_GATEWAY_ADDRESS,
    validate_gateway_address,
)
from workflow.domains.agent_hub.peer import current_depth, ensure_depth_allowed

hub_mcp = MCPServer(
    "agent-hub",
    instructions=(
        "협업 보드와 읽기 전용 상대 CLI 대화는 워크플로우 게이트웨이를 사용합니다. "
        "파일 수정 위임(delegate_peer_edit)은 기본 비활성화되어 있으며, "
        "Codex가 명시적으로 등록한 요청의 최종 보드 답변은 게이트웨이 전달기가 세션에 접수할 수 있습니다."
    ),
)


def call_gateway(name, values):
    address = validate_gateway_address(
        os.environ.get("SLIME_MANAGEMENT_GATEWAY_URL", DEFAULT_GATEWAY_ADDRESS)
    )
    agent = os.environ.get("AGENT_HUB_AGENT", "").strip().lower()
    delegation_depth = current_depth()
    payload = {"agent": agent, **values}
    body = json.dumps(
        {
            "service": "agent-hub",
            "command": "agent-hub-" + name.replace("_", "-"),
            "payload": payload,
        },
        ensure_ascii=False,
        allow_nan=False,
    ).encode()
    request = urllib.request.Request(
        address + "/management/command",
        data=body,
        headers={
            "Content-Type": "application/json",
            "Origin": address,
            "X-Agent-Hub-Depth": str(delegation_depth),
        },
    )

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args):
            raise ValueError("게이트웨이 리다이렉트는 허용하지 않습니다.")

    try:
        with urllib.request.build_opener(
            urllib.request.ProxyHandler({}), NoRedirect()
        ).open(request, timeout=1230) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        try:
            details = json.loads(exc.read(16000)).get("error", str(exc))
        except (ValueError, UnicodeError):
            details = str(exc)
        raise ToolError(f"게이트웨이 호출 실패: {details}") from exc
    except (urllib.error.URLError, ValueError) as exc:
        raise ToolError(f"게이트웨이 호출 실패: {exc}") from exc


@hub_mcp.tool(
    annotations=ToolAnnotations(
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=False,
    )
)
def hub_status(repo: str = "") -> dict[str, Any]:
    """공유 협업 보드 요약(활성 에이전트, 진행/대기 태스크, 미확인 메시지 수, 파일 잠금, 최근 노트)을 조회한다."""
    return call_gateway("hub_status", locals())


@hub_mcp.tool(
    annotations=ToolAnnotations(
        read_only_hint=False,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=False,
    )
)
def register_presence(
    working_dir: str,
    summary: str,
    branch: str = "",
    focus_paths: list[str] | None = None,
) -> dict[str, Any]:
    """현재 에이전트가 어느 디렉터리·브랜치·파일 영역에서 무엇을 작업 중인지 보드에 등록/갱신한다."""
    return call_gateway("register_presence", locals())


@hub_mcp.tool(
    annotations=ToolAnnotations(
        read_only_hint=False,
        destructive_hint=False,
        idempotent_hint=False,
        open_world_hint=False,
    )
)
def create_task(
    title: str,
    description: str,
    mode: str = "implement",
    assignee: str = "",
    repo: str = "",
    allowed_paths: list[str] | None = None,
    priority: str = "normal",
) -> dict[str, Any]:
    """공유 태스크를 생성한다. mode는 'review'(읽기 전용 검토), 'discuss'(설계 토론), 'implement'(파일 수정 허용) 중 하나다. assignee='peer'면 상대 에이전트에 배정된다."""
    return call_gateway("create_task", locals())


@hub_mcp.tool(
    annotations=ToolAnnotations(
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=False,
    )
)
def list_tasks(
    status: str = "",
    assignee: str = "",
    mode: str = "",
    repo: str = "",
    limit: int = 30,
) -> dict[str, Any]:
    """태스크 목록을 조건별로 조회한다. status: todo|in_progress|review|blocked|done|cancelled, mode: review|discuss|implement."""
    return call_gateway("list_tasks", locals())


@hub_mcp.tool(
    annotations=ToolAnnotations(
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=False,
    )
)
def get_task(task_id: int) -> dict[str, Any]:
    """특정 태스크의 상세 정보와 연결된 메시지·노트·활성 파일 잠금을 조회한다."""
    return call_gateway("get_task", locals())


@hub_mcp.tool(
    annotations=ToolAnnotations(
        read_only_hint=False,
        destructive_hint=False,
        idempotent_hint=False,
        open_world_hint=False,
    )
)
def claim_task(task_id: int, note: str = "") -> dict[str, Any]:
    """태스크를 현재 에이전트 소유(in_progress)로 원자적 선점한다. 상대가 이미 진행 중이면 거부된다."""
    return call_gateway("claim_task", locals())


@hub_mcp.tool(
    annotations=ToolAnnotations(
        read_only_hint=False,
        destructive_hint=False,
        idempotent_hint=False,
        open_world_hint=False,
    )
)
def update_task(
    task_id: int,
    status: str = "",
    result_summary: str = "",
    handoff_to: str = "",
    changed_files: list[str] | None = None,
    verification: str = "",
) -> dict[str, Any]:
    """태스크 상태·결과 요약·변경 파일·검증 결과를 갱신한다. 선점 중 태스크는 소유자만 수정할 수 있으며 handoff_to='peer' 시 핸드오프 메시지가 자동 발송된다."""
    return call_gateway("update_task", locals())


@hub_mcp.tool(
    annotations=ToolAnnotations(
        read_only_hint=False,
        destructive_hint=False,
        idempotent_hint=False,
        open_world_hint=False,
    )
)
def post_message(
    body: str,
    to_agent: str = "peer",
    kind: str = "info",
    subject: str = "",
    task_id: int | None = None,
    refs: list[str] | None = None,
    request_id: str = "",
) -> dict[str, Any]:
    """body는 '[Agent Hub 협업 요청 v1]' 또는 '[Agent Hub 협업 답변 v1]' 다음에 작업 주체, 출처 화면, 출처 세션 ID, 응답 대상·기대 결과, 목적·내용, 관련 기록, 확인 상태를 각각 '항목: 값' 한 줄로 포함한다. 답변의 관련 기록에는 message:숫자 ID가 필요하다. 확인할 수 없는 출처는 '확인 불가'로 적는다. request_id를 지정하면 동일 요청 재시 중복을 방지한다."""
    return call_gateway("post_message", locals())


@hub_mcp.tool(
    annotations=ToolAnnotations(
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=False,
    )
)
def read_messages(
    only_unread: bool = True,
    include_sent: bool = False,
    task_id: int | None = None,
    limit: int = 20,
) -> dict[str, Any]:
    """현재 에이전트가 받은 메시지/핸드오프를 조회한다. 읽음 처리는 확인 후 ack_messages를 호출한다."""
    return call_gateway("read_messages", locals())


@hub_mcp.tool(
    annotations=ToolAnnotations(
        read_only_hint=False,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=False,
    )
)
def ack_messages(message_ids: list[int]) -> dict[str, Any]:
    """확인 완료한 메시지 ID 목록을 읽음 처리한다."""
    return call_gateway("ack_messages", locals())


@hub_mcp.tool(
    annotations=ToolAnnotations(
        read_only_hint=False,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=False,
    )
)
def save_note(
    key: str,
    title: str,
    content: str,
    tags: list[str] | None = None,
    task_id: int | None = None,
) -> dict[str, Any]:
    """두 에이전트가 공유할 설계 결정(ADR), API 계약, 검증 결과를 키별로 저장/갱신한다."""
    return call_gateway("save_note", locals())


@hub_mcp.tool(
    annotations=ToolAnnotations(
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=False,
    )
)
def list_notes(query: str = "", tag: str = "", limit: int = 30) -> dict[str, Any]:
    """공유 노트를 검색어·태그로 조회한다."""
    return call_gateway("list_notes", locals())


@hub_mcp.tool(
    annotations=ToolAnnotations(
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=False,
    )
)
def get_note(key: str) -> dict[str, Any]:
    """특정 키의 공유 노트 전체 본문을 읽는다."""
    return call_gateway("get_note", locals())


@hub_mcp.tool(
    annotations=ToolAnnotations(
        read_only_hint=False,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=False,
    )
)
def lock_paths(
    paths: list[str],
    reason: str,
    task_id: int | None = None,
    ttl_minutes: int = 30,
) -> dict[str, Any]:
    """파일 또는 디렉터리 경로에 소프트 잠금을 건다. 상대 에이전트와 겹치는 경로가 있으면 acquired=False와 충돌 정보를 반환한다."""
    return call_gateway("lock_paths", locals())


@hub_mcp.tool(
    annotations=ToolAnnotations(
        read_only_hint=False,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=False,
    )
)
def unlock_paths(
    paths: list[str] | None = None, task_id: int | None = None
) -> dict[str, Any]:
    """현재 에이전트가 보유한 경로 잠금을 해제한다. paths와 task_id를 모두 생략하면 내 모든 잠금을 해제한다."""
    return call_gateway("unlock_paths", locals())


@hub_mcp.tool(
    annotations=ToolAnnotations(
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=False,
    )
)
def list_locks(include_expired: bool = False) -> dict[str, Any]:
    """현재 활성화된 파일/디렉터리 잠금 목록을 조회한다."""
    return call_gateway("list_locks", locals())


@hub_mcp.tool(
    annotations=ToolAnnotations(
        read_only_hint=False,
        destructive_hint=False,
        idempotent_hint=False,
        open_world_hint=True,
    )
)
def chat_with_peer(
    message: str,
    working_dir: str = "",
    session_id: str = "",
    timeout_seconds: int = 300,
    allow_private_paths: list[str] | None = None,
) -> dict[str, Any]:
    """상대 CLI에 읽기 전용 샌드박스로 질문하고 답변을 받는다. session_id를 지정하면 해당 CLI 대화를 이어간다. 질문과 답변은 공유 보드에 기록한다."""
    try:
        ensure_depth_allowed()
    except RuntimeError as exc:
        raise ToolError(str(exc)) from exc
    return call_gateway("chat_with_peer", locals())


@hub_mcp.tool(
    annotations=ToolAnnotations(
        read_only_hint=False,
        destructive_hint=False,
        idempotent_hint=False,
        open_world_hint=True,
    )
)
def ask_peer_review(
    prompt: str,
    working_dir: str = "",
    session_id: str = "",
    images: list[str] | None = None,
    task_id: int | None = None,
    timeout_seconds: int = 300,
    record_to_hub: bool = True,
    allow_private_paths: list[str] | None = None,
) -> dict[str, Any]:
    """[읽기 전용] 상대 에이전트(Codex ↔ Antigravity)를 읽기 전용 샌드박스 모드(read-only / plan+sandbox)로 호출해 코드 리뷰·설계 토론·질의응답을 받는다."""
    try:
        ensure_depth_allowed()
    except RuntimeError as exc:
        raise ToolError(str(exc)) from exc
    return call_gateway("ask_peer_review", locals())


@hub_mcp.tool(
    annotations=ToolAnnotations(
        read_only_hint=False,
        destructive_hint=True,
        idempotent_hint=False,
        open_world_hint=True,
    )
)
def delegate_peer_edit(
    prompt: str,
    working_dir: str,
    task_id: int | None = None,
    allowed_paths: list[str] | None = None,
    use_worktree: bool = False,
    session_id: str = "",
    timeout_seconds: int = 600,
    record_to_hub: bool = True,
    allow_private_paths: list[str] | None = None,
) -> dict[str, Any]:
    """[기본 비활성화] 파일 수정 위임은 게이트웨이 정책상 차단되어 있다. 읽기 전용 검토(ask_peer_review) 또는 공유 보드 핸드오프를 사용하세요."""
    try:
        ensure_depth_allowed()
    except RuntimeError as exc:
        raise ToolError(str(exc)) from exc
    return call_gateway("delegate_peer_edit", locals())


@hub_mcp.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False,
                                          idempotent_hint=False, open_world_hint=True))
def create_app_chat(message: str, title: str) -> dict[str, Any]:
    """현재 워크스페이스에 Antigravity 앱 대화를 생성하고 프로젝트 목록 등재 여부를 반환한다."""
    return call_gateway("create_app_chat", locals())


@hub_mcp.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False,
                                          idempotent_hint=False, open_world_hint=True))
def send_app_message(session_id: str, request_id: str, message: str) -> dict[str, Any]:
    """앱 대화 UUID에 후속 메시지를 보낸다. delivery=unconfirmed는 앱 대화 기록에서 접수가 확인되지 않았다는 뜻이다. 새 요청 UUID를 지정하고 같은 두 ID로 회신을 조회한다."""
    return call_gateway("send_app_message", locals())


@hub_mcp.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=True))
def send_app_message_to_codex(session_id: str, request_id: str, message: str, thread_id: str) -> dict[str, Any]:
    """앱 메시지와 최종 회신의 Codex 세션 알림을 함께 등록한다. 같은 요청 ID를 재전송하지 않는다."""
    return call_gateway('send_app_message_to_codex', locals())


@hub_mcp.tool(annotations=ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False))
def app_codex_delivery_status(request_id: str) -> dict[str, Any]:
    """앱 요청의 발송 상태와 Codex 알림 접수 상태를 조회한다."""
    return call_gateway('app_codex_delivery_status', locals())


@hub_mcp.tool(annotations=ToolAnnotations(read_only_hint=True, destructive_hint=False,
                                          idempotent_hint=True, open_world_hint=False))
def read_app_reply(session_id: str, request_id: str) -> dict[str, Any]:
    """앱 대화와 요청 UUID로 다음 사용자 입력 전까지의 최신 완료 답변을 조회한다. delivery=observed는 요청 확인, unconfirmed는 전달 미확인이다. pending, 진행 안내 또는 response_truncated=true(일부 생략)이면 재전송 없이 같은 ID로 다시 조회한다."""
    return call_gateway("read_app_reply", locals())


@hub_mcp.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=True, open_world_hint=False))
def register_codex_delivery(request_id: int, thread_id: str) -> dict[str, Any]:
    """Codex의 보드 요청을 명시적으로 세션 UUID에 연결한다. Codex 정체성만 허용한다."""
    return call_gateway('register_codex_delivery', locals())


@hub_mcp.tool(annotations=ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False))
def codex_delivery_status(request_id: int) -> dict[str, Any]:
    """등록된 요청의 접수 상태를 조회한다. queued는 세션 재개 성공을 보장하지 않는다."""
    return call_gateway('codex_delivery_status', locals())


@hub_mcp.tool(annotations=ToolAnnotations(read_only_hint=True, destructive_hint=False,
                                          idempotent_hint=True, open_world_hint=False))
def list_app_chats(query: str = "") -> dict[str, Any]:
    """현재 프로젝트의 Antigravity 앱 대화를 제목으로 검색해 ID와 제목을 반환한다."""
    return call_gateway("list_app_chats", locals())


if __name__ == "__main__":
    from unified_server import unified_mcp_server
    unified_mcp_server.run(transport="stdio")
