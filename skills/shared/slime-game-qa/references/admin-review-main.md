# 관리자 재현과 복구 (main)

공통 QA의 목적별 기준을 적용한다. 상태 변경 전 원래 진행과 복구 가능 여부를 확인한다. 관리자 메뉴 자체를 검수할 때는 해당 메뉴를 직접 사용한다.

## CLI·MCP로 검수 준비와 복구 (main)

브라우저 검수 승인 범위를 먼저 확인한다.

1. `list_management_gateway_commands(service="game-admin")`으로 지원 여부를 확인한다. `execute_management_gateway_command`의 service는 `game-admin`, command는 아래 명령명, payload는 JSON 객체다. 기존 MCP가 서비스를 모르면 같은 게이트웨이의 CLI를 사용한다. `slime-workflow`에서 `.venv/bin/python tools/manager.py command game-admin review-ready`로 시작한다.
2. `review-status`에 선택한 번호 계정을 전달한다. 예시는 `{"account":"test09"}`다. `after`의 active, mapId, position, hp, maxHp, fp, sceneId, step, replayActive, battle을 기록한다. MCP 응답은 result 아래에 있다. 접속 중에는 조회만 가능하다. 다른 사용자의 세션을 대체하지 않는다. 기존 검수 재생이 있다면 무관한 재생을 덮거나 복구하지 않는다.

3. 창고 전투는 [가람편 재현 조건](garam-qa-main.md#창고-전투-재현)을 확인한다. 다른 편에는 해당 프리셋을 쓰지 않는다.
4. 개별 명령은 계정 외에 `review-map`은 mapId, `review-health`는 hp, `review-story`는 sceneId와 화면 기준 step(1부터), `review-flee`는 최신 battleId를 받는다. `review-heal`과 `review-restore`는 계정만 받는다. CLI에서는 --map-id, --scene-id, --battle-id로 쓴다. 도주는 실제 손실 규칙이 적용된다. 파티·조우 준비·전투 잠금은 게임 규칙을 따른다.
5. 서버 재기동 검수를 요청받은 경우에만 `review-restart`에 `{"confirm":"restart-local-game"}`을 전달한다. 같은 탭에서 중단 안내, 입력 잠금, 자동 복구, 전후 라운드·HP·AP·행동 이력과 다음 명령 처리를 대조한다. 중단 화면을 보려면 CLI를 비동기로 실행하고 완료 결과까지 회수한다. 브라우저 로그인 중 별도의 검수 로그인이나 프리셋으로 전투를 재생성하지 않는다.
6. 명령 실패나 시간 초과 시 `review-ready`와 `review-status`를 다시 조회한다. 프리셋은 여러 명령이 순서대로 적용된다. 작업 ID로 `slime-workflow/.local/game-admin/history.jsonl`을 확인하고 성공한 변경을 중복 실행하지 않는다. 게임에서 로그아웃한 후 이번에 시작한 재생만 `review-restore`로 복구한다. 맵과 HP는 별도 대조하고 좌표·FP·전투 결과 등 남은 차이를 보고한다.

## 게임 내 관리자 메뉴로 검수 시작과 복구

1. 계정, 맵과 좌표, HP, 스토리 장면과 진행 단계, 기존 검수 재생 여부를 기록한다. 직접 DB 수정, 캐릭터 초기화, 계정 권한 변경은 일반 검수 승인에 포함되지 않는다.
2. 플레이어 선택 화면에서 조작이 잠겨 있으면 월드 입장 후 ‘메뉴 → 관리자 메뉴 → 최신 상태 조회’를 사용한다. 전투·조우 준비·파티 등 화면에 표시된 제한을 확인한다. 필요하면 HP와 목적지 맵을 설정한다. 맵 이동 후 필드로 전환되면 메뉴를 다시 연다.
3. ‘캐릭터 스토리 진행 위치 변경’에서 장면과 단계를 선택하고 ‘선택한 단계로 이동’을 누른다. ‘현재 진행’으로 적용 결과를 확인한다. 가람편은 단계 변경과 맵 이동을 따로 확인한다. 트레이스편은 장면의 1단계를 선택하면 해당 맵의 지정 좌표 또는 시작 위치로 이동한다. 화면의 단계 번호는 1부터, 서버의 `beatIndex`는 0부터 센다.
4. 이번 검수에서 시작한 재생은 ‘원래 스토리 복구’로 종료하고 기존 진행과 대조한다. 맵·HP 등 복구 가능한 임시 변경은 따로 되돌린다. 전투 결과, 이동 비용, 소모품 등 남은 변화와 복구하지 못한 항목을 보고한다.

## 관리자 보정으로 승리 후 장면 재현

[승리 후 장면 재현](battle-play-main.md#관리자-보정으로-승리-후-장면-재현)은 일반 플레이에서 제외한다.
