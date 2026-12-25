"""Agent Hub 권한 경계·샌드박스·비공개 경로·태스크 소유권·재귀 차단 계약 테스트."""
from __future__ import annotations

import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from workflow.common.management_gateway import execute_management_command
from workflow.domains.agent_hub import peer as agent_hub_peer
from workflow.domains.agent_hub.service import execute_hub_command
from workflow.domains.agent_hub.store import HubStore, normalize_lock_path


def _load_official_mcp_server_module():
    """설치된 mcp SDK 패키지 이름 충돌을 피해 공식 MCP 스크립트를 직접 로드한다."""
    script_path = Path(__file__).resolve().parents[2] / "mcp" / "agent_hub_server.py"
    spec = importlib.util.spec_from_file_location("agent_hub_mcp_server_under_test", script_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _RecordingGatewayHandler:
    """게이트웨이 HTTP 응답과 헤더를 메모리에 기록하는 테스트 더블."""

    def __init__(self, headers: dict[str, str] | None = None) -> None:
        self.headers = headers or {}
        self.status_code: int | None = None
        self.response_headers: dict[str, str] = {}
        self.wfile = io.BytesIO()

    def send_response(self, status_code: int) -> None:
        self.status_code = status_code

    def send_header(self, name: str, value: str) -> None:
        self.response_headers[name] = value

    def end_headers(self) -> None:
        return None


class AgentHubPermissionTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.outside_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.outside_dir.cleanup)

        self.workspace_root = Path(self.temp_dir.name) / "ws_slime"
        self.public_repo_dir = self.workspace_root / "slime-workflow"
        self.private_repo_dir = self.workspace_root / "slime-server-private"
        self.private_docs_dir = self.private_repo_dir / "docs"
        self.archive_prep_dir = self.workspace_root / "backend-archive-prep"
        self.private_backend_dir = self.workspace_root / "slime-backend"

        for directory in (
            self.public_repo_dir,
            self.private_docs_dir,
            self.archive_prep_dir,
            self.workspace_root / "server-private-archive-prep",
            self.workspace_root / ".private",
            self.private_backend_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)

        self.public_image_path = self.public_repo_dir / "public.png"
        self.public_image_path.write_bytes(b"png")
        self.private_image_path = self.private_docs_dir / "secret.png"
        self.private_image_path.write_bytes(b"secret")
        self.outside_image_path = Path(self.outside_dir.name) / "outside.png"
        self.outside_image_path.write_bytes(b"outside")

        # 심볼릭 링크를 통한 우회 시도를 검증하기 위한 링크들
        self.symlink_to_outside_dir = self.public_repo_dir / "link_outside_dir"
        self.symlink_to_outside_dir.symlink_to(self.outside_dir.name)
        self.symlink_to_private_dir = self.public_repo_dir / "link_private_dir"
        self.symlink_to_private_dir.symlink_to(self.private_docs_dir)
        self.symlink_to_private_image = self.public_repo_dir / "link_secret.png"
        self.symlink_to_private_image.symlink_to(self.private_image_path)
        self.symlink_to_outside_image = self.public_repo_dir / "link_outside.png"
        self.symlink_to_outside_image.symlink_to(self.outside_image_path)

        self.db_path = self.workspace_root / "runs.sqlite3"
        agent_hub_peer._ANTIGRAVITY_SANDBOX_SUPPORT_CACHE.clear()

    def test_private_paths_and_symlinks_are_blocked_by_default(self) -> None:
        # 공개 디렉터리와 이미지는 허용된다.
        self.assertEqual(
            agent_hub_peer.resolve_working_dir("slime-workflow", self.workspace_root),
            self.public_repo_dir.resolve(),
        )
        self.assertEqual(
            agent_hub_peer.resolve_images(
                ["slime-workflow/public.png"], self.workspace_root
            ),
            [str(self.public_image_path.resolve())],
        )

        # 비공개 루트 직접 지정 및 심볼릭 링크 우회 모두 차단된다.
        for blocked_dir in (
            "slime-server-private",
            "slime-server-private/docs",
            "slime-backend",
            "backend-archive-prep",
            "server-private-archive-prep",
            ".private",
            "slime-workflow/link_private_dir",
            "slime-workflow/link_outside_dir",
            str(self.outside_dir.name),
        ):
            with self.subTest(blocked_dir=blocked_dir):
                with self.assertRaises(ValueError):
                    agent_hub_peer.resolve_working_dir(blocked_dir, self.workspace_root)

        for blocked_image in (
            str(self.outside_image_path),
            str(self.private_image_path),
            "slime-workflow/link_secret.png",
            "slime-workflow/link_outside.png",
        ):
            with self.subTest(blocked_image=blocked_image):
                with self.assertRaises(ValueError):
                    agent_hub_peer.resolve_images([blocked_image], self.workspace_root)

        # 사용자가 명시적으로 허용한 비공개 하위 경로만 예외로 통과한다.
        self.assertEqual(
            agent_hub_peer.resolve_working_dir(
                "slime-server-private/docs",
                self.workspace_root,
                allow_private_paths=["slime-server-private/docs"],
            ),
            self.private_docs_dir.resolve(),
        )
        self.assertEqual(
            agent_hub_peer.resolve_images(
                ["slime-workflow/link_secret.png"],
                self.workspace_root,
                allow_private_paths=["slime-server-private/docs"],
            ),
            [str(self.private_image_path.resolve())],
        )
        # 워크스페이스 전체('.')나 비공개 루트 바깥을 allow_private_paths로 넘기는 우회는 거부한다.
        with self.assertRaises(ValueError):
            agent_hub_peer.resolve_working_dir(
                "slime-server-private/docs",
                self.workspace_root,
                allow_private_paths=["."],
            )
        # 다른 비공개 경로는 여전히 차단된다.
        with self.assertRaises(ValueError):
            agent_hub_peer.resolve_working_dir(
                "backend-archive-prep",
                self.workspace_root,
                allow_private_paths=["slime-server-private/docs"],
            )

    def test_register_presence_allows_local_private_repo_but_blocks_workspace_escape(
        self,
    ) -> None:
        presence = execute_hub_command(
            "register_presence",
            {
                "agent": "codex",
                "working_dir": "slime-server-private",
                "summary": "로컬 작업 위치 기록",
            },
            self.db_path,
            self.workspace_root,
        )
        self.assertEqual(presence["working_dir"], str(self.private_repo_dir.resolve()))
        with self.assertRaises(ValueError):
            execute_hub_command(
                "register_presence",
                {
                    "agent": "codex",
                    "working_dir": str(self.outside_dir.name),
                    "summary": "외부 이탈",
                },
                self.db_path,
                self.workspace_root,
            )
        with self.assertRaises(ValueError):
            normalize_lock_path(str(self.outside_image_path), self.workspace_root)
        with self.assertRaises(ValueError):
            normalize_lock_path("slime-workflow/link_outside.png", self.workspace_root)

    def test_antigravity_read_only_requires_sandbox_and_surfaces_denied_actions(
        self,
    ) -> None:
        fake_cli = self.public_repo_dir / "fake_antigravity"
        fake_cli.write_text("#!/bin/sh\n", encoding="utf-8")

        # --sandbox 미지원 CLI면 읽기 전용 격리를 보장할 수 없으므로 즉시 실패한다.
        help_without_sandbox = SimpleNamespace(
            returncode=0, stdout="Usage: antigravity --mode\n", stderr=""
        )
        with patch.dict(
            os.environ, {"AGENT_HUB_ANTIGRAVITY_CLI": str(fake_cli)}, clear=False
        ), patch("subprocess.run", return_value=help_without_sandbox):
            with self.assertRaises(RuntimeError) as ctx:
                agent_hub_peer.run_antigravity_peer(
                    prompt="검토",
                    working_dir=self.public_repo_dir,
                    read_only=True,
                )
        self.assertIn("--sandbox", str(ctx.exception))

        # --sandbox 지원 CLI는 --mode plan --sandbox로 실행되고, 자식 env에 깊이가 증가하며 호출자 정체성이 제거된다.
        agent_hub_peer._ANTIGRAVITY_SANDBOX_SUPPORT_CACHE.clear()
        help_with_sandbox = SimpleNamespace(
            returncode=0, stdout="Usage: antigravity --mode --sandbox\n", stderr=""
        )
        ok_response = SimpleNamespace(
            returncode=0,
            stdout=json.dumps(
                {
                    "conversation_id": "conv-123",
                    "status": "SUCCESS",
                    "response": "검토 완료",
                }
            ),
            stderr="",
        )
        recorded_calls: list[tuple[list[str], dict[str, str] | None]] = []

        def fake_subprocess_run(cmd, **kwargs):
            recorded_calls.append((list(cmd), kwargs.get("env")))
            if "--help" in cmd:
                return help_with_sandbox
            return ok_response

        with patch.dict(
            os.environ,
            {
                "AGENT_HUB_ANTIGRAVITY_CLI": str(fake_cli),
                "AGENT_HUB_AGENT": "codex",
                "AGENT_HUB_PEER": "antigravity",
                "AGENT_HUB_DEPTH": "0",
            },
            clear=False,
        ), patch("subprocess.run", side_effect=fake_subprocess_run):
            result = agent_hub_peer.run_antigravity_peer(
                prompt="검토",
                working_dir=self.public_repo_dir,
                read_only=True,
            )

        self.assertEqual(result["mode"], "plan+sandbox")
        self.assertTrue(result["sandbox_enforced"])
        exec_cmd, exec_env = recorded_calls[-1]
        self.assertIn("--sandbox", exec_cmd)
        self.assertIn("plan", exec_cmd)
        self.assertIn("--project", exec_cmd)
        self.assertEqual(exec_cmd[exec_cmd.index("--project") + 1], "ws_slime")
        self.assertIsNotNone(exec_env)
        self.assertEqual(exec_env["AGENT_HUB_DEPTH"], "1")
        self.assertNotIn("AGENT_HUB_AGENT", exec_env)
        self.assertNotIn("AGENT_HUB_PEER", exec_env)

        # 기존 세션을 이어갈 때는 --conversation을 전달하고 --project는 중복 지정하지 않는다.
        with patch.dict(
            os.environ, {"AGENT_HUB_ANTIGRAVITY_CLI": str(fake_cli)}, clear=False
        ), patch("subprocess.run", side_effect=fake_subprocess_run):
            agent_hub_peer.run_antigravity_peer(
                prompt="후속 검토",
                working_dir=self.public_repo_dir,
                read_only=True,
                session_id="conv-123",
            )
        resume_cmd, _ = recorded_calls[-1]
        self.assertIn("--conversation", resume_cmd)
        self.assertNotIn("--project", resume_cmd)

        # 헤드리스 권한 거부로 빈 응답이 오면 성공으로 간주하지 않고 거부된 작업 목록과 함께 실패한다.
        denied_response = SimpleNamespace(
            returncode=0,
            stdout=json.dumps(
                {
                    "conversation_id": "conv-denied",
                    "status": "SUCCESS",
                    "response": "",
                    "denied_actions": [{"action": "run_command", "display_name": "Shell"}],
                }
            ),
            stderr="",
        )
        with patch.dict(
            os.environ, {"AGENT_HUB_ANTIGRAVITY_CLI": str(fake_cli)}, clear=False
        ), patch("subprocess.run", return_value=denied_response):
            with self.assertRaises(RuntimeError) as denied_ctx:
                agent_hub_peer.run_antigravity_peer(
                    prompt="검토",
                    working_dir=self.public_repo_dir,
                    read_only=True,
                )
        self.assertIn("run_command", str(denied_ctx.exception))

    def test_delegate_peer_edit_is_disabled_by_default_and_blocked_at_gateway(
        self,
    ) -> None:
        # 서비스 기본값: 비활성화
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("AGENT_HUB_ENABLE_PEER_EDIT", None)
            with self.assertRaises(ValueError) as service_ctx:
                execute_hub_command(
                    "delegate_peer_edit",
                    {
                        "agent": "codex",
                        "prompt": "파일 수정",
                        "working_dir": "slime-workflow",
                        "allowed_paths": ["slime-workflow/README.md"],
                    },
                    self.db_path,
                    self.workspace_root,
                )
        self.assertIn("비활성화", str(service_ctx.exception))

        # 게이트웨이(GUI/HTTP): 환경변수로 opt-in해도 무조건 차단한다.
        handler = _RecordingGatewayHandler()
        with patch.dict(
            os.environ, {"AGENT_HUB_ENABLE_PEER_EDIT": "1"}, clear=False
        ):
            with self.assertRaises(ValueError) as gateway_ctx:
                execute_management_command(
                    "agent-hub",
                    "agent-hub-delegate-peer-edit",
                    {
                        "agent": "codex",
                        "prompt": "파일 수정",
                        "working_dir": "slime-workflow",
                        "allowed_paths": ["slime-workflow/README.md"],
                    },
                    gateway_request_handler=handler,
                )
        self.assertIn("게이트웨이", str(gateway_ctx.exception))

        # 추후 명시적 opt-in 시에도 allowed_paths 필수 및 실행 중 잠금·자동 해제가 동작한다.
        with self.assertRaises(ValueError):
            execute_hub_command(
                "delegate_peer_edit",
                {
                    "agent": "codex",
                    "prompt": "파일 수정",
                    "working_dir": "slime-workflow",
                },
                self.db_path,
                self.workspace_root,
                allow_peer_edit=True,
            )

        observed_locks_during_call: list[list[dict]] = []

        def fake_call_peer(**kwargs):
            store = HubStore(self.db_path, self.workspace_root)
            observed_locks_during_call.append(store.list_locks())
            return {
                "peer": "antigravity",
                "mode": "accept-edits",
                "session_id": "sess-edit-1",
                "response": "수정 완료",
                "working_dir": str(self.public_repo_dir),
                "git_status_after": ["M slime-workflow/README.md"],
            }

        with patch(
            "workflow.domains.agent_hub.service.call_peer", side_effect=fake_call_peer
        ):
            edit_result = execute_hub_command(
                "delegate_peer_edit",
                {
                    "agent": "codex",
                    "prompt": "파일 수정",
                    "working_dir": "slime-workflow",
                    "allowed_paths": ["slime-workflow/README.md"],
                },
                self.db_path,
                self.workspace_root,
                allow_peer_edit=True,
            )
        self.assertEqual(edit_result["session_id"], "sess-edit-1")
        self.assertEqual(len(observed_locks_during_call[0]), 1)
        self.assertEqual(
            observed_locks_during_call[0][0]["path"], "slime-workflow/README.md"
        )
        # 호출 종료 후 잠금은 자동 해제된다.
        self.assertEqual(HubStore(self.db_path, self.workspace_root).list_locks(), [])

    def test_update_task_ownership_and_lifecycle_transitions(self) -> None:
        store = HubStore(self.db_path, self.workspace_root)
        task = store.create_task(
            created_by="codex",
            title="권한 정리",
            description="태스크 소유권 검증",
            mode="implement",
            assignee="codex",
        )
        task_id = task["id"]

        # 선점 전(todo, 미선점)에는 상대도 갱신 가능
        store.update_task(task_id, agent_name="antigravity", result_summary="사전 메모")

        # codex 선점 후에는 antigravity가 임의로 수정·완료·취소할 수 없다.
        claimed = store.claim_task(task_id, agent_name="codex")
        self.assertEqual(claimed["claimed_by"], "codex")
        for forbidden_kwargs in (
            {"status": "done"},
            {"status": "cancelled"},
            {"result_summary": "무단 수정"},
        ):
            with self.subTest(forbidden_kwargs=forbidden_kwargs):
                with self.assertRaises(ValueError):
                    store.update_task(
                        task_id, agent_name="antigravity", **forbidden_kwargs
                    )

        # 소유자 codex가 review로 핸드오프하면 선점이 해제되고 antigravity가 완료 처리할 수 있다.
        handoff = store.update_task(
            task_id,
            agent_name="codex",
            status="review",
            handoff_to="antigravity",
            result_summary="구현 완료",
        )
        self.assertEqual(handoff["task"]["claimed_by"], "")
        self.assertEqual(handoff["task"]["assignee"], "antigravity")

        done_result = store.update_task(
            task_id,
            agent_name="antigravity",
            status="done",
            verification="테스트 통과",
        )
        self.assertEqual(done_result["task"]["status"], "done")

        # 완료된 태스크는 명시적 재오픈(status='todo') 없이 수정할 수 없다.
        with self.assertRaises(ValueError):
            store.update_task(
                task_id, agent_name="codex", result_summary="완료 후 임의 덮어쓰기"
            )
        with self.assertRaises(ValueError):
            store.update_task(task_id, agent_name="codex", status="review")

        reopened = store.update_task(
            task_id,
            agent_name="codex",
            status="todo",
            result_summary="후속 이슈로 재오픈",
        )
        self.assertEqual(reopened["task"]["status"], "todo")
        self.assertEqual(reopened["task"]["claimed_by"], "")

    def test_recursion_depth_propagates_through_mcp_and_gateway(self) -> None:
        official_mcp_server = _load_official_mcp_server_module()

        # MCP 어댑터는 AGENT_HUB_DEPTH=1이면 게이트웨이 호출 전에 즉시 피어 호출을 차단한다.
        with patch.dict(os.environ, {"AGENT_HUB_DEPTH": "1"}, clear=False):
            with self.assertRaises(official_mcp_server.ToolError):
                official_mcp_server.ask_peer_review(prompt="재귀 호출")
            with self.assertRaises(official_mcp_server.ToolError):
                official_mcp_server.chat_with_peer(message="재귀 대화")

        # MCP 어댑터는 게이트웨이 요청 헤더에 X-Agent-Hub-Depth를 포함한다.
        captured_requests = []

        class _FakeResponse(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        class _FakeOpener:
            def open(self, request, timeout=None):
                captured_requests.append(request)
                return _FakeResponse(b'{"count": 0}')

        with patch.dict(
            os.environ,
            {"AGENT_HUB_AGENT": "codex", "AGENT_HUB_DEPTH": "1"},
            clear=False,
        ), patch("urllib.request.build_opener", return_value=_FakeOpener()):
            official_mcp_server.hub_status()

        self.assertEqual(len(captured_requests), 1)
        self.assertEqual(captured_requests[0].get_header("X-agent-hub-depth"), "1")

        # 게이트웨이 서버 프로세스의 환경변수 깊이가 0이어도 X-Agent-Hub-Depth: 1 헤더로 피어 호출을 차단한다.
        with patch.dict(os.environ, {"AGENT_HUB_DEPTH": "0"}, clear=False):
            with self.assertRaises(ValueError) as depth_ctx:
                execute_hub_command(
                    "ask_peer_review",
                    {"agent": "codex", "prompt": "재귀 검토"},
                    self.db_path,
                    self.workspace_root,
                    delegation_depth=1,
                )
        self.assertIn("재귀 호출 방지", str(depth_ctx.exception))

        # 보드 조회/메시지는 depth=1에서도 정상 동작한다.
        with patch.dict(os.environ, {"AGENT_HUB_DEPTH": "1"}, clear=False):
            msg = execute_hub_command(
                "post_message",
                {"agent": "codex", "body": "[Agent Hub 협업 요청 v1]\n작업 주체: Codex\n출처 화면: 확인 불가\n출처 세션 ID: 확인 불가\n응답 대상·기대 결과: 검토\n목적·내용: 하위 에이전트 결과 보고\n관련 기록: 없음\n확인 상태: 확인"},
                self.db_path,
                self.workspace_root,
                delegation_depth=1,
            )
        self.assertIn("하위 에이전트 결과 보고", msg["body"])

        # 게이트웨이 헤더 파싱 오류는 즉시 거절된다.
        bad_header_handler = _RecordingGatewayHandler(headers={"X-Agent-Hub-Depth": "bad"})
        with self.assertRaises(ValueError):
            execute_management_command(
                "agent-hub",
                "agent-hub-hub-status",
                {"agent": "codex"},
                gateway_request_handler=bad_header_handler,
            )

    def test_mcp_tool_annotations_match_side_effects(self) -> None:
        official_mcp_server = _load_official_mcp_server_module()
        import workflow.domains.agent_hub.legacy.server as legacy_mcp_server

        for server_module in (official_mcp_server, legacy_mcp_server):
            tools = {
                tool.name: tool for tool in server_module.hub_mcp._tool_manager.list_tools()
            }
            ask_annotations = tools["ask_peer_review"].annotations
            self.assertFalse(ask_annotations.read_only_hint)
            self.assertTrue(ask_annotations.open_world_hint)

            edit_annotations = tools["delegate_peer_edit"].annotations
            self.assertFalse(edit_annotations.read_only_hint)
            self.assertTrue(edit_annotations.destructive_hint)
            self.assertTrue(edit_annotations.open_world_hint)

    def test_chat_with_peer_records_session_id_in_followup_question_body(self) -> None:
        def fake_call_peer(**kwargs):
            return {
                "peer": "antigravity",
                "mode": "plan+sandbox",
                "sandbox_enforced": True,
                "session_id": kwargs.get("session_id") or "sess-chat-1",
                "response": "응답",
                "working_dir": str(self.public_repo_dir),
                "git_status_after": [],
            }

        with patch(
            "workflow.domains.agent_hub.service.call_peer", side_effect=fake_call_peer
        ):
            first = execute_hub_command(
                "chat_with_peer",
                {
                    "agent": "codex",
                    "message": "첫 질문",
                    "working_dir": "slime-workflow",
                },
                self.db_path,
                self.workspace_root,
            )
            followup = execute_hub_command(
                "chat_with_peer",
                {
                    "agent": "codex",
                    "message": "후속 질문",
                    "working_dir": "slime-workflow",
                    "session_id": first["session_id"],
                },
                self.db_path,
                self.workspace_root,
            )

        store = HubStore(self.db_path, self.workspace_root)
        msgs = {
            m["id"]: m
            for m in store.read_messages(
                agent_name="codex", only_unread=False, include_sent=True, limit=10
            )
        }
        self.assertIn("출처 세션 ID: 확인 불가", msgs[first["question_message_id"]]["body"])
        self.assertIn(
            f"출처 세션 ID: {first['session_id']}",
            msgs[followup["question_message_id"]]["body"],
        )
        self.assertEqual(
            msgs[followup["question_message_id"]]["peer_session_id"],
            first["session_id"],
        )


if __name__ == "__main__":
    unittest.main()
