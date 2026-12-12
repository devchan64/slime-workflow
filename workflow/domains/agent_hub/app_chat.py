"""Create and verify a conversation in the desktop workspace."""
import http.client
import json
import os
from pathlib import Path
import stat


def create_app_chat(workspace, message, title):
    if not message.strip() or not title.strip():
        raise ValueError("대화 제목과 메시지가 필요합니다.")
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

    def call(method, payload):
        conn = http.client.HTTPConnection("127.0.0.1", int(daemon["httpPort"]), timeout=30)
        try:
            conn.request("POST", "/product.v1.ConversationService/" + method,
                         json.dumps(payload).encode(), {"Content-Type": "application/json",
                         "Connect-Protocol-Version": "1", "x-antigravity-csrf-token": daemon["csrfToken"]})
            response = conn.getresponse()
            if response.status != 200:
                raise ValueError(f"{method} HTTP {response.status}")
            return json.load(response)
        finally:
            conn.close()

    scope = {"projectId": projects[0]}
    result = call("CreateConversation", {**scope, "title": title, "model": "flash",
                  "tags": ["agent-hub", "cli-handoff"], "prompt": [{"text": message}]})
    session = result.get("conversationId") or result.get("id") or result.get("conversation", {}).get("id")
    if not session:
        raise ValueError("생성 응답에 ID가 없습니다. 재전송 전에 앱 목록을 확인하세요.")
    try:
        rows = call("ListConversations", scope).get("conversations", [])
    except (ValueError, OSError, http.client.HTTPException) as exc:
        raise ValueError(f"대화 {session} 생성 후 목록 조회 실패") from exc
    return {"conversation_id": session, "project_id": projects[0], "listed": any(
        row.get("id") == session for row in rows), "source": "antigravity-desktop"}
