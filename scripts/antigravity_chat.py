#!/usr/bin/env python3
"""Start or resume an Antigravity CLI conversation unified with Agent Hub."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import uuid
import urllib.error
import urllib.request

CLI_SUCCESS = "SUCCESS"
REPLY_PENDING = "pending"
DEFAULT_GATEWAY_URL = "http://127.0.0.1:8771"
DEFAULT_PROJECT = "ws_slime"
WORKSPACE_ROOT = Path(__file__).resolve().parents[2]
PRIVATE_ROOT_NAMES = ("slime-server-private", "server-private-archive-prep", ".private", "slime-backend", "backend-archive-prep")


def parse_timeout_seconds(raw_timeout: str) -> int:
    text = raw_timeout.strip().lower()
    match = re.fullmatch(r"(\d+)(s|m|h)?", text)
    if not match:
        raise ValueError(f"지원하지 않는 timeout 형식입니다: {raw_timeout}")
    amount = int(match.group(1))
    unit = match.group(2) or "s"
    multiplier = {"s": 1, "m": 60, "h": 3600}[unit]
    return max(30, min(amount * multiplier, 1200))


def collect_explicit_private_paths(paths: list[Path]) -> list[str]:
    workspace_resolved = WORKSPACE_ROOT.resolve(strict=False)
    private_roots = [
        (workspace_resolved / name).resolve(strict=False) for name in PRIVATE_ROOT_NAMES
    ]
    allowed: list[str] = []
    for candidate in paths:
        resolved = candidate.resolve(strict=False)
        if any(
            resolved == private_root or resolved.is_relative_to(private_root)
            for private_root in private_roots
        ):
            allowed.append(str(resolved))
    return allowed


def run_via_gateway(args: argparse.Namespace) -> dict:
    gateway_url = os.environ.get(
        "SLIME_MANAGEMENT_GATEWAY_URL", DEFAULT_GATEWAY_URL
    ).rstrip("/")
    cwd_path = Path.cwd().resolve()
    timeout_seconds = parse_timeout_seconds(args.timeout)
    payload = {
        "agent": "codex",
        "message": args.message,
        "working_dir": str(cwd_path),
        "session_id": args.session or "",
        "timeout_seconds": timeout_seconds,
    }
    allow_private = collect_explicit_private_paths([cwd_path])
    if allow_private:
        payload["allow_private_paths"] = allow_private

    command = "agent-hub-chat-with-peer"
    if args.app:
        command = "agent-hub-create-app-chat"
        payload = {"agent": "codex", "message": args.message, "title": args.title}

    if args.app and args.session:
        command = "agent-hub-read-app-reply" if args.read_reply else "agent-hub-send-app-message"
        payload = {"agent": "codex", "session_id": args.session, "request_id": args.request_id}
        if not args.read_reply:
            payload["message"] = args.message

    body = json.dumps(
        {
            "service": "agent-hub",
            "command": command,
            "payload": payload,
        },
        ensure_ascii=False,
    ).encode("utf-8")
    request = urllib.request.Request(
        gateway_url + "/management/command",
        data=body,
        headers={
            "Content-Type": "application/json",
            "Origin": gateway_url,
            "X-Agent-Hub-Depth": os.environ.get("AGENT_HUB_DEPTH", "0"),
        },
        method="POST",
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=timeout_seconds + 30) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            detail = json.loads(exc.read(16000).decode("utf-8", errors="replace")).get(
                "error", str(exc)
            )
        except ValueError:
            detail = str(exc)
        print(f"Agent Hub 게이트웨이 호출 실패: {detail}", file=sys.stderr)
        sys.exit(1)
    except urllib.error.URLError as exc:
        print(
            f"Agent Hub 게이트웨이({gateway_url})에 연결할 수 없습니다: {exc}. "
            "게이트웨이를 시작하거나 --direct 옵션을 사용하세요.",
            file=sys.stderr,
        )
        sys.exit(1)

    if args.app:
        return result
    session_id = result.get("session_id", "")
    if not session_id:
        print("Agent Hub 응답에 세션 ID가 없습니다.", file=sys.stderr)
        sys.exit(1)
    return {
        "status": CLI_SUCCESS,
        "conversation_id": session_id,
        "response": result.get("response", ""),
        "mode": result.get("mode", ""),
        "sandbox_enforced": result.get("sandbox_enforced", False),
        "question_message_id": result.get("question_message_id"),
        "answer_message_id": result.get("answer_message_id"),
        "source": "agent-hub-gateway",
    }


def run_direct_cli(args: argparse.Namespace) -> dict:
    cli = Path(
        os.environ.get(
            "ANTIGRAVITY_CLI",
            WORKSPACE_ROOT / ".qa" / "antigravity-cli" / "antigravity",
        )
    )
    if not cli.is_file():
        print(f"Antigravity CLI를 찾을 수 없습니다: {cli}", file=sys.stderr)
        sys.exit(1)
    command = [
        str(cli),
        "-p",
        args.message,
        "--mode",
        "plan",
        "--sandbox",
        "--output-format",
        "json",
        "--print-timeout",
        args.timeout,
    ]
    if args.session:
        command.extend(["--conversation", args.session])
    elif args.project:
        command.extend(["--project", args.project])
    try:
        result = subprocess.run(
            command,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
    except OSError as exc:
        print(f"Antigravity 실행 실패: {exc}", file=sys.stderr)
        sys.exit(1)
    if result.stderr:
        print(
            result.stderr,
            file=sys.stderr,
            end="" if result.stderr.endswith("\n") else "\n",
        )
    if result.returncode:
        print(result.stdout, file=sys.stderr)
        sys.exit(result.returncode)
    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError:
        print(
            "Antigravity 응답을 JSON으로 해석하지 못했습니다.\n" + result.stdout,
            file=sys.stderr,
        )
        sys.exit(1)
    if data.get("status") != CLI_SUCCESS or not data.get("conversation_id"):
        print(json.dumps(data, ensure_ascii=False, indent=2), file=sys.stderr)
        sys.exit(1)
    denied_actions = data.get("denied_actions") or []
    if denied_actions and not (data.get("response") or "").strip():
        print(
            f"Antigravity 권한 정책으로 도구가 거부되어 응답이 비어 있습니다: {denied_actions}",
            file=sys.stderr,
        )
        sys.exit(1)
    if args.session and data["conversation_id"] != args.session:
        print("요청한 세션과 응답의 세션 ID가 다릅니다.", file=sys.stderr)
        sys.exit(1)
    return data


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Antigravity 채팅 생성 및 이어가기 (기본: Agent Hub 게이트웨이 통합 기록)"
    )
    parser.add_argument("message", nargs="?", help="Antigravity에 전달할 메시지")
    parser.add_argument("--session", metavar="ID", help="이어갈 대화 ID; 생략하면 새 대화")
    parser.add_argument("--timeout", default="5m", help="응답 제한 시간 (기본 5m)")
    parser.add_argument(
        "--project",
        default=os.environ.get("AGENT_HUB_ANTIGRAVITY_PROJECT", DEFAULT_PROJECT),
        help="새 CLI 세션에 연결할 프로젝트명 (기본 ws_slime)",
    )
    parser.add_argument(
        "--direct",
        action="store_true",
        help="게이트웨이/보드를 거치지 않고 Antigravity CLI를 직접 실행",
    )
    parser.add_argument("--json", action="store_true", help="CLI JSON 응답 출력")
    parser.add_argument("--app", action="store_true", help="게이트웨이 워크스페이스에 데스크톱 앱 대화 생성")
    parser.add_argument("--title", default="Agent Hub 협업")
    parser.add_argument("--read-reply", metavar="REQUEST_ID", help="기존 앱 요청의 회신 조회")
    args = parser.parse_args()
    if args.read_reply and (not args.app or not args.session or args.message):
        parser.error("--read-reply에는 --app --session이 필요하며 메시지는 생략합니다.")
    if not args.read_reply and not args.message:
        parser.error("메시지가 필요합니다.")
    args.request_id = args.read_reply or str(uuid.uuid4())
    if args.app and (args.direct or args.project != DEFAULT_PROJECT):
        parser.error("--app은 ws_slime 새 앱 대화 생성에 사용합니다.")

    wait_reply = args.app and args.session and not args.read_reply
    if wait_reply:
        print(f"회신 조회: --app --session {args.session} --read-reply {args.request_id}", file=sys.stderr, flush=True)
    data = run_direct_cli(args) if args.direct else run_via_gateway(args)
    if wait_reply:
        args.read_reply = args.request_id
        deadline = time.monotonic() + parse_timeout_seconds(args.timeout)
        while data.get("status") == REPLY_PENDING and time.monotonic() < deadline:
            time.sleep(1)
            data = run_via_gateway(args)
    if args.json or args.app:
        print(json.dumps(data, ensure_ascii=False))
    else:
        print(f"Antigravity 세션 ID: {data['conversation_id']}", file=sys.stderr)
        if data.get("answer_message_id"):
            print(
                f"Agent Hub 보드 기록: 질문 #{data.get('question_message_id')} / 답변 #{data.get('answer_message_id')}",
                file=sys.stderr,
            )
        print(data.get("response", ""))


if __name__ == "__main__":
    main()
