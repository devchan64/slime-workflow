---
name: slime-sprite-sheet-registration
description: SLIME 스프라이트 시트를 편집기, 통합 CLI 또는 MCP로 등록하고 에셋 원장과 게임 연결 상태를 확인한다.
---

# 스프라이트 시트 등록

시트 신규 등록, 동작 바인딩 또는 게임 원장 반영을 요청받으면 사용한다. 먼저 대상 저장소의 `AGENTS.md`와 `slime-workflow/docs/management-clients.md`의 스프라이트 신규 등록 부분을 읽고 실제 지원 명령과 입력 계약을 확인한다. GUI·CLI·MCP는 `character-animation`의 `sheet-register`와 공용 게이트웨이를 사용한다. 파일이나 원장만 직접 편집해 등록을 우회하지 않는다.

1. 원본 시트, 캐릭터 또는 몬스터 ID, 동작, 버전, 출처와 사용 권한을 확인한다. 시트 편집기에서 검수할 수 있도록 먼저 원본을 불러오거나 지원되는 편집기 등록 경로로 연결한다. 사용자가 편집기에서 지정하려는 앵커·신체 높이를 앞서 임의 산정하여 게임 바인딩에 반영하지 않는다. 실제 프레임 순서·개수와 빈 셀을 구분하고, 편집기에서 크롭·프레임별 앵커·신체 기준 높이·방향·재생 속도를 확인한다. 베이스라인은 별도 지시 없이 크롭하거나 크기를 바꾸지 않는다. 에셋 검색에서 기존 버전을 먼저 확인한다. 기존 시트 좌표를 수정할 때는 원본 갱신 검토 후 원본에 저장(`sheet-update`)하고 신규 등록 단계는 건너뛴다. 로컬 PNG 열기와 내보내기는 DB에 저장되지 않는다.
2. 동료는 `sheet-register`에 `{"companionPreview":"대상ID","action":"동작"}`을 보내 현재 바인딩을 조회한다. 조회된 `binding`을 등록 요청의 `expectedBinding`에 그대로 넣는다. 신규 공격 바인딩의 결과는 `null`일 수 있다. 바인딩 충돌이나 대기 중인 원장 반영이 있으면 상태를 다시 확인하고 충돌을 해소하기 전 덮어쓰지 않는다.
3. CLI는 `python3 tools/manager.py command character-animation sheet-register --payload-file 요청.json`, MCP는 제공되는 통합 관리 명령 도구에 `service: character-animation`, `command: sheet-register`와 같은 요청 객체를 전달한다. 이 명령은 편집기용 임시 연결이 아니라 게임 바인딩과 원장 반영까지 요청하므로, 사용자가 편집기에서 앵커·높이를 정하려는 단계에는 실행하지 않는다. 동료 요청은 `companion`, `action`, `version`, `source`, `rightsConfirmed`, `referenceBodyHeight`, `expectedBinding`, `payload`와 검수를 마친 경우에만 `alignmentReviewed: true`를 포함한다. `payload`는 현재 `sheet-export` 계약에 맞는 이미지와 실제 프레임 좌표·앵커 및 열 수를 담는다. 사용자가 확정하지 않은 권한이나 출처를 만들어 내지 않는다. 입력 파일에는 원본 바깥 경로의 자료를 임의로 이동하거나 삭제하지 않는다.
4. 등록 응답의 파일 경로와 메타데이터, 프레임 수·순서·앵커·재생 설정을 확인한다. 저장 응답 후 에셋 워커의 `sprite-ready.json` 인도 처리와 DB의 대상 버전·좌표·바인딩을 확인한다. 인도 기록을 수동 삭제하지 않는다. `/internal/v1/content/status`의 `tableLedger` 발행 대기·오류와 발행 원장의 대상 변경을 확인한다. 원장 발행 결과와 바인딩, 프런트엔드 에셋 준비 및 관련 검사를 확인한 범위만 완료로 보고한다. 응답 유실이나 실패가 불명확하면 등록 파일과 작업·원장 상태를 확인하고 중복 등록하지 않는다. 기존 불변 버전을 덮어쓰지 않는다.

현재 동료 등록은 대기·걷기를 스토리 바인딩에, 공격을 전투 바인딩에 연결한다. 코드가 고정하는 방향과 반복 설정이 요청한 동작에 맞는지 등록 전에 확인하고, 맞지 않거나 미지원이면 기능을 확장하거나 제한을 알린다. 브라우저 확인은 작업공간의 사전 승인 규칙과 사용자가 승인한 범위를 따른다.
