#!/usr/bin/env python3
"""Codex와 Antigravity가 공유 협업 보드와 역할별 위임 도구로 함께 일하는 MCP 서버."""
from __future__ import annotations

import os
from pathlib import Path
import sys
from typing import Any

# 이전 등록과 DB 위치는 이관이 완료될 때까지 보존한다.
WORKSPACE_DIR = Path(__file__).resolve().parents[5]
HUB_DIR = WORKSPACE_DIR / ".qa" / "agent-hub"

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from ..message_contract import (
    ANTIGRAVITY_AGENT_ID,
    CODEX_AGENT_ID,
    CURRENT_AGENT_TARGET,
    DEFAULT_PEER_TARGET,
)
from .peer import (
    call_peer,
    ensure_depth_allowed,
    is_peer_edit_delegation_enabled,
    resolve_images,
    resolve_working_dir,
)
from .store import HubStore

DEFAULT_WORKSPACE_ROOT = HUB_DIR.parent.parent
WORKSPACE_ROOT = Path(
    os.environ.get("AGENT_HUB_WORKSPACE", str(DEFAULT_WORKSPACE_ROOT))
).resolve(strict=False)
DB_PATH = Path(
    os.environ.get("AGENT_HUB_DB", str(HUB_DIR / "data" / "hub.sqlite"))
).resolve(strict=False)
AGENT_NAME = os.environ.get("AGENT_HUB_AGENT", "unknown").strip().lower() or "unknown"
DEFAULT_PEER = (
    os.environ.get("AGENT_HUB_PEER", "").strip().lower()
    or (ANTIGRAVITY_AGENT_ID if AGENT_NAME == CODEX_AGENT_ID else CODEX_AGENT_ID)
)

store = HubStore(db_path=DB_PATH, workspace_root=WORKSPACE_ROOT)

INSTRUCTIONS = (
    f"현재 에이전트는 '{AGENT_NAME}', 기본 협업 상대는 '{DEFAULT_PEER}'입니다. "
    "두 에이전트가 각자의 창에서 함께 작업할 때 이 공유 협업 보드로 태스크·핸드오프 메시지·공유 노트·파일 경로 잠금을 동기화하세요. "
    "작업 시작 시 hub_status와 read_messages로 상대의 진행 상황과 미확인 핸드오프를 먼저 확인하고, "
    "파일을 수정하기 전에 lock_paths로 수정 영역을 선점해 충돌을 방지하세요. "
    "상대 에이전트의 즉각적인 응답이 필요하면 읽기 전용 검토/토론에는 ask_peer_review 또는 chat_with_peer를 사용하세요. "
    "파일 수정 위임(delegate_peer_edit)은 기본 비활성화되어 있습니다."
)

hub_mcp = MCPServer("agent-hub", instructions=INSTRUCTIONS)


def _resolve_target_agent(raw: str) -> str:
    cleaned = raw.strip().lower()
    if cleaned in ("", DEFAULT_PEER_TARGET):
        return DEFAULT_PEER
    return cleaned


# =============================================================================
# 1. 보드 현황 & 프레즌스
# =============================================================================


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
    try:
        summary = store.status_summary(AGENT_NAME, repo=repo.strip() or None)
        summary["default_peer"] = DEFAULT_PEER
        summary["workspace_root"] = str(WORKSPACE_ROOT)
        return summary
    except (OSError, ValueError) as exc:
        raise ToolError(f"보드 현황 조회 실패: {exc}") from exc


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
    try:
        resolved_dir = resolve_working_dir(
            working_dir, WORKSPACE_ROOT, enforce_private_policy=False
        )
        return store.register_presence(
            agent_name=AGENT_NAME,
            working_dir=str(resolved_dir),
            summary=summary.strip(),
            branch=branch.strip(),
            focus_paths=focus_paths,
        )
    except (OSError, ValueError) as exc:
        raise ToolError(f"에이전트 상태 등록 실패: {exc}") from exc


