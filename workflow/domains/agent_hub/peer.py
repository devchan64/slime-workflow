"""상대 에이전트(Codex / Antigravity) 역할별 직접 호출 어댑터.

- ask_peer_review / chat_with_peer: 읽기 전용 (Codex: -s read-only / Antigravity: --mode plan --sandbox)
- delegate_peer_edit: 기본 비활성화. 명시적 opt-in 시에만 제한 경로 검증 후 허용한다.
- AGENT_HUB_DEPTH 환경변수와 요청 깊이 값으로 중첩 재귀 호출을 차단한다.
- working_dir·images는 심볼릭 링크를 해석한 실제 경로 기준으로 워크스페이스 경계와 비공개 경로 정책을 강제한다.
"""
from __future__ import annotations

from workflow.domains.agent_hub.message_contract import ANTIGRAVITY_AGENT_ID, CODEX_AGENT_ID
import json
import os
from pathlib import Path
import subprocess
import tempfile
from typing import Any

GIT_WORKTREE_TRUE = 'true'
ANTIGRAVITY_SUCCESS_STATUS = 'SUCCESS'
DEFAULT_CODEX_CLI = "/usr/lib/chatgpt/resources/codex"
DEFAULT_ANTIGRAVITY_CLI = str(
    Path(__file__).resolve().parents[4] / ".qa/antigravity-cli/antigravity"
)
DEFAULT_ANTIGRAVITY_PROJECT = "ws_slime"
ANTIGRAVITY_PROJECT_ENV_VAR = "AGENT_HUB_ANTIGRAVITY_PROJECT"
MAX_DELEGATION_DEPTH = 1
PEER_EDIT_ENABLE_ENV_VAR = "AGENT_HUB_ENABLE_PEER_EDIT"
DEFAULT_PRIVATE_ROOT_NAMES = (
    "slime-server-private",
    "server-private-archive-prep",
    ".private",
    "slime-backend",
    "backend-archive-prep",
)
# CLI 바이너리별 --sandbox 옵션 지원 여부를 캐시해 매 호출마다 --help를 반복 실행하지 않는다.
_ANTIGRAVITY_SANDBOX_SUPPORT_CACHE: dict[str, bool] = {}


def is_peer_edit_delegation_enabled() -> bool:
    """파일 수정 위임(delegate_peer_edit)의 명시적 활성화 여부를 반환한다. 기본값은 비활성화다."""
    return os.environ.get(PEER_EDIT_ENABLE_ENV_VAR, "").strip() == "1"


def parse_delegation_depth_value(raw_value: Any, *, source_label: str) -> int:
    """재귀 깊이 입력을 음이 아닌 정수로 검증해 반환한다."""
    if raw_value is None or raw_value == "":
        return 0
    if isinstance(raw_value, bool):
        raise ValueError(f"{source_label} 재귀 깊이 값이 올바르지 않습니다: {raw_value!r}")
    if isinstance(raw_value, int):
        parsed_depth = raw_value
    elif isinstance(raw_value, str) and raw_value.strip().isdigit():
        parsed_depth = int(raw_value.strip())
    else:
        raise ValueError(f"{source_label} 재귀 깊이 값이 올바르지 않습니다: {raw_value!r}")
    if parsed_depth < 0:
        raise ValueError(f"{source_label} 재귀 깊이 값은 0 이상이어야 합니다: {parsed_depth}")
    return parsed_depth


def current_depth(explicit_depth: int | None = None) -> int:
    """환경변수 AGENT_HUB_DEPTH와 요청 전달 깊이 중 더 높은 값을 반환한다."""
    raw_env_depth = os.environ.get("AGENT_HUB_DEPTH", "").strip()
    if raw_env_depth == "":
        env_depth = 0
    else:
        try:
            env_depth = parse_delegation_depth_value(
                raw_env_depth, source_label="AGENT_HUB_DEPTH"
            )
        except ValueError:
            # 비정상 값이면 재귀 호출을 허용하지 않도록 보수적으로 차단 깊이로 취급한다.
            env_depth = MAX_DELEGATION_DEPTH
    request_depth = (
        0
        if explicit_depth is None
        else parse_delegation_depth_value(explicit_depth, source_label="요청")
    )
    return max(env_depth, request_depth)


