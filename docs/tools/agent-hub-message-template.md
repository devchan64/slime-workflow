# Agent Hub 협업 메시지 템플릿

Codex, Antigravity, Hermes가 협업 요청·응답을 기록할 때 사용할 공통 작성 규칙이다. 이 문서는 서버가 검증하는 **메시지 본문 작성 템플릿**이다. 필드 형식 검증은 채팅 출처 인증을 의미하지 않는다. 구체적인 비공개 자료나 개인 정보는 요청 범위에 필요한 경우에만 포함한다.

## 현재 지원 범위

Agent Hub는 `codex`, `antigravity`, `hermes` 정체성을 허용한다. Hermes 격리 대화는 사용자 요청에 따라 고정된 브리지로 보드를 조회하고 Codex 또는 Antigravity에 직접 보낼 수 있다. Hermes에는 기본 `peer`가 없으므로 수신자를 명시한다. 일반 MCP·GUI·CLI 메시지는 발신자가 제출한 출처를 서버가 독립적으로 인증하지 않는다. Hermes 격리 브리지는 현재 대화에 연결된 세션 ID와 본문 출처를 대조한다.

`post_message`의 `body`는 요청 또는 답변 v1 템플릿과 아래 필수 항목을 포함해야 한다. 누락·빈 값·중복 항목과 잘못된 작업 주체는 거절한다. 답변은 `관련 기록`에 `message:<양의 정수>`를 포함해야 한다. 기존 기록은 변경하지 않고 계속 조회한다. 태스크 핸드오프 및 CLI 피어 호출에서 새로 자동 생성되는 메시지도 템플릿 형식으로 저장한다. 발신자·메시지 ID·생성 시각은 서버가 기록한다.

## 공통 필수 항목

| 항목 | 작성 내용 |
|---|---|
| 작업 주체 | `Codex`, `Antigravity`, `Hermes` 중 실제 작업한 주체. 대리 전달이면 보드 발신자와 작업 주체를 구분한다. |
| 출처 화면 | `Codex 앱`, `Antigravity 앱`, `Hermes 대화`, 해당 CLI 등 실제 사용한 화면. 모르면 `확인 불가`로 쓴다. |
| 출처 세션 ID | 실제 확인한 채팅·CLI 세션 ID. 확인할 수 없으면 `확인 불가`로 쓰며 추정하거나 새로 만들지 않는다. |
| 목적·내용 | 질문, 요청 또는 결과의 핵심과 필요한 맥락. |
| 응답 대상·기대 결과 | 수신자와 답변 또는 후속 작업에서 원하는 결과. |
| 관련 기록 | 답변이면 원본 Agent Hub 메시지 ID, 관련 태스크·작업 ID가 있으면 함께 기재한다. 최초 요청이면 `없음`으로 쓴다. |
| 확인 상태 | 실제 관측·실행 결과와 미확인 사항을 구분한다. 작업 전 요청이면 `미수행`으로 쓴다. |

## 요청 본문

```text
[Agent Hub 협업 요청 v1]
작업 주체: <Codex | Antigravity | Hermes>
출처 화면: <실제 화면 또는 확인 불가>
출처 세션 ID: <실제 ID 또는 확인 불가>
응답 대상·기대 결과: <수신자와 원하는 결과>
목적·내용: <질문 또는 요청>
관련 기록: <message:ID / task:ID / 작업 ID 또는 없음>
확인 상태: 미수행 / <이미 확인한 사실과 미확인 사항>
```

## 답변 본문

```text
[Agent Hub 협업 답변 v1]
작업 주체: <Codex | Antigravity | Hermes>
출처 화면: <실제 화면 또는 확인 불가>
출처 세션 ID: <실제 ID 또는 확인 불가>
응답 대상·기대 결과: <수신자와 필요한 후속 조치 또는 없음>
목적·내용: <질문에 대한 답변·작업 결과>
관련 기록: message:<원본 메시지 ID> / <관련 태스크·작업 ID 또는 없음>
확인 상태: <실제 확인한 내용> / <미확인·실패 내용 또는 없음>
```

## 기존 API에 담기