# =============================================================================
# 2. 태스크 보드 (review / discuss / implement 모드 분리)
# =============================================================================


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
    try:
        resolved_assignee = (
            _resolve_target_agent(assignee) if assignee.strip() else ""
        )
        return store.create_task(
            created_by=AGENT_NAME,
            title=title,
            description=description,
            mode=mode,
            assignee=resolved_assignee,
            repo=repo,
            allowed_paths=allowed_paths,
            priority=priority,
        )
    except (OSError, ValueError) as exc:
        raise ToolError(f"태스크 생성 실패: {exc}") from exc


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
    try:
        target_assignee = (
            AGENT_NAME
            if assignee.strip().lower() == CURRENT_AGENT_TARGET
            else (_resolve_target_agent(assignee) if assignee.strip() else None)
        )
        tasks = store.list_tasks(
            status=status.strip() or None,
            assignee=target_assignee,
            mode=mode.strip() or None,
            repo=repo.strip() or None,
            limit=limit,
        )
        return {"tasks": tasks, "count": len(tasks)}
    except (OSError, ValueError) as exc:
        raise ToolError(f"태스크 목록 조회 실패: {exc}") from exc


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
    try:
        return store.get_task(task_id)
    except (OSError, ValueError) as exc:
        raise ToolError(f"태스크 조회 실패: {exc}") from exc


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
    try:
        return store.claim_task(task_id, agent_name=AGENT_NAME, note=note)
    except (OSError, ValueError) as exc:
        raise ToolError(f"태스크 선점 실패: {exc}") from exc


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
    """태스크 상태·결과 요약·변경 파일·검증 결과를 갱신한다. handoff_to='peer'를 넘기면 상대 에이전트에게 핸드오프 메시지도 자동 발송한다."""
    try:
        resolved_handoff = (
            _resolve_target_agent(handoff_to) if handoff_to.strip() else None
        )
        return store.update_task(
            task_id,
            agent_name=AGENT_NAME,
            status=status.strip() or None,
            result_summary=result_summary if result_summary != "" else None,
            handoff_to=resolved_handoff,
            changed_files=changed_files,
            verification=verification if verification != "" else None,
        )
    except (OSError, ValueError) as exc:
        raise ToolError(f"태스크 갱신 실패: {exc}") from exc


# =============================================================================
# 3. 핸드오프 & 메시지함
# =============================================================================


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
    to_agent: str = DEFAULT_PEER_TARGET,
    kind: str = "info",
    subject: str = "",
    task_id: int | None = None,
    refs: list[str] | None = None,
) -> dict[str, Any]:
    """상대 에이전트(또는 'all')에게 핸드오프·검토 요청·질문·결과 메시지를 보낸다. kind: handoff|review_request|review_result|question|info."""
    try:
        target = _resolve_target_agent(to_agent)
        return store.post_message(
            from_agent=AGENT_NAME,
            to_agent=target,
            body=body,
            kind=kind,
            subject=subject,
            task_id=task_id,
            refs=refs,
        )
    except (OSError, ValueError) as exc:
        raise ToolError(f"메시지 전송 실패: {exc}") from exc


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
    try:
        messages = store.read_messages(
            agent_name=AGENT_NAME,
            only_unread=only_unread,
            include_sent=include_sent,
            task_id=task_id,
            limit=limit,
        )
        return {"agent": AGENT_NAME, "messages": messages, "count": len(messages)}
    except (OSError, ValueError) as exc:
        raise ToolError(f"메시지 조회 실패: {exc}") from exc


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
    try:
        return store.ack_messages(message_ids, agent_name=AGENT_NAME)
    except (OSError, ValueError) as exc:
        raise ToolError(f"메시지 읽음 처리 실패: {exc}") from exc


# =============================================================================
# 4. 공유 메모리 / 결정 노트
# =============================================================================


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
    try:
        return store.save_note(
            key=key,
            title=title,
            content=content,
            updated_by=AGENT_NAME,
            tags=tags,
            task_id=task_id,
        )
    except (OSError, ValueError) as exc:
        raise ToolError(f"노트 저장 실패: {exc}") from exc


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
    try:
        notes = store.list_notes(
            query=query.strip() or None,
            tag=tag.strip() or None,
            limit=limit,
        )
        return {"notes": notes, "count": len(notes)}
    except (OSError, ValueError) as exc:
        raise ToolError(f"노트 목록 조회 실패: {exc}") from exc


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
    try:
        return store.get_note(key)
    except (OSError, ValueError) as exc:
        raise ToolError(f"노트 조회 실패: {exc}") from exc


# =============================================================================
# 5. 파일 충돌 방지 잠금 (Path Lease)
# =============================================================================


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
    try:
        return store.lock_paths(
            owner_agent=AGENT_NAME,
            paths=paths,
            reason=reason,
            task_id=task_id,
            ttl_minutes=ttl_minutes,
        )
    except (OSError, ValueError) as exc:
        raise ToolError(f"경로 잠금 실패: {exc}") from exc


