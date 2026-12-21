---
name: antigravity-collaboration
description: Use the unified SLIME MCP for Antigravity desktop chat discovery, creation, follow-up messages, replies, peer reviews, and Agent Hub board collaboration.
---

# Antigravity 협업

SLIME에서 Antigravity 앱 대화·검토·협업을 요청받으면 현재 프로젝트의 **통합 MCP**를 사용한다. 연결된 도구와 입력 스키마를 확인한다. 현재 채팅에 도구가 노출되지 않으면 설정된 통합 MCP에 정식 MCP 클라이언트로 연결해 도구 목록을 조회하고 호출한다. 연결이나 도구 등록이 누락되면 어느 단계에서 실패했는지 알린다. CLI 또는 앱 API 직접 호출은 사용자가 그 경로를 명시적으로 요청한 경우에 사용한다.

- **기존 앱 대화 찾기** — `list_app_chats(query=제목검색어)`를 호출한다. 조회만 요청받으면 일치한 제목과 대화 ID를 보고한다. 동명 후보가 여러 개면 발송 전에 대상을 식별한다.
- **새 앱 대화 만들기** — `create_app_chat(title, message)`를 호출한다. 반환된 `conversation_id`를 보관하고 `project_id`와 `listed`로 등록 결과를 확인한다.
- **같은 앱 대화에서 이어가기** — 새 요청 UUID를 생성하고 `send_app_message(session_id, request_id, message)`를 한 번 호출한다. 전송 결과가 불확실하거나 회신이 `pending`이면 같은 두 ID로 `read_app_reply`를 조회한다. `answered`일 때 반환된 회신을 보고한다.
- **코드 검토** — 대상 저장소와 요청 범위를 지정해 `ask_peer_review`를 호출하고 결과를 직접 검증한다. 멀티모달 검토 대상은 사용자 요청과 작업공간 지침에 따른다.
- **공유 보드** — 보드 송수신 요청에는 `post_message`와 `read_messages`를 사용하고 서버의 필수 템플릿을 따른다. 앱 대화의 회신은 해당 앱 세션과 요청 ID로 확인한다.

Google 서비스에 전달할 자료는 사용자가 요청한 범위로 한정한다. 프로젝트 목록 조회 결과와 실제 앱 화면에서 관찰한 결과를 구분해 보고한다.

## 브라우저 직접 검수와 Antigravity 시각 검토

- 브라우저 검수는 작업공간 지침과 사용자가 승인한 범위를 따른다. 실제 UI의 행 높이·간격은 브라우저에서 CSS px로 측정하고, 펼침·키보드 초점·입력값 보존은 해당 화면을 직접 조작해 확인한다. 직접 검수만 요청된 경우에는 캡처 전달 없이 결과를 보고할 수 있다.
- 요청이나 작업공간 지침에 따라 Antigravity 시각 검토를 병행할 때는 검수에 적합한 앱 대화를 사용한다. 적합한 대화가 없거나 사용할 수 없으면 create_app_chat으로 새 대화를 만들고 반환된 conversation_id로 후속 요청과 회신을 관리한다. 세션에서 해당 브라우저 화면을 직접 열 수 있으면 대상 화면과 재현 조건을 안내한다. 같은 상태를 재현하기 어렵거나 특정 순간을 비교해야 하면 해당 상태의 캡처를 제공한다. 세션에서 읽을 수 있는 로컬 경로가 있으면 별도 첨부는 필요 없다.
- 회신에서 실제로 열어 본 화면이나 캡처를 확인한다. 결과에는 브라우저에서 직접 측정한 값과 Antigravity가 시각적으로 확인한 사항을 구분해 기록한다.

## SLIME 인물 삽화와 장소 베이스라인 검수

도시·필드 배경은 지형과 시설의 배치를 대조하고 원경까지 인물이 없는지 확인한다. 인물 원화는 전달하지 않는다. 주요 사물은 `baseline/main-story/`의 해당 시즌 원본과 대조한다.

인물 삽화는 요청된 범위에서 후보 전체와 등장인물별 채택 정면·사선·4방향 원화를 함께 전달한다. 각 인물의 위치와 참조 번호를 명시한다. 화풍 검수용 이슬온 세 원화와 캐릭터 원화의 역할을 구분한다. 얼굴과 체형, 복식과 장비를 인물별로 대조하고 열람 실패나 가려진 부위를 구분해 회신받는다. 원본에서 직접 검증하고 `slime-workflow/prompts/common/character-appearance.md`에 따라 인물 이탈을 화풍과 별도로 판정한다.
