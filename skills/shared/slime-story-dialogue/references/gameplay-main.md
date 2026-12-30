# 장면 진행과 분량 검증

문서 버전: main

[진행·편성·산정 기준](../../../../docs/story-editor/gameplay-main.md) · [집필 절차](writing-main.md)

## 실행 조건 조회

대상 작품의 배포본에서 공개 종료 지점과 장면별 대본, 연결 정보, 저장 단계를 확인한다. 첫 진입 조건과 진입 후 행동을 나누어 기록한다. 가람편은 [장면별 진입 조건](https://github.com/devchan64/slime-lore/blob/main/world/character-story/garam/gameplay/scene-triggers-main.md)과 [저장 호환 조건](https://github.com/devchan64/slime-lore/blob/main/world/character-story/garam/gameplay/scene-runtime-contacts.md)을 대조한다.

가람편의 게임 배포본 `slime-server/ledger/story/garam-main.json`에서 `releaseEnd`와 장면별 `script`·`bindings`·`saveSlots`를 대조한다. `slime-workflow` 루트에서 `.venv/bin/python -m scripts.story_review --routes`로 전체 검수 경로를 확인한다. 검수본은 서비스 진입 근거로 쓰지 않는다.

## 필드와 조사

- 조사 수첩에서 첫 응답 전후와 기록 확정 전후에 재개한다. 실제로 읽은 근거, 판단, 다음 발화가 보존되는지 확인한다. 서사 선택에는 정오 판정을 붙이지 않는다.
- 미로에서는 단서를 발견하기 전과 후, 조우에서 돌아온 뒤의 목표를 대조한다. 지형만으로 시야·사거리·계단 연결을 확정하지 않는다. 전투 복귀와 합류에 별도 이동이 필요하면 두 위치를 분리한다.
- 전장 스키마와 고도 이동 규칙을 확인한다. 인간 적의 `attackRange`와 `attackMotion`은 함께 검토하며 시험용 수치를 채택하지 않는다. 실제 승패·도주·복귀, 전원 합류와 엄폐, cue 음원·point 모션을 확인한다.

## 파티 편성

조합을 바꾸면 해당 구간의 대사 위치·전투 참여·다음 인수까지 함께 수정한다.

정원에 도달한 상태에서 필수 동료가 추가되면 합류 대기와 길드 편성 취소·재시도를 확인한다. 고정 동료의 교체는 거절하고 구간이 끝나면 고정을 해제한다. 재접속·전투불능·대여 만료 뒤에도 편성 상태를 대조한다. 전투에 참가하지 않은 인물은 전투와 보상에서 제외한다.

가람편은 [구간별 편성표](https://github.com/devchan64/slime-lore/blob/main/world/character-story/garam/gameplay/party-composition.md)와 실제 출전 인원을 대조한다. 카일의 이탈 전후, 네 명이 모두 고정된 구간의 충돌, 마지막 수송 중 길드 왕복 여부를 확인한다.

## 저장 호환성

변경 전후의 단계·행동·조사·조우 ID를 대조한다. 완료 증거가 부족하면 진행을 추정하거나 기존 완료·보상·선택을 삭제하지 않는다. 복구에 재수행이 필요하면 전투와 보상 중복 방지, 중단·재접속·동시 요청, 후속 장면 진입을 확인한다.

## 분량 재산정

[작품별 장면 수](../../../../docs/story-editor/gameplay-main.md#작품별-장면-수)는 작품 전체의 고유 장면 ID로 검증한다. 한 번의 플레이로 지난 장면 수와 구분한다. [삽화 집계](../../../../docs/story-editor/illustration-main.md#장면당-삽화-표시-구간과-제작-수량)에서는 장면별 경로 최솟값과 작품 평균을 별도로 기록한다.

장면 조건과 행동이 바뀐 구간은 재산정이 필요하다. `slime-workflow` 루트에서 `.venv/bin/python -m scripts.story_review --routes`로 검수본의 화면별 `text`와 `characters`를 확인한다. 분기에 반복되는 화면을 단순 합산하지 않는다. 기존 추정치를 현재 플레이 시간이나 목표 다양성의 검증 근거로 사용하지 않는다.

과거 상세 항목에 붙였던 시간은 승계하거나 비례 배분하지 않는다. 장면 수와 플레이 시간이 같은 비율로 변한다고 가정하지 않는다.

가람편은 [분량 입력과 가정](https://github.com/devchan64/slime-lore/blob/main/world/character-story/garam/gameplay/pacing.md)을 기준으로 삼는다. 부·장·사건별 집계에는 `slime-workflow`에서 `.venv/bin/python -m scripts.story_review --lookup <ID>`로 소속을 조회하고 하위 장면별 `minutes`를 시나리오 순서대로 합산한다. 구성별 분을 먼저 합산한 뒤 시간으로 바꾼다. 반올림은 표시할 때만 한다. 검수 결과와 비교표는 작업공간의 `.qa/`에 둔다.
