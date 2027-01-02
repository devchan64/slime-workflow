"""Create and verify a conversation in the desktop workspace."""
import http.client
import json
import os
import re
from pathlib import Path
import stat
import uuid

USER_INPUT_STEP = "USER_INPUT"
MODEL_SOURCE = "MODEL"
PLANNER_RESPONSE_STEP = "PLANNER_RESPONSE"
COMPLETED_STEP_STATUS = "DONE"
ANSWERED_TURN_STATUS = "answered"
PENDING_TURN_STATUS = "pending"
DESKTOP_DAEMON_DIRECTORY = Path(".gemini/antigravity/daemon")
DESKTOP_DESCRIPTOR_PATTERN = "hub_*.json"
DAEMON_PROCESS_FIELD = "pid"
DAEMON_HTTP_PORT = "httpPort"
DAEMON_TOKEN_FIELD = "csrfToken"
DESKTOP_LOOPBACK_ADDRESS = "127.0.0.1"


def _read_daemon_descriptor(daemon_file_path: Path) -> dict:
    """앱이 남긴 비공개 일반 파일만 읽으며 종료된 앱의 기록도 수정하지 않는다."""
    descriptor_file_flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    daemon_file_handle = os.open(daemon_file_path, descriptor_file_flags)
    with os.fdopen(daemon_file_handle) as daemon_file_stream:
        descriptor_file_info = os.fstat(daemon_file_stream.fileno())
        if (descriptor_file_info.st_uid != os.getuid() or descriptor_file_info.st_mode & 0o077
                or not stat.S_ISREG(descriptor_file_info.st_mode)):
            raise ValueError("앱 데몬 연결 파일 권한 오류")
        return json.load(daemon_file_stream)


def _select_desktop_daemon(daemon_config_root: Path) -> dict:
    """종료가 확인된 프로세스만 제외한다. 연결 대상이 불명확하면 메시지를 보내지 않는다."""
    running_daemon_records = []
    for daemon_file_path in daemon_config_root.glob(DESKTOP_DESCRIPTOR_PATTERN):
        try:
            desktop_daemon_record = _read_daemon_descriptor(daemon_file_path)
        except FileNotFoundError:
            # 목록을 읽은 직후 앱이 정상 종료하면서 연결 파일을 지울 수 있다.
            continue
        if not isinstance(desktop_daemon_record, dict):
            raise ValueError("앱 데몬 연결 파일 형식 오류")
        daemon_process_id = desktop_daemon_record.get(DAEMON_PROCESS_FIELD)
        if type(daemon_process_id) is not int or not 0 < daemon_process_id < 2**31:
            raise ValueError("앱 데몬 프로세스 ID 오류")
        try:
            os.kill(daemon_process_id, 0)
        except ProcessLookupError:
            continue
        running_daemon_records.append(desktop_daemon_record)
    if not running_daemon_records:
        raise ValueError("실행 중인 Antigravity 데스크톱 앱 데몬이 없습니다.")
    if len(running_daemon_records) > 1:
        raise ValueError("실행 중인 Antigravity 데스크톱 앱 데몬이 여러 개여서 연결할 수 없습니다.")
    return running_daemon_records[0]


def _desktop(workspace):
    projects = []
    for path in (Path.home() / ".gemini/config/projects").glob("*.json"):
        project = json.loads(path.read_text())
        resources = project.get("projectResources", {}).get("resources", [])
        if any(item.get("folderUri") == workspace.as_uri() for item in resources):
            projects.append(project["id"])
    if len(projects) != 1:
        raise ValueError("워크스페이스의 앱 프로젝트를 하나로 식별할 수 없습니다.")
    selected_desktop_daemon = _select_desktop_daemon(Path.home() / DESKTOP_DAEMON_DIRECTORY)

    def call(method, payload, service="product.v1.ConversationService"):
        conn = http.client.HTTPConnection(DESKTOP_LOOPBACK_ADDRESS, int(selected_desktop_daemon[DAEMON_HTTP_PORT]), timeout=30)
        try:
            conn.request("POST", f"/{service}/{method}",
                         json.dumps(payload).encode(), {"Content-Type": "application/json",
                         "Connect-Protocol-Version": "1", "x-antigravity-csrf-token": selected_desktop_daemon[DAEMON_TOKEN_FIELD]})
            response = conn.getresponse()
            if response.status != 200:
                raise ValueError(f"{method} HTTP {response.status}")
            return json.load(response)
        finally:
            conn.close()

    return call, {"projectId": projects[0]}


def list_app_chats(workspace, query):
    call, scope = _desktop(workspace)
    rows = call("ListConversations", scope).get("conversations", [])
    matches = []
    for row in rows:
        title = row.get("annotations", {}).get("title", "")
        if query.casefold() in title.casefold():
            matches.append({"conversation_id": row["id"], "title": title})
    return {"project_id": scope["projectId"], "conversations": matches}