def ensure_depth_allowed(explicit_depth: int | None = None) -> int:
    """재귀 호출 한도를 초과했는지 검사하고 현재 유효 깊이를 반환한다."""
    effective_depth = current_depth(explicit_depth)
    if effective_depth >= MAX_DELEGATION_DEPTH:
        raise RuntimeError(
            "재귀 호출 방지를 위해 위임된 하위 에이전트에서는 상대 에이전트를 다시 직접 호출할 수 없습니다. "
            "공유 보드(post_message / update_task / save_note)를 통해 결과를 남겨 주세요."
        )
    return effective_depth


def _resolve_private_root_paths(workspace_root: Path) -> list[tuple[str, Path]]:
    """워크스페이스 하위 비공개 루트 디렉터리의 실제 경로 목록을 반환한다."""
    resolved_workspace_root = workspace_root.resolve(strict=False)
    return [
        (root_name, (resolved_workspace_root / root_name).resolve(strict=False))
        for root_name in DEFAULT_PRIVATE_ROOT_NAMES
    ]


def _resolve_allowed_private_entries(
    allow_private_paths: list[str] | None,
    workspace_root: Path,
    private_roots: list[tuple[str, Path]],
) -> list[Path]:
    """명시적 예외로 전달된 비공개 허용 경로를 검증해 실제 경로 목록으로 반환한다."""
    if not allow_private_paths:
        return []
    resolved_workspace_root = workspace_root.resolve(strict=False)
    allowed_resolved_paths: list[Path] = []
    for raw_allowed in allow_private_paths:
        cleaned_allowed = raw_allowed.strip()
        if not cleaned_allowed:
            continue
        candidate_allowed = Path(cleaned_allowed).expanduser()
        resolved_allowed = (
            candidate_allowed.resolve(strict=False)
            if candidate_allowed.is_absolute()
            else (resolved_workspace_root / candidate_allowed).resolve(strict=False)
        )
        try:
            resolved_allowed.relative_to(resolved_workspace_root)
        except ValueError as exc:
            raise ValueError(
                f"allow_private_paths는 워크스페이스({resolved_workspace_root}) 하위여야 합니다: {raw_allowed}"
            ) from exc
        if not any(
            resolved_allowed == private_root
            or resolved_allowed.is_relative_to(private_root)
            for _, private_root in private_roots
        ):
            raise ValueError(
                f"allow_private_paths에는 비공개 경로 하위만 지정할 수 있습니다: {raw_allowed}"
            )
        allowed_resolved_paths.append(resolved_allowed)
    return allowed_resolved_paths


def _enforce_private_path_policy(
    raw_candidate: Path,
    resolved_target: Path,
    workspace_root: Path,
    allow_private_paths: list[str] | None,
) -> None:
    """실제 해석 경로와 입력 경로 모두가 비공개 경로 정책을 위반하지 않는지 검사한다."""
    resolved_workspace_root = workspace_root.resolve(strict=False)
    private_roots = _resolve_private_root_paths(resolved_workspace_root)
    lexical_candidate = (
        Path(os.path.normpath(str(raw_candidate)))
        if raw_candidate.is_absolute()
        else Path(os.path.normpath(str(resolved_workspace_root / raw_candidate)))
    )

    matched_private_name: str | None = None
    for root_name, private_root in private_roots:
        lexical_private_root = Path(
            os.path.normpath(str(resolved_workspace_root / root_name))
        )
        if (
            resolved_target == private_root
            or resolved_target.is_relative_to(private_root)
            or lexical_candidate == lexical_private_root
            or lexical_candidate.is_relative_to(lexical_private_root)
        ):
            matched_private_name = root_name
            break

    if matched_private_name is None:
        return

    allowed_entries = _resolve_allowed_private_entries(
        allow_private_paths, resolved_workspace_root, private_roots
    )
    if any(
        resolved_target == allowed_path or resolved_target.is_relative_to(allowed_path)
        for allowed_path in allowed_entries
    ):
        return

    raise ValueError(
        f"비공개 경로 접근은 기본 차단되어 있습니다({matched_private_name}): {resolved_target}. "
        "사용자가 해당 자료와 피어를 명시해 요청한 경우에만 allow_private_paths로 예외를 지정하세요."
    )


