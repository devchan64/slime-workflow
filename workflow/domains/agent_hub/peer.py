"""상대 에이전트(Codex / Antigravity) 역할별 직접 호출 어댑터.

- ask_peer_review: 읽기 전용 (Codex: -s read-only / Antigravity: --mode plan)
- delegate_peer_edit: 파일 수정 위임 (Codex: -s workspace-write / Antigravity: --mode accept-edits)
- AGENT_HUB_DEPTH 환경변수로 중첩 재귀 호출을 차단한다.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import tempfile
from typing import Any

DEFAULT_CODEX_CLI = "/usr/lib/chatgpt/resources/codex"
DEFAULT_ANTIGRAVITY_CLI = str(Path(__file__).resolve().parents[4] / ".qa/antigravity-cli/antigravity")
MAX_DELEGATION_DEPTH = 1


def current_depth() -> int:
    try:
        return int(os.environ.get("AGENT_HUB_DEPTH", "0"))
    except ValueError:
        return 0


def ensure_depth_allowed() -> int:
    depth = current_depth()
    if depth >= MAX_DELEGATION_DEPTH:
        raise RuntimeError(
            "재귀 호출 방지를 위해 위임된 하위 에이전트에서는 상대 에이전트를 다시 직접 호출할 수 없습니다. "
            "공유 보드(post_message / update_task / save_note)를 통해 결과를 남겨 주세요."
        )
    return depth


def resolve_working_dir(raw_dir: str | None, workspace_root: Path) -> Path:
    root_resolved = workspace_root.resolve(strict=False)
    if not raw_dir or not raw_dir.strip():
        target = root_resolved
    else:
        candidate = Path(raw_dir).expanduser()
        target = (
            candidate.resolve(strict=False)
            if candidate.is_absolute()
            else (root_resolved / candidate).resolve(strict=False)
        )
    if not target.is_dir():
        raise ValueError(f"작업 디렉터리가 존재하지 않습니다: {target}")
    try:
        target.relative_to(root_resolved)
    except ValueError as exc:
        raise ValueError(
            f"작업 디렉터리는 워크스페이스({root_resolved}) 하위여야 합니다: {target}"
        ) from exc
    return target


def resolve_images(images: list[str] | None, workspace_root: Path) -> list[str]:
    resolved: list[str] = []
    for raw in images or []:
        if not raw.strip():
            continue
        candidate = Path(raw).expanduser()
        path = (
            candidate.resolve(strict=True)
            if candidate.is_absolute()
            else (workspace_root / candidate).resolve(strict=True)
        )
        if not path.is_file():
            raise ValueError(f"이미지 파일이 아닙니다: {path}")
        resolved.append(str(path))
    return resolved


def is_git_worktree(working_dir: Path) -> bool:
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "--is-inside-work-tree"],
            cwd=str(working_dir),
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=5,
            check=False,
        )
        return proc.returncode == 0 and proc.stdout.strip() == "true"
    except (OSError, subprocess.TimeoutExpired):
        return False


def git_status_short(working_dir: Path) -> list[str]:
    try:
        proc = subprocess.run(
            ["git", "status", "--short"],
            cwd=str(working_dir),
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    if proc.returncode != 0:
        return []
    return [line for line in proc.stdout.splitlines() if line.strip()]


def _extract_codex_session_and_text(
    jsonl_stdout: str, output_file_text: str
) -> tuple[str, str]:
    session_id = ""
    last_agent_text = ""
    for line in jsonl_stdout.splitlines():
        line = line.strip()
        if not line or not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        for key in ("thread_id", "session_id", "conversation_id"):
            val = event.get(key)
            if isinstance(val, str) and val and not session_id:
                session_id = val
        item = event.get("item")
        if isinstance(item, dict):
            item_type = item.get("type")
            if item_type in ("agent_message", "message", "assistant_message"):
                text = item.get("text")
                if isinstance(text, str) and text.strip():
                    last_agent_text = text
                content = item.get("content")
                if isinstance(content, list):
                    chunks = [
                        part.get("text", "")
                        for part in content
                        if isinstance(part, dict) and isinstance(part.get("text"), str)
                    ]
                    joined = "\n".join(c for c in chunks if c)
                    if joined.strip():
                        last_agent_text = joined
    final_text = output_file_text.strip() or last_agent_text.strip()
    return session_id, final_text


def run_codex_peer(
    *,
    prompt: str,
    working_dir: Path,
    read_only: bool,
    session_id: str | None = None,
    images: list[str] | None = None,
    use_worktree: bool = False,
    timeout_seconds: int = 300,
) -> dict[str, Any]:
    depth = ensure_depth_allowed()
    cli = Path(os.environ.get("AGENT_HUB_CODEX_CLI", DEFAULT_CODEX_CLI))
    if not cli.is_file():
        raise RuntimeError(f"Codex CLI를 찾을 수 없습니다: {cli}")

    sandbox_mode = "read-only" if read_only else "workspace-write"
    env = os.environ.copy()
    env["AGENT_HUB_DEPTH"] = str(depth + 1)

    with tempfile.NamedTemporaryFile(
        prefix="agent_hub_codex_", suffix=".txt", delete=False
    ) as tmp:
        out_path = Path(tmp.name)

    in_git = is_git_worktree(working_dir)
    if use_worktree and not read_only and not in_git:
        raise ValueError(
            f"use_worktree=True는 Git 저장소 디렉터리에서만 사용할 수 있습니다: {working_dir}"
        )

    try:
        if session_id and session_id.strip():
            cmd = [
                str(cli),
                "exec",
                "resume",
                "-c",
                f'sandbox_mode="{sandbox_mode}"',
                "--json",
                "-o",
                str(out_path),
            ]
            if not in_git:
                cmd.append("--skip-git-repo-check")
            if use_worktree and not read_only:
                cmd.append("--worktree")
            for img in images or []:
                cmd.extend(["-i", img])
            cmd.extend([session_id.strip(), prompt])
        else:
            cmd = [
                str(cli),
                "exec",
                "-s",
                sandbox_mode,
                "-C",
                str(working_dir),
                "--json",
                "-o",
                str(out_path),
            ]
            if not in_git:
                cmd.append("--skip-git-repo-check")
            if use_worktree and not read_only:
                cmd.append("--worktree")
            for img in images or []:
                cmd.extend(["-i", img])
            cmd.append(prompt)

        try:
            proc = subprocess.run(
                cmd,
                cwd=str(working_dir),
                env=env,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=max(30, min(int(timeout_seconds), 1200)),
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(
                f"Codex 응답이 제한 시간({timeout_seconds}초)을 초과했습니다."
            ) from exc

        output_text = out_path.read_text(encoding="utf-8", errors="replace") if out_path.is_file() else ""
        detected_session, response_text = _extract_codex_session_and_text(
            proc.stdout, output_text
        )
        if proc.returncode != 0:
            err_tail = (proc.stderr or proc.stdout or "").strip()[-1500:]
            raise RuntimeError(
                f"Codex 실행 실패 (exit {proc.returncode}): {err_tail}"
            )
        return {
            "peer": "codex",
            "mode": "read-only" if read_only else "workspace-write",
            "session_id": detected_session or (session_id or ""),
            "response": response_text,
            "working_dir": str(working_dir),
            "git_status_after": [] if read_only else git_status_short(working_dir),
        }
    finally:
        try:
            out_path.unlink(missing_ok=True)
        except OSError:
            pass


def run_antigravity_peer(
    *,
    prompt: str,
    working_dir: Path,
    read_only: bool,
    session_id: str | None = None,
    images: list[str] | None = None,
    timeout_seconds: int = 300,
) -> dict[str, Any]:
    depth = ensure_depth_allowed()
    cli = Path(os.environ.get("AGENT_HUB_ANTIGRAVITY_CLI", DEFAULT_ANTIGRAVITY_CLI))
    if not cli.is_file():
        raise RuntimeError(f"Antigravity CLI를 찾을 수 없습니다: {cli}")

    env = os.environ.copy()
    env["AGENT_HUB_DEPTH"] = str(depth + 1)

    full_prompt = prompt
    if images:
        full_prompt += (
            "\n\n다음 이미지 파일을 직접 확인하고, 볼 수 없는 파일은 명시하세요:\n"
            + "\n".join(images)
        )

    bounded_timeout = max(30, min(int(timeout_seconds), 1200))
    mode = "plan" if read_only else "accept-edits"
    cmd = [
        str(cli),
        "-p",
        full_prompt,
        "--mode",
        mode,
        "--output-format",
        "json",
        "--print-timeout",
        f"{bounded_timeout}s",
    ]
    if session_id and session_id.strip():
        cmd.extend(["--conversation", session_id.strip()])

    try:
        proc = subprocess.run(
            cmd,
            cwd=str(working_dir),
            env=env,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=bounded_timeout + 30,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(
            f"Antigravity 응답이 제한 시간({bounded_timeout}초)을 초과했습니다."
        ) from exc

    if proc.returncode != 0:
        err_tail = (proc.stderr or proc.stdout or "").strip()[-1500:]
        raise RuntimeError(
            f"Antigravity 실행 실패 (exit {proc.returncode}): {err_tail}"
        )

    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            f"Antigravity 응답을 JSON으로 해석하지 못했습니다: {proc.stdout[:500]}"
        ) from exc

    if data.get("status") != "SUCCESS" or not data.get("conversation_id"):
        raise RuntimeError(
            "Antigravity 비정상 응답: " + json.dumps(data, ensure_ascii=False)[:800]
        )

    return {
        "peer": "antigravity",
        "mode": mode,
        "session_id": data["conversation_id"],
        "response": data.get("response", ""),
        "working_dir": str(working_dir),
        "git_status_after": [] if read_only else git_status_short(working_dir),
    }


def call_peer(
    *,
    peer_name: str,
    prompt: str,
    working_dir: Path,
    read_only: bool,
    session_id: str | None = None,
    images: list[str] | None = None,
    use_worktree: bool = False,
    timeout_seconds: int = 300,
) -> dict[str, Any]:
    normalized = peer_name.strip().lower()
    if normalized == "codex":
        return run_codex_peer(
            prompt=prompt,
            working_dir=working_dir,
            read_only=read_only,
            session_id=session_id,
            images=images,
            use_worktree=use_worktree,
            timeout_seconds=timeout_seconds,
        )
    if normalized == "antigravity":
        return run_antigravity_peer(
            prompt=prompt,
            working_dir=working_dir,
            read_only=read_only,
            session_id=session_id,
            images=images,
            timeout_seconds=timeout_seconds,
        )
    raise ValueError(f"지원하지 않는 peer 대상입니다: {peer_name}")