def create_app_chat(workspace, message, title):
    if not message.strip() or not title.strip():
        raise ValueError("대화 제목과 메시지가 필요합니다.")
    call, scope = _desktop(workspace)
    result = call("CreateConversation", {**scope, "title": title, "model": "flash",
                  "tags": ["agent-hub", "cli-handoff"], "prompt": [{"text": message}]})
    session = result.get("conversationId") or result.get("id") or result.get("conversation", {}).get("id")
    if not session:
        raise ValueError("생성 응답에 ID가 없습니다. 재전송 전에 앱 목록을 확인하세요.")
    try:
        rows = call("ListConversations", scope).get("conversations", [])
    except (ValueError, OSError, http.client.HTTPException) as exc:
        raise ValueError(f"대화 {session} 생성 후 목록 조회 실패") from exc
    return {"conversation_id": session, "project_id": scope["projectId"], "listed": any(
        row.get("id") == session for row in rows), "source": "antigravity-desktop"}


def app_turn(workspace, session_id, request_id, message=None):
    if any(str(uuid.UUID(value)) != value for value in (session_id, request_id)):
        raise ValueError("올바른 대화 및 요청 UUID가 필요합니다.")
    call, scope = _desktop(workspace)
    rows = call("ListConversations", scope).get("conversations", [])
    if not any(row.get("id") == session_id for row in rows):
        raise ValueError("현재 프로젝트에 속한 대화가 아닙니다.")
    marker = f"[Agent Hub {request_id}]"
    result = {"conversation_id": session_id, "request_id": request_id, "status": PENDING_TURN_STATUS, "delivery": "unconfirmed"}
    if message is not None:
        if not message.strip():
            raise ValueError("후속 메시지가 필요합니다.")
        plan_model = os.environ.get("SLIME_ANTIGRAVITY_PLAN_MODEL", "MODEL_PLACEHOLDER_M532").strip()
        if not plan_model:
            raise ValueError("Antigravity 계획 모델이 비어 있습니다.")
        send_result = call("SendUserCascadeMessage", {"cascadeId": session_id, "clientMessageId": request_id,
             "cascadeConfig": {"plannerConfig": {"planModel": plan_model}},
             "propagateError": True,
             "items": [{"text": marker + "\n" + message}]}, "exa.language_server_pb.LanguageServerService")
        if not isinstance(send_result, dict):
            raise ValueError("앱 메시지 전송 응답 형식 오류")
        if send_result.get("error"):
            raise ValueError(f"앱 메시지 전송 오류: {send_result['error']}")
        result["transport_response_fields"] = sorted(send_result)
        return result

    logs = Path.home() / ".gemini/antigravity/brain" / session_id / ".system_generated/logs"
    observed, reply = _read_turn(logs / "transcript.jsonl", marker)
    # 두 로그는 서로 다른 속도로 기록된다. 축약본에 온전한 진행 안내가 있어도
    # 원문에 더 최신 답변이 있으면 확인해야 한다.
    try:
        seen, full = _read_turn(logs / "transcript_full.jsonl", marker)
    except (OSError, ValueError):
        if not observed:
            raise
    else:
        observed = observed or seen
        if full and (not reply or full["step_index"] > reply["step_index"] or
                     (full["step_index"] == reply["step_index"] and reply["response_truncated"] and not full["response_truncated"])):
            reply = full
    if observed:
        result["delivery"] = "observed"
    if reply:
        result.update(status=ANSWERED_TURN_STATUS, **reply)
    return result


def _read_turn(path, marker):
    """요청과 다음 사용자 입력 사이에서 마지막으로 완료된 공개 답변만 반환한다."""
    observed = False
    reply = None
    try:
        stream = path.open("rb")
    except FileNotFoundError:
        return observed, reply
    with stream:
        for line in stream:
            # 앱이 쓰는 중인 마지막 줄은 UTF-8 문자 중간에서도 끊길 수 있다.
            if not line.endswith(b"\n"):
                break
            step = json.loads(line)
            content = step.get("content")
            if step.get("type") == USER_INPUT_STEP:
                if observed:
                    break
                observed = isinstance(content, str) and content.startswith("<USER_REQUEST>\n" + marker + "\n")
            elif (
                observed
                and step.get("source") == MODEL_SOURCE
                and step.get("type") == PLANNER_RESPONSE_STEP
                and step.get("status") == COMPLETED_STEP_STATUS
                and isinstance(content, str)
                and content.strip()
            ):
                reply = {
                    "response": content,
                    "step_index": step["step_index"],
                    "response_truncated": "content" in (step.get("truncated_fields") or [])
                    or bool(re.search(r"(?m)^<truncated [0-9]+ bytes>$", content)),
                }
    return observed, reply
