---
name: hermes-instruct
description: SLIME 헤르메스에 작업을 지시하거나 기존 대화를 이어가고 MCP로 접수 및 결과 상태를 확인할 때 사용한다.
---

# 헤르메스 지시

요청받은 목표·자료·제약과 허용된 변경 범위를 먼저 정리한다. 대화 문맥이 필요하면 Desktop 공유 대화, 독립 작업이면 연결된 `slime_hermes` MCP의 코딩 작업을 사용한다. 두 경로의 ID를 섞거나 한쪽 실패를 다른 쪽으로 재접수하지 않는다.

## Desktop 공유 대화

[지원 인터페이스](../../../workflow/domains/hermes_agent/capabilities.py)와 [대화 계약](../../../workflow/domains/hermes_agent/project_chat.py)을 확인한다. 소유자 전용 GUI·CLI에서만 지원한다. 이전 운영 세션은 조회용이며 종료된 전송 명령이나 코딩 작업으로 이어쓰지 않는다.

1. slime-workflow에서 `.venv/bin/python tools/manager.py command hermes-agent hermes-project-chat --payload-file <비공개-JSON-경로>`를 사용한다. 단계마다 JSON 객체 하나를 전달한다. 먼저 `{"action":"list"}`로 ws_slime의 대화를 찾고 `{"action":"view","session_id":"대상ID"}`로 내용·모델·busy를 확인한다. 대상이 불명확하거나 목록에 없거나 사용 중이면 전송하지 않는다.
2. 전송을 요청받으면 `action=send`, `text`, 선택한 `model`, 소문자 16진수 32자리의 고유한 `request_id`를 전달한다. 이어쓰기는 확인한 `session_id`가 필수다. 새 대화를 요청받은 경우에만 생략한다. 반환된 `id`와 요청 ID를 보관한다.
3. 모델이 다르면 발송을 멈춘다. 모델 변경을 요청받으면 `action=model`에 해당 세션 ID, 최신 `revision`·`generation`, 모델과 요청 ID를 전달한다. 추가 확인이 필요하면 응답의 확인 조건을 따른다. OpenAI 모델 변경과 전송은 각각 명시적으로 허용된 경우에만 `allow_openai=true`로 진행한다. 임의로 다른 모델을 사용하지 않는다.
4. 결과는 같은 대화의 `view`에서 요청 뒤의 답변과 실행 상태를 확인한다. 전송 결과가 불명확하면 목록과 대화 이력을 먼저 대조한다. 새 대화 생성이나 발송을 반복하지 않는다.

## 독립 작업

`submit_hermes_coding_task`의 현재 입력을 확인하고 `request_identifier_value`와 `coding_prompt_text`를 전달한다. 필요한 경우 `verification_module_names`를 지정한다. 응답의 작업 ID로 `read_hermes_coding_task(job_identifier_value)`를 조회한다. 모델 지정이 지원되지 않으면 지정 모델로 실행됐다고 가정하거나 기본 모델로 접수하지 않는다. 응답 유실 시 기존 요청 ID와 작업 목록을 대조한다. 중복 생성하거나 검증 목적으로 진행 중인 작업을 취소하지 않는다.

두 경로 모두 지시만 요청받으면 접수 상태와 확인 가능한 ID·링크를 안내한다. 결과까지 요청받으면 완료·실패 또는 명확한 차단 사유까지 확인한다.

## 이미지 참조

사용자가 특정 이미지를 직접 참조하도록 했다면 작업 공간에서 해당 파일의 실제 위치를 확인하고, 필요한 경우 사용자 제공 파일을 작업 공간의 일반 파일로 준비한 후 경로를 지시에 명시한다. 이미지 생성·편집은 사용자 요청 범위의 장수와 품질을 지키며, 완료·실패·결과 불명 상태를 구분한다. 결과 불명 시 중복 생성하지 않는다. 출력 이미지는 별도 채택 지시 없이 베이스라인에 등록하지 않는다.

Agent Hub 메시지는 헤르메스 운영 대화에 자동 전달되지 않는다. 헤르메스 세션에 대한 지시를 공유 보드 메시지로 대신하지 않는다.
