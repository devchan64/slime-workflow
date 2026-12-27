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


def _desktop(workspace):
    projects = []
    for path in (Path.home() / ".gemini/config/projects").glob("*.json"):
        project = json.loads(path.read_text())
        resources = project.get("projectResources", {}).get("resources", [])
        if any(item.get("folderUri") == workspace.as_uri() for item in resources):
            projects.append(project["id"])
    if len(projects) != 1:
        raise ValueError("워크스페이스의 앱 프로젝트를 하나로 식별할 수 없습니다.")
    descriptors = list((Path.home() / ".gemini/antigravity/daemon").glob("hub_*.json"))
    if len(descriptors) != 1:
        raise ValueError("Antigravity 데스크톱 앱 데몬을 하나로 식별할 수 없습니다.")
    fd = os.open(descriptors[0], os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd) as stream:
        info = os.fstat(stream.fileno())
        if info.st_uid != os.getuid() or info.st_mode & 0o077 or not stat.S_ISREG(info.st_mode):
            raise ValueError("앱 데몬 연결 파일 권한 오류")
        daemon = json.load(stream)

    def call(method, payload, service="product.v1.ConversationService"):
        conn = http.client.HTTPConnection("127.0.0.1", int(daemon["httpPort"]), timeout=30)
        try:
            conn.request("POST", f"/{service}/{method}",
                         json.dumps(payload).encode(), {"Content-Type": "application/json",
                         "Connect-Protocol-Version": "1", "x-antigravity-csrf-token": daemon["csrfToken"]})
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
