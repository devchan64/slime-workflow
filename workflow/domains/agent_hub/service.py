"""Agent Hub commands shared by gateway clients."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .peer import (
    call_peer,
    ensure_depth_allowed,
    is_peer_edit_delegation_enabled,
    parse_delegation_depth_value,
    resolve_images,
    resolve_working_dir,
)
from .store import HubStore
from .message_contract import (
    ANTIGRAVITY_AGENT_ID, CODEX_AGENT_ID, CURRENT_AGENT_TARGET, DEFAULT_PEER_TARGET,
    HERMES_AGENT_ID, MESSAGE_TARGET_IDS, format_system_message, validate_message_body,
)

DEFAULT_AGENT_PEERS = {
    CODEX_AGENT_ID: ANTIGRAVITY_AGENT_ID,
    ANTIGRAVITY_AGENT_ID: CODEX_AGENT_ID,
    HERMES_AGENT_ID: None,
}


class HubService:
    def __init__(
        self,
        db_path,
        workspace_root,
        agent,
        *,
        delegation_depth: int = 0,
        allow_peer_edit: bool | None = None,
    ):
        if agent not in tuple(DEFAULT_AGENT_PEERS):
            raise ValueError("agent는 codex, antigravity 또는 hermes여야 합니다.")
        self.AGENT_NAME = agent
        self.DEFAULT_PEER = DEFAULT_AGENT_PEERS[agent]
        self.WORKSPACE_ROOT = Path(workspace_root).resolve()
        self.delegation_depth = parse_delegation_depth_value(
            delegation_depth, source_label="서비스"
        )
        self.allow_peer_edit = (
            is_peer_edit_delegation_enabled()
            if allow_peer_edit is None
            else bool(allow_peer_edit)
        )
        self.store = HubStore(Path(db_path), self.WORKSPACE_ROOT)

    def _resolve_target_agent(self, raw: str) -> str:
        """기본 상대가 없는 Hermes는 수신자를 생략할 수 없다. 전체 발송은 명시해야 한다."""
        cleaned = raw.strip().lower()
        if cleaned in ("", DEFAULT_PEER_TARGET):
            if self.DEFAULT_PEER is None:
                raise ValueError("Hermes는 수신자를 명시해야 합니다.")
            return self.DEFAULT_PEER
        if cleaned not in MESSAGE_TARGET_IDS:
            raise ValueError("지원하지 않는 수신자입니다.")
        return cleaned

    def hub_status(self, repo: str = "") -> dict[str, Any]:
        """공유 협업 보드 요약(활성 에이전트, 진행/대기 태스크, 미확인 메시지 수, 파일 잠금, 최근 노트)을 조회한다."""
        try:
            summary = self.store.status_summary(
                self.AGENT_NAME, repo=repo.strip() or None
            )
            summary["default_peer"] = self.DEFAULT_PEER
            summary["workspace_root"] = str(self.WORKSPACE_ROOT)
            summary["peer_edit_enabled"] = self.allow_peer_edit
            return summary
        except (OSError, ValueError) as exc:
            raise ValueError(f"보드 현황 조회 실패: {exc}") from exc

    def register_presence(
        self,
        working_dir: str,
        summary: str,
        branch: str = "",
        focus_paths: list[str] | None = None,
    ) -> dict[str, Any]:
        """현재 에이전트가 어느 디렉터리·브랜치·파일 영역에서 무엇을 작업 중인지 보드에 등록/갱신한다."""
        try:
            resolved_dir = resolve_working_dir(
                working_dir, self.WORKSPACE_ROOT, enforce_private_policy=False
            )
            return self.store.register_presence(
                agent_name=self.AGENT_NAME,
                working_dir=str(resolved_dir),
                summary=summary.strip(),
                branch=branch.strip(),
                focus_paths=focus_paths,
            )
        except (OSError, ValueError) as exc:
            raise ValueError(f"에이전트 상태 등록 실패: {exc}") from exc

    def create_task(
        self,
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
                self._resolve_target_agent(assignee) if assignee.strip() else ""
            )
            return self.store.create_task(
                created_by=self.AGENT_NAME,
                title=title,
                description=description,
                mode=mode,
                assignee=resolved_assignee,
                repo=repo,
                allowed_paths=allowed_paths,
                priority=priority,
            )
        except (OSError, ValueError) as exc:
            raise ValueError(f"태스크 생성 실패: {exc}") from exc

    def list_tasks(
        self,
        status: str = "",
        assignee: str = "",
        mode: str = "",
        repo: str = "",
        limit: int = 30,
    ) -> dict[str, Any]:
        """태스크 목록을 조건별로 조회한다. status: todo|in_progress|review|blocked|done|cancelled, mode: review|discuss|implement."""
        try:
            target_assignee = (
                self.AGENT_NAME
                if assignee.strip().lower() == CURRENT_AGENT_TARGET
                else (self._resolve_target_agent(assignee) if assignee.strip() else None)
            )
            tasks = self.store.list_tasks(
                status=status.strip() or None,
                assignee=target_assignee,
                mode=mode.strip() or None,
                repo=repo.strip() or None,
                limit=limit,
            )
            return {"tasks": tasks, "count": len(tasks)}
        except (OSError, ValueError) as exc:
            raise ValueError(f"태스크 목록 조회 실패: {exc}") from exc

    def get_task(self, task_id: int) -> dict[str, Any]:
        """특정 태스크의 상세 정보와 연결된 메시지·노트·활성 파일 잠금을 조회한다."""
        try:
            return self.store.get_task(task_id)
        except (OSError, ValueError) as exc:
            raise ValueError(f"태스크 조회 실패: {exc}") from exc

    def claim_task(self, task_id: int, note: str = "") -> dict[str, Any]:
        """태스크를 현재 에이전트 소유(in_progress)로 원자적 선점한다. 상대가 이미 진행 중이면 거부된다."""
        try:
            return self.store.claim_task(
                task_id, agent_name=self.AGENT_NAME, note=note
            )
        except (OSError, ValueError) as exc:
            raise ValueError(f"태스크 선점 실패: {exc}") from exc

    def update_task(
        self,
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
                self._resolve_target_agent(handoff_to) if handoff_to.strip() else None
            )
            return self.store.update_task(
                task_id,
                agent_name=self.AGENT_NAME,
                status=status.strip() or None,
                result_summary=result_summary if result_summary != "" else None,
                handoff_to=resolved_handoff,
                changed_files=changed_files,
                verification=verification if verification != "" else None,
            )
        except (OSError, ValueError) as exc:
            raise ValueError(f"태스크 갱신 실패: {exc}") from exc

    def post_message(
        self,
        body: str,
        to_agent: str = "peer",
        kind: str = "info",
        subject: str = "",
        task_id: int | None = None,
        refs: list[str] | None = None,
        request_id: str = "",
    ) -> dict[str, Any]:
        """상대 에이전트(또는 'all')에게 핸드오프·검토 요청·질문·결과 메시지를 보낸다. kind: handoff|review_request|review_result|question|info."""
        try:
            validate_message_body(body)
            target = self._resolve_target_agent(to_agent)
            return self.store.post_message(
                from_agent=self.AGENT_NAME,
                to_agent=target,
                body=body,
                kind=kind,
                subject=subject,
                task_id=task_id,
                refs=refs,
                request_id=request_id,
            )
        except (OSError, ValueError) as exc:
            raise ValueError(f"메시지 전송 실패: {exc}") from exc

    def read_messages(
        self,
        only_unread: bool = True,
        include_sent: bool = False,
        task_id: int | None = None,
        limit: int = 20,
    ) -> dict[str, Any]:
        """현재 에이전트가 받은 메시지/핸드오프를 조회한다. 읽음 처리는 확인 후 ack_messages를 호출한다."""
        try:
            messages = self.store.read_messages(
                agent_name=self.AGENT_NAME,
                only_unread=only_unread,
                include_sent=include_sent,
                task_id=task_id,
                limit=limit,
            )
            return {
                "agent": self.AGENT_NAME,
                "messages": messages,
                "count": len(messages),
            }
        except (OSError, ValueError) as exc:
            raise ValueError(f"메시지 조회 실패: {exc}") from exc

    def ack_messages(self, message_ids: list[int]) -> dict[str, Any]:
        """확인 완료한 메시지 ID 목록을 읽음 처리한다."""
        try:
            return self.store.ack_messages(message_ids, agent_name=self.AGENT_NAME)
        except (OSError, ValueError) as exc:
            raise ValueError(f"메시지 읽음 처리 실패: {exc}") from exc

    def save_note(
        self,
        key: str,
        title: str,
        content: str,
        tags: list[str] | None = None,
        task_id: int | None = None,
    ) -> dict[str, Any]:
        """두 에이전트가 공유할 설계 결정(ADR), API 계약, 검증 결과를 키별로 저장/갱신한다."""
        try:
            return self.store.save_note(
                key=key,
                title=title,
                content=content,
                updated_by=self.AGENT_NAME,
                tags=tags,
                task_id=task_id,
            )
        except (OSError, ValueError) as exc:
            raise ValueError(f"노트 저장 실패: {exc}") from exc

    def list_notes(
        self, query: str = "", tag: str = "", limit: int = 30
    ) -> dict[str, Any]:
        """공유 노트를 검색어·태그로 조회한다."""
        try:
            notes = self.store.list_notes(
                query=query.strip() or None,
                tag=tag.strip() or None,
                limit=limit,
            )
            return {"notes": notes, "count": len(notes)}
        except (OSError, ValueError) as exc:
            raise ValueError(f"노트 목록 조회 실패: {exc}") from exc

    def get_note(self, key: str) -> dict[str, Any]:
        """특정 키의 공유 노트 전체 본문을 읽는다."""
        try:
            return self.store.get_note(key)
        except (OSError, ValueError) as exc:
            raise ValueError(f"노트 조회 실패: {exc}") from exc

    def lock_paths(
        self,
        paths: list[str],
        reason: str,
        task_id: int | None = None,
        ttl_minutes: int = 30,
    ) -> dict[str, Any]:
        """파일 또는 디렉터리 경로에 소프트 잠금을 건다. 상대 에이전트와 겹치는 경로가 있으면 acquired=False와 충돌 정보를 반환한다."""
        try:
            return self.store.lock_paths(
                owner_agent=self.AGENT_NAME,
                paths=paths,
                reason=reason,
                task_id=task_id,
                ttl_minutes=ttl_minutes,
            )
        except (OSError, ValueError) as exc:
            raise ValueError(f"경로 잠금 실패: {exc}") from exc

    def unlock_paths(
        self, paths: list[str] | None = None, task_id: int | None = None
    ) -> dict[str, Any]:
        """현재 에이전트가 보유한 경로 잠금을 해제한다. paths와 task_id를 모두 생략하면 내 모든 잠금을 해제한다."""
        try:
            return self.store.unlock_paths(
                owner_agent=self.AGENT_NAME, paths=paths, task_id=task_id
            )
        except (OSError, ValueError) as exc:
            raise ValueError(f"경로 잠금 해제 실패: {exc}") from exc

    def list_locks(self, include_expired: bool = False) -> dict[str, Any]:
        """현재 활성화된 파일/디렉터리 잠금 목록을 조회한다."""
        try:
            locks = self.store.list_locks(include_expired=include_expired)
            return {"locks": locks, "count": len(locks)}
        except (OSError, ValueError) as exc:
            raise ValueError(f"잠금 목록 조회 실패: {exc}") from exc

    def send_app_message(self, session_id: str, request_id: str, message: str) -> dict:
        from .app_chat import app_turn
        ensure_depth_allowed(self.delegation_depth)
        return app_turn(self.WORKSPACE_ROOT, session_id, request_id, message)

    def read_app_reply(self, session_id: str, request_id: str) -> dict:
        from .app_chat import app_turn
        return app_turn(self.WORKSPACE_ROOT, session_id, request_id)

    def send_app_message_to_codex(self, session_id: str, request_id: str, message: str, thread_id: str) -> dict:
        """완료 회신 알림을 등록하고 앱 메시지를 한 번 보낸다."""
        if self.AGENT_NAME != CODEX_AGENT_ID:
            raise ValueError('Codex만 앱 회신 알림을 등록할 수 있습니다.')
        ensure_depth_allowed(self.delegation_depth)
        from contextlib import closing
        from .codex_delivery import connect, register_app
        from .app_chat import app_turn
        if not message.strip():
            raise ValueError('후속 메시지가 필요합니다.')
        path = self.store.db_path.parent.parent / 'agent-hub-delivery/state.sqlite'
        with closing(connect(path)) as state:
            register_app(state, session_id, request_id, thread_id)
            result = app_turn(self.WORKSPACE_ROOT, session_id, request_id, message + '\n\n최종 결과를 회신할 때 첫 줄을 정확히 [최종 결과]로 시작하세요. 진행 안내에는 이 표식을 쓰지 마세요.')
            state.execute("UPDATE app_bindings SET send_status='sent' WHERE request_id=?", (request_id,))
        return {**result, 'notification': 'registered'}

    def app_codex_delivery_status(self, request_id: str) -> dict:
        if self.AGENT_NAME != CODEX_AGENT_ID:
            raise ValueError('Codex만 앱 전달 상태를 조회할 수 있습니다.')
        from contextlib import closing
        from .codex_delivery import connect
        path = self.store.db_path.parent.parent / 'agent-hub-delivery/state.sqlite'
        with closing(connect(path)) as state:
            binding = state.execute('SELECT session_id,thread_id,send_status FROM app_bindings WHERE request_id=?', (request_id,)).fetchone()
            delivery = state.execute('SELECT status,step_index,detail FROM app_deliveries WHERE request_id=?', (request_id,)).fetchone()
        return {'request_id':request_id, 'binding':dict(zip(('session_id','thread_id','send_status'),binding)) if binding else None,
                'delivery':dict(zip(('status','step_index','detail'),delivery)) if delivery else None}

    def register_codex_delivery(self, request_id: int, thread_id: str) -> dict:
        """Codex가 직접 요청한 보드 메시지를 지정한 세션에 연결한다."""
        if self.AGENT_NAME != CODEX_AGENT_ID:
            raise ValueError('Codex만 세션 전달을 등록할 수 있습니다.')
        from .codex_delivery import connect, register
        from contextlib import closing
        import sqlite3
        state_path = self.store.db_path.parent.parent / 'agent-hub-delivery/state.sqlite'
        with closing(connect(state_path)) as state, closing(sqlite3.connect(f'{self.store.db_path.resolve().as_uri()}?mode=ro', uri=True)) as board:
            register(state, board, request_id, thread_id)
        return {'request_id': request_id, 'thread_id': thread_id, 'registered': True}

    def codex_delivery_status(self, request_id: int) -> dict:
        if self.AGENT_NAME != CODEX_AGENT_ID:
            raise ValueError('Codex만 전달 상태를 조회할 수 있습니다.')
        from .codex_delivery import connect
        from contextlib import closing
        state_path = self.store.db_path.parent.parent / 'agent-hub-delivery/state.sqlite'
        with closing(connect(state_path)) as state:
            binding = state.execute('SELECT thread_id FROM bindings WHERE request_id=?', (request_id,)).fetchone()
            delivery = state.execute('SELECT message_id,status,detail FROM deliveries WHERE request_id=?', (request_id,)).fetchone()
        return {'request_id': request_id, 'thread_id': binding[0] if binding else None,
                'delivery': dict(zip(('message_id','status','detail'), delivery)) if delivery else None}

    def list_app_chats(self, query: str = "") -> dict:
        from .app_chat import list_app_chats
        return list_app_chats(self.WORKSPACE_ROOT, query)

    def create_app_chat(self, message: str, title: str) -> dict:
        from .app_chat import create_app_chat
        ensure_depth_allowed(self.delegation_depth)
        return create_app_chat(self.WORKSPACE_ROOT, message, title)

    def chat_with_peer(
        self,
        message: str,
        working_dir: str = "",
        session_id: str = "",
        timeout_seconds: int = 300,
        allow_private_paths: list[str] | None = None,
    ) -> dict[str, Any]:
        """상대 CLI에 읽기 전용으로 질문하고 답변을 받는다. session_id를 지정하면 해당 CLI 대화를 이어간다. 열린 앱 채팅으로 배달되지는 않는다."""
        if not message.strip():
            raise ValueError("message는 비어 있을 수 없습니다.")
        try:
            ensure_depth_allowed(self.delegation_depth)
            if self.DEFAULT_PEER is None:
                raise ValueError("Hermes는 직접 CLI 피어를 호출할 수 없습니다. 보드 메시지를 사용하세요.")
            target_dir = resolve_working_dir(
                working_dir,
                self.WORKSPACE_ROOT,
                allow_private_paths=allow_private_paths,
            )
            question = self.store.post_message(
                from_agent=self.AGENT_NAME,
                to_agent=self.DEFAULT_PEER,
                kind="question",
                subject="[CLI 대화 질문]",
                body=format_system_message(
                    self.AGENT_NAME,
                    self.DEFAULT_PEER,
                    message,
                    session=session_id.strip(),
                ),
                peer_session_id=session_id.strip(),
            )
            try:
                result = call_peer(
                    peer_name=self.DEFAULT_PEER,
                    prompt=(
                        "읽기 전용 질의응답 요청입니다. 파일·설정 변경과 셸 명령 실행을 하지 말고, "
                        "지정된 작업 디렉터리 내 파일 읽기만 사용해 답하세요.\n\n"
                        + message.strip()
                    ),
                    working_dir=target_dir,
                    read_only=True,
                    session_id=session_id.strip() or None,
                    timeout_seconds=timeout_seconds,
                    delegation_depth=self.delegation_depth,
                )
            except (OSError, RuntimeError, ValueError) as exc:
                raise ValueError(
                    f"상대 호출 실패 (보드 질문 ID: {question['id']}): {exc}"
                ) from exc
            if not result.get("session_id") or not result.get("response", "").strip():
                raise ValueError(
                    f"상대 응답 또는 세션 ID가 비어 있습니다 (보드 질문 ID: {question['id']})."
                )
            if session_id.strip() and result["session_id"] != session_id.strip():
                raise ValueError(
                    f"상대가 다른 세션 ID를 반환했습니다 (보드 질문 ID: {question['id']})."
                )
            answer = self.store.post_message(
                from_agent=self.DEFAULT_PEER,
                to_agent=self.AGENT_NAME,
                kind="info",
                subject=f"[CLI 대화 답변] 질문 #{question['id']}",
                body=format_system_message(self.DEFAULT_PEER, self.AGENT_NAME, result["response"], related=f"message:{question['id']}", session=result["session_id"], reply=True),
                refs=[f"message:{question['id']}"],
                peer_session_id=result["session_id"],
            )
            result.update(
                question_message_id=question["id"], answer_message_id=answer["id"]
            )
            return result
        except (OSError, RuntimeError, ValueError) as exc:
            raise ValueError(f"상대 대화 실패: {exc}") from exc

    def ask_peer_review(
        self,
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
        if not prompt.strip():
            raise ValueError("prompt는 비어 있을 수 없습니다.")
        try:
            ensure_depth_allowed(self.delegation_depth)
            if self.DEFAULT_PEER is None:
                raise ValueError("Hermes는 직접 CLI 피어를 호출할 수 없습니다. 보드 메시지를 사용하세요.")
            target_dir = resolve_working_dir(
                working_dir,
                self.WORKSPACE_ROOT,
                allow_private_paths=allow_private_paths,
            )
            resolved_imgs = resolve_images(
                images,
                self.WORKSPACE_ROOT,
                allow_private_paths=allow_private_paths,
            )
            guarded_prompt = (
                "읽기 전용 검토/토론 요청입니다. 파일 수정, 설정 변경, 셸 명령 실행, 외부 전송을 하지 말고 "
                "지정 작업 디렉터리 내 파일 읽기만 사용해 근거와 파일 경로·줄 번호, 불확실성을 밝혀 한국어로 간결하게 답하세요.\n\n"
                + prompt.strip()
            )
            result = call_peer(
                peer_name=self.DEFAULT_PEER,
                prompt=guarded_prompt,
                working_dir=target_dir,
                read_only=True,
                session_id=session_id.strip() or None,
                images=resolved_imgs,
                timeout_seconds=timeout_seconds,
                delegation_depth=self.delegation_depth,
            )
            if record_to_hub:
                msg = self.store.post_message(
                    from_agent=self.DEFAULT_PEER,
                    to_agent=self.AGENT_NAME,
                    kind="review_result",
                    subject=f"[즉시 검토 응답] {target_dir.name}",
                    body=format_system_message(self.DEFAULT_PEER, self.AGENT_NAME, result["response"] or "(빈 응답)", session=result["session_id"]),
                    task_id=task_id,
                    peer_session_id=result["session_id"],
                )
                result["hub_message_id"] = msg["id"]
            return result
        except (OSError, RuntimeError, ValueError) as exc:
            raise ValueError(f"상대 에이전트 읽기 전용 검토 실패: {exc}") from exc

    def delegate_peer_edit(
        self,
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
        if not self.allow_peer_edit:
            raise ValueError(
                "파일 수정 위임(delegate_peer_edit)은 기본 비활성화되어 있습니다. "
                "읽기 전용 검토(ask_peer_review) 또는 공유 보드 핸드오프를 사용하세요."
            )
        if not prompt.strip():
            raise ValueError("prompt는 비어 있을 수 없습니다.")
        if not working_dir.strip():
            raise ValueError(
                "파일 수정 위임 시 working_dir(대상 저장소/디렉터리)을 반드시 지정해야 합니다."
            )
        cleaned_allowed_paths = [p.strip() for p in (allowed_paths or []) if p.strip()]
        if not cleaned_allowed_paths:
            raise ValueError(
                "파일 수정 위임 시 allowed_paths를 1개 이상 명시해야 합니다."
            )
        try:
            ensure_depth_allowed(self.delegation_depth)
            if self.DEFAULT_PEER is None:
                raise ValueError("Hermes는 직접 CLI 피어를 호출할 수 없습니다. 보드 메시지를 사용하세요.")
            target_dir = resolve_working_dir(
                working_dir,
                self.WORKSPACE_ROOT,
                allow_private_paths=allow_private_paths,
            )
            lock_result = self.store.lock_paths(
                owner_agent=self.DEFAULT_PEER,
                paths=cleaned_allowed_paths,
                reason=f"delegate_peer_edit from {self.AGENT_NAME}",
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
                    peer_name=self.DEFAULT_PEER,
                    prompt=full_prompt,
                    working_dir=target_dir,
                    read_only=False,
                    session_id=session_id.strip() or None,
                    use_worktree=use_worktree,
                    timeout_seconds=timeout_seconds,
                    delegation_depth=self.delegation_depth,
                )
            finally:
                self.store.unlock_paths(
                    owner_agent=self.DEFAULT_PEER, paths=cleaned_allowed_paths
                )
            if record_to_hub:
                msg = self.store.post_message(
                    from_agent=self.DEFAULT_PEER,
                    to_agent=self.AGENT_NAME,
                    kind="handoff",
                    subject=f"[구현 위임 완료] {target_dir.name}",
                    body=format_system_message(self.DEFAULT_PEER, self.AGENT_NAME, result["response"] or "(빈 응답)", session=result["session_id"]),
                    task_id=task_id,
                    refs=result.get("git_status_after", []),
                    peer_session_id=result["session_id"],
                )
                result["hub_message_id"] = msg["id"]
            return result
        except (OSError, RuntimeError, ValueError) as exc:
            raise ValueError(f"상대 에이전트 파일 수정 위임 실패: {exc}") from exc


HUB_COMMANDS = tuple(name for name in vars(HubService) if not name.startswith("_"))


def execute_hub_command(
    command,
    payload,
    db_path,
    workspace_root,
    *,
    delegation_depth: int = 0,
    allow_peer_edit: bool | None = None,
):
    import inspect
    import types
    import typing

    if command not in HUB_COMMANDS or not isinstance(payload, dict):
        raise ValueError("지원하지 않는 Agent Hub 명령입니다.")
    args = dict(payload)
    agent = args.pop("agent", None)
    if not isinstance(agent, str):
        raise ValueError("agent를 지정하세요.")
    service = HubService(
        db_path,
        workspace_root,
        agent,
        delegation_depth=delegation_depth,
        allow_peer_edit=allow_peer_edit,
    )
    method = getattr(service, command)
    try:
        inspect.signature(method).bind(**args)

        def matches(value, expected):
            origin = typing.get_origin(expected)
            if origin in (types.UnionType, typing.Union):
                return any(matches(value, choice) for choice in typing.get_args(expected))
            if origin is list:
                return isinstance(value, list) and all(
                    matches(item, typing.get_args(expected)[0]) for item in value
                )
            if expected is int:
                return type(value) is int
            if expected is bool:
                return type(value) is bool
            return isinstance(value, expected)

        hints = typing.get_type_hints(method)
        for key, value in args.items():
            if key in hints and not matches(value, hints[key]):
                raise ValueError(f"Agent Hub 입력 형식 오류: {key}")
        return method(**args)
    except TypeError as exc:
        raise ValueError(f"Agent Hub 입력 오류: {exc}") from exc