@hub_mcp.tool(
    annotations=ToolAnnotations(
        read_only_hint=False,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=False,
    )
)
def unlock_paths(
    paths: list[str] | None = None,
    task_id: int | None = None,
) -> dict[str, Any]:
    """현재 에이전트가 보유한 경로 잠금을 해제한다. paths와 task_id를 모두 생략하면 내 모든 잠금을 해제한다."""
    try:
        return store.unlock_paths(
            owner_agent=AGENT_NAME,
            paths=paths,
            task_id=task_id,
        )
    except (OSError, ValueError) as exc:
        raise ToolError(f"경로 잠금 해제 실패: {exc}") from exc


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
    try:
        locks = store.list_locks(include_expired=include_expired)
        return {"locks": locks, "count": len(locks)}
    except (OSError, ValueError) as exc:
        raise ToolError(f"잠금 목록 조회 실패: {exc}") from exc


# =============================================================================
# 6. 역할별 상대 에이전트 직접 호출 (읽기 전용 검토 vs 파일 수정 위임)
# =============================================================================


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
    """상대 CLI에 읽기 전용 샌드박스로 질문하고 답변을 받는다. session_id를 지정하면 해당 CLI 대화를 이어간다. 열린 앱 채팅으로 배달되지는 않는다. 질문과 답변은 공유 보드에 기록한다."""
    if not message.strip():
        raise ToolError("message는 비어 있을 수 없습니다.")
    try:
        ensure_depth_allowed()
        target_dir = resolve_working_dir(
            working_dir, WORKSPACE_ROOT, allow_private_paths=allow_private_paths
        )
        question = store.post_message(
            from_agent=AGENT_NAME, to_agent=DEFAULT_PEER, kind="question",
            subject="[CLI 대화 질문]", body=message.strip(),
            peer_session_id=session_id.strip(),
        )
        try:
            result = call_peer(
                peer_name=DEFAULT_PEER,
                prompt=(
                    "읽기 전용 질의응답 요청입니다. 파일·설정 변경과 셸 명령 실행을 하지 말고, "
                    "지정된 작업 디렉터리 내 파일 읽기만 사용해 답하세요.\n\n"
                    + message.strip()
                ),
                working_dir=target_dir, read_only=True,
                session_id=session_id.strip() or None,
                timeout_seconds=timeout_seconds,
            )
        except (OSError, RuntimeError, ValueError) as exc:
            raise ToolError(f"상대 호출 실패 (보드 질문 ID: {question['id']}): {exc}") from exc
        if not result.get("session_id") or not result.get("response", "").strip():
            raise ToolError(f"상대 응답 또는 세션 ID가 비어 있습니다 (보드 질문 ID: {question['id']}).")
        if session_id.strip() and result["session_id"] != session_id.strip():
            raise ToolError(f"상대가 다른 세션 ID를 반환했습니다 (보드 질문 ID: {question['id']}).")
        answer = store.post_message(
            from_agent=DEFAULT_PEER, to_agent=AGENT_NAME, kind="info",
            subject=f"[CLI 대화 답변] 질문 #{question['id']}", body=result["response"],
            refs=[f"message:{question['id']}"], peer_session_id=result["session_id"],
        )
        result.update(question_message_id=question["id"], answer_message_id=answer["id"])
        return result
    except (OSError, RuntimeError, ValueError) as exc:
        raise ToolError(f"상대 대화 실패: {exc}") from exc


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
    """[읽기 전용] 상대 에이전트(Codex ↔ Antigravity)를 읽기 전용 샌드박스 모드(read-only / plan+sandbox)로 호출해 코드 리뷰·설계 토론·질의응답을 받는다. 파일 수정은 금지된다."""
    if not prompt.strip():
        raise ToolError("prompt는 비어 있을 수 없습니다.")
    try:
        ensure_depth_allowed()
        target_dir = resolve_working_dir(
            working_dir, WORKSPACE_ROOT, allow_private_paths=allow_private_paths
        )
        resolved_imgs = resolve_images(
            images, WORKSPACE_ROOT, allow_private_paths=allow_private_paths
        )
        guarded_prompt = (
            "읽기 전용 검토/토론 요청입니다. 파일 수정, 설정 변경, 셸 명령 실행, 외부 전송을 하지 말고 "
            "지정 작업 디렉터리 내 파일 읽기만 사용해 근거와 파일 경로·줄 번호, 불확실성을 밝혀 한국어로 간결하게 답하세요.\n\n"
            + prompt.strip()
        )
        result = call_peer(
            peer_name=DEFAULT_PEER,
            prompt=guarded_prompt,
            working_dir=target_dir,
            read_only=True,
            session_id=session_id.strip() or None,
            images=resolved_imgs,
            timeout_seconds=timeout_seconds,
        )
        if record_to_hub:
            msg = store.post_message(
                from_agent=DEFAULT_PEER,
                to_agent=AGENT_NAME,
                kind="review_result",
                subject=f"[즉시 검토 응답] {target_dir.name}",
                body=result["response"] or "(빈 응답)",
                task_id=task_id,
                peer_session_id=result["session_id"],
            )
            result["hub_message_id"] = msg["id"]
        return result
    except (OSError, RuntimeError, ValueError) as exc:
        raise ToolError(f"상대 에이전트 읽기 전용 검토 실패: {exc}") from exc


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
    """[기본 비활성화] 파일 수정 위임은 실제 격리·경로 제한 검증 전까지 비활성화되어 있다."""
    if not is_peer_edit_delegation_enabled():
        raise ToolError(
            "파일 수정 위임(delegate_peer_edit)은 기본 비활성화되어 있습니다. "
            "읽기 전용 검토(ask_peer_review) 또는 공유 보드 핸드오프를 사용하세요."
        )
    if not prompt.strip():
        raise ToolError("prompt는 비어 있을 수 없습니다.")
    if not working_dir.strip():
        raise ToolError("파일 수정 위임 시 working_dir(대상 저장소/디렉터리)을 반드시 지정해야 합니다.")
    cleaned_allowed_paths = [p.strip() for p in (allowed_paths or []) if p.strip()]
    if not cleaned_allowed_paths:
        raise ToolError("파일 수정 위임 시 allowed_paths를 1개 이상 명시해야 합니다.")
    try:
        ensure_depth_allowed()
        target_dir = resolve_working_dir(
            working_dir, WORKSPACE_ROOT, allow_private_paths=allow_private_paths
        )
        lock_result = store.lock_paths(
            owner_agent=DEFAULT_PEER,
            paths=cleaned_allowed_paths,
            reason=f"delegate_peer_edit from {AGENT_NAME}",
            task_id=task_id,
            ttl_minutes=max(10, min(int(timeout_seconds) // 60 + 5, 240)),
        )
        if not lock_result.get("acquired"):
            conflicts = lock_result.get("conflicts", [])
            raise ValueError(
                "요청한 allowed_paths가 기존 파일 잠금과 충돌합니다: "
                + ", ".join(
                    f"{c['locked_path']} (소유: {c['owner_agent']})"
                    for c in conflicts
                )
            )
        try:
            scope_lines = [
                f"구현 위임 요청입니다. 작업 디렉터리: {target_dir}",
                "요청된 범위 내에서만 파일을 수정하고, 수정한 파일과 검증 결과를 한국어로 요약하세요.",
                "허용된 수정 경로: " + ", ".join(cleaned_allowed_paths),
            ]
            if task_id is not None:
                scope_lines.append(f"연결된 협업 보드 태스크 ID: #{task_id}")
            full_prompt = "\n".join(scope_lines) + "\n\n" + prompt.strip()

            result = call_peer(
                peer_name=DEFAULT_PEER,
                prompt=full_prompt,
                working_dir=target_dir,
                read_only=False,
                session_id=session_id.strip() or None,
                use_worktree=use_worktree,
                timeout_seconds=timeout_seconds,
            )
        finally:
            store.unlock_paths(owner_agent=DEFAULT_PEER, paths=cleaned_allowed_paths)
        if record_to_hub:
            msg = store.post_message(
                from_agent=DEFAULT_PEER,
                to_agent=AGENT_NAME,
                kind="handoff",
                subject=f"[구현 위임 완료] {target_dir.name}",
                body=result["response"] or "(빈 응답)",
                task_id=task_id,
                refs=result.get("git_status_after", []),
                peer_session_id=result["session_id"],
            )
            result["hub_message_id"] = msg["id"]
        return result
    except (OSError, RuntimeError, ValueError) as exc:
        raise ToolError(f"상대 에이전트 파일 수정 위임 실패: {exc}") from exc


if __name__ == "__main__":
    hub_mcp.run(transport="stdio")