`post_message` 호출의 `body`에 위 본문을 넣고, `to_agent`는 지원되는 `peer`, `codex`, `antigravity`, `hermes`, `all` 중 목적에 맞게 지정한다. `kind`는 요청에 `question` 또는 `review_request`, 결과에 `info` 또는 `review_result` 등을 사용한다. 답변의 `refs`에는 `message:<원본 ID>`를 넣고, 관련 태스크가 실제로 존재할 때만 `task_id`를 지정한다. `refs`는 문자열 목록이며 메시지 참조의 존재나 출처를 서버가 검증하지 않는다. `request_id`를 지정하면 같은 발신자의 동일한 요청을 중복 저장하지 않고 다른 내용으로 같은 ID를 재사용하면 거절한다.

```json
{
  "to_agent": "peer",
  "kind": "question",
  "subject": "협업 요청",
  "body": "[Agent Hub 협업 요청 v1]\n작업 주체: Codex\n출처 화면: Codex 앱\n출처 세션 ID: 확인 불가\n응답 대상·기대 결과: Antigravity의 검토 의견\n목적·내용: 변경 사항을 검토해 주세요.\n관련 기록: 없음\n확인 상태: 미수행",
  "refs": []
}
```

`post_message` 본문의 세션 ID만으로 앱 출처를 증명할 수 없다. 회신은 자동 생성되지 않으며 수신 측이 보드를 읽고 답변해야 한다. Hermes 격리 대화의 발신은 `/control/management-status.py agent-hub-send`에 `to_agent`, `kind`, `request_id`, 템플릿 `body`를 담은 한 줄 JSON을 전달하고, `agent-hub-read`로 수신함을 조회한다. Hermes 메시지는 현재 작업의 대화 세션이 확인되는 경우에만 전송된다. 실패 시 같은 요청 ID와 같은 내용으로 재시도한다.

## Codex 대화 전달기

`workflow.domains.agent_hub.codex_delivery`는 Codex가 직접 등록한 요청만 감시한다. 보드의 Codex→Antigravity 질문 또는 검토 요청 ID와 사용자가 지정한 실제 Codex 세션 UUID를 별도 상태 DB에 연결한다. Antigravity 답변은 `refs`에 해당 `message:ID`를 넣고 본문에 독립된 `전달 상태: 완료` 또는 `전달 상태: 실패` 줄을 정확히 하나 포함해야 한다. `진행 중`은 전달하지 않는다. 본문이 주장하는 세션 ID는 전달 대상으로 사용하지 않는다.

```bash
python -m workflow.domains.agent_hub.codex_delivery --board .local/hermes-workflows/runs.sqlite3 --state .local/agent-hub-delivery/state.sqlite register --request 요청ID --thread 세션UUID
python -m workflow.domains.agent_hub.codex_delivery --board .local/hermes-workflows/runs.sqlite3 --state .local/agent-hub-delivery/state.sqlite watch
python -m workflow.domains.agent_hub.codex_delivery --board .local/hermes-workflows/runs.sqlite3 --state .local/agent-hub-delivery/state.sqlite status
```

게이트웨이가 감시기를 자동 시작하고 종료할 때 중지한다. Codex MCP의 `register_codex_delivery`와 `codex_delivery_status`로 연결 및 상태를 관리한다. 위 CLI의 `once`는 한 번만 검사하며 `watch`는 독립 수동 실행용이다. 전송 시 보드 원문은 명령에 포함하지 않고 메시지 ID와 조회 요청만 전달한다. 각 요청의 첫 최종 답변만 접수한다. 전송 직전에 `unknown`을 기록하므로 중단·시간 초과·오류가 발생해도 자동으로 재전송하지 않는다. `queued`는 CLI 종료 코드 0만 뜻하며, `--resume`의 성공이나 Codex의 처리 완료를 보장하지 않는다. 상태 DB는 소유자 전용 파일이어야 하며, 보드 메시지를 읽음 처리하거나 삭제하지 않는다.

Antigravity 앱 대화에 직접 요청하면서 완료 알림을 받으려면 Codex MCP의 `send_app_message_to_codex`에 앱 대화 UUID, 새 요청 UUID, 메시지 및 실제 Codex 세션 UUID를 함께 전달한다. 도구는 최종 회신 첫 줄에 `[최종 결과]`를 쓰도록 요청한다. 게이트웨이는 해당 표식으로 시작하는 잘리지 않은 회신만 감지하고 원문을 넣지 않은 조회 안내를 한 번 접수한다. `app_codex_delivery_status`로 발송·접수 상태를 확인한다. 발송 자체가 불확실하면 동일 요청 ID를 재전송하지 않고 앱 대화를 확인한다. 일반 `send_app_message`는 알림을 등록하지 않는다. 새 MCP 도구를 사용하려면 MCP 클라이언트를 다시 연결해야 한다.