def resolve_working_dir(
    raw_dir: str | None,
    workspace_root: Path,
    *,
    allow_private_paths: list[str] | None = None,
    enforce_private_policy: bool = True,
) -> Path:
    """작업 디렉터리를 심볼릭 링크까지 해석해 워크스페이스 및 비공개 경로 정책에 따라 검증한다."""
    root_resolved = workspace_root.resolve(strict=False)
    if not raw_dir or not raw_dir.strip():
        candidate = root_resolved
        target = root_resolved
    else:
        candidate = Path(raw_dir.strip()).expanduser()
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
    if enforce_private_policy:
        _enforce_private_path_policy(candidate, target, root_resolved, allow_private_paths)
    return target


def resolve_images(
    images: list[str] | None,
    workspace_root: Path,
    *,
    allow_private_paths: list[str] | None = None,
) -> list[str]:
    """이미지 경로 목록을 심볼릭 링크까지 해석해 워크스페이스 및 비공개 경로 정책으로 검증한다."""
    root_resolved = workspace_root.resolve(strict=False)
    resolved: list[str] = []
    for raw in images or []:
        if not raw.strip():
            continue
        candidate = Path(raw.strip()).expanduser()
        path = (
            candidate.resolve(strict=True)
            if candidate.is_absolute()
            else (root_resolved / candidate).resolve(strict=True)
        )
        if not path.is_file():
            raise ValueError(f"이미지 파일이 아닙니다: {path}")
        try:
            path.relative_to(root_resolved)
        except ValueError as exc:
            raise ValueError(
                f"이미지 파일은 워크스페이스({root_resolved}) 하위여야 합니다: {path}"
            ) from exc
        _enforce_private_path_policy(candidate, path, root_resolved, allow_private_paths)
        resolved.append(str(path))
    return resolved


def verify_antigravity_sandbox_support(cli_binary_path: Path) -> None:
    """Antigravity CLI가 --sandbox 옵션을 지원하는지 사전 확인한다."""
    cache_key = str(cli_binary_path.resolve(strict=False))
    cached_support = _ANTIGRAVITY_SANDBOX_SUPPORT_CACHE.get(cache_key)
    if cached_support is True:
        return
    if cached_support is False:
        raise RuntimeError(
            "Antigravity CLI에서 --sandbox 옵션을 사용할 수 없어 읽기 전용 격리를 보장할 수 없습니다."
        )
    try:
        help_process = subprocess.run(
            [str(cli_binary_path), "--help"],
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(
            f"Antigravity CLI --sandbox 지원 여부를 확인할 수 없습니다: {exc}"
        ) from exc
    combined_help_output = (help_process.stdout or "") + "\n" + (help_process.stderr or "")
    sandbox_supported = help_process.returncode == 0 and "--sandbox" in combined_help_output
    _ANTIGRAVITY_SANDBOX_SUPPORT_CACHE[cache_key] = sandbox_supported
    if not sandbox_supported:
        raise RuntimeError(
            "Antigravity CLI에서 --sandbox 옵션을 사용할 수 없어 읽기 전용 격리를 보장할 수 없습니다."
        )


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
        return proc.returncode == 0 and proc.stdout.strip() == GIT_WORKTREE_TRUE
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


def _build_child_peer_environment(effective_depth: int) -> dict[str, str]:
    """자식 피어 CLI 실행 환경에 재귀 깊이를 주입하고 호출자 정체성 변수는 제거한다."""
    child_env = os.environ.copy()
    child_env["AGENT_HUB_DEPTH"] = str(effective_depth + 1)
    # 상대 CLI가 호출자의 정체성으로 오인되지 않도록 호출자 전용 변수는 상속하지 않는다.
    child_env.pop("AGENT_HUB_AGENT", None)
    child_env.pop("AGENT_HUB_PEER", None)
    return child_env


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
    delegation_depth: int | None = None,
) -> dict[str, Any]:
    depth = ensure_depth_allowed(delegation_depth)
    cli = Path(os.environ.get("AGENT_HUB_CODEX_CLI", DEFAULT_CODEX_CLI))
    if not cli.is_file():
        raise RuntimeError(f"Codex CLI를 찾을 수 없습니다: {cli}")

    sandbox_mode = "read-only" if read_only else "workspace-write"
    env = _build_child_peer_environment(depth)

    with tempfile.NamedTemporaryFile(
        prefix="agent_hub_codex_", suffix=".txt", delete=False
    ) as tmp:
        out_path = Path(tmp.name)

    in_git = is_git_worktree(working_dir)
    if use_worktree and not read_only and not in_git:
        out_path.unlink(missing_ok=True)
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

        output_text = (
            out_path.read_text(encoding="utf-8", errors="replace")
            if out_path.is_file()
            else ""
        )
        detected_session, response_text = _extract_codex_session_and_text(
            proc.stdout, output_text
        )
        if proc.returncode != 0:
            err_tail = (proc.stderr or proc.stdout or "").strip()[-1500:]
            raise RuntimeError(
                f"Codex 실행 실패 (exit {proc.returncode}): {err_tail}"
            )
        return {
            "peer": CODEX_AGENT_ID,
            "mode": "read-only" if read_only else "workspace-write",
            "sandbox_enforced": True,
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
    delegation_depth: int | None = None,
    project: str | None = None,
) -> dict[str, Any]:
    depth = ensure_depth_allowed(delegation_depth)
    cli = Path(os.environ.get("AGENT_HUB_ANTIGRAVITY_CLI", DEFAULT_ANTIGRAVITY_CLI))
    if not cli.is_file():
        raise RuntimeError(f"Antigravity CLI를 찾을 수 없습니다: {cli}")

    if read_only:
        verify_antigravity_sandbox_support(cli)

    env = _build_child_peer_environment(depth)

    full_prompt = prompt
    if images:
        full_prompt += (
            "\n\n다음 이미지 파일을 직접 확인하고, 볼 수 없는 파일은 명시하세요:\n"
            + "\n".join(images)
        )

    bounded_timeout = max(30, min(int(timeout_seconds), 1200))
    mode = "plan" if read_only else "accept-edits"
    resolved_project = (
        project.strip()
        if project is not None
        else os.environ.get(
            ANTIGRAVITY_PROJECT_ENV_VAR, DEFAULT_ANTIGRAVITY_PROJECT
        ).strip()
    )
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
    if read_only:
        cmd.append("--sandbox")
    if session_id and session_id.strip():
        cmd.extend(["--conversation", session_id.strip()])
    elif resolved_project:
        # 새 CLI 세션 생성 시 기본 프로젝트(ws_slime)를 명시해 default-cli-project 분산을 줄인다.
        cmd.extend(["--project", resolved_project])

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

    if data.get("status") != ANTIGRAVITY_SUCCESS_STATUS or not data.get("conversation_id"):
        raise RuntimeError(
            "Antigravity 비정상 응답: " + json.dumps(data, ensure_ascii=False)[:800]
        )

    denied_actions = data.get("denied_actions") or []
    response_text = data.get("response", "")
    if denied_actions and not response_text.strip():
        denied_summary = ", ".join(
            str(item.get("action") or item.get("display_name") or item)
            if isinstance(item, dict)
            else str(item)
            for item in denied_actions
        )
        raise RuntimeError(
            f"Antigravity 헤드리스 권한 정책으로 도구가 거부되어 응답이 생성되지 않았습니다 "
            f"(거부된 작업: {denied_summary}). "
            "읽기 전용 검토에서는 셸 명령 실행이나 작업 디렉터리 밖 파일 접근 대신 작업 디렉터리 내 파일 읽기만 요청하세요."
        )

    return {
        "peer": ANTIGRAVITY_AGENT_ID,
        "mode": "plan+sandbox" if read_only else mode,
        "sandbox_enforced": bool(read_only),
        "denied_actions": denied_actions,
        "session_id": data["conversation_id"],
        "response": response_text,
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
    delegation_depth: int | None = None,
) -> dict[str, Any]:
    normalized = peer_name.strip().lower()
    if normalized == CODEX_AGENT_ID:
        return run_codex_peer(
            prompt=prompt,
            working_dir=working_dir,
            read_only=read_only,
            session_id=session_id,
            images=images,
            use_worktree=use_worktree,
            timeout_seconds=timeout_seconds,
            delegation_depth=delegation_depth,
        )
    if normalized == ANTIGRAVITY_AGENT_ID:
        return run_antigravity_peer(
            prompt=prompt,
            working_dir=working_dir,
            read_only=read_only,
            session_id=session_id,
            images=images,
            timeout_seconds=timeout_seconds,
            delegation_depth=delegation_depth,
        )
    raise ValueError(f"지원하지 않는 peer 대상입니다: {peer_name}")
