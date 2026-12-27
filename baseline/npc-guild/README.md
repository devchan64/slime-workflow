# 길드 대여 동료

문서 버전: main

## 초보 길드원

[초보 길드원](guild-novice/README.md)은 길드에서 편성하는 대여 동료다. 가람편 익명 화자 배정표에는 포함하지 않는다. [4방향 전신과 창 전투 준비 자세](guild-novice/manifest.yaml)를 유지한다.

- 서버의 `slime-server/ledger/party/guild-novice.yaml`은 후보 ID `guild:novice`를 정의한다. `app/loan_formation.py`에서 편성 조건을 확인한다.
- `slime-assets/ledger/actors/companion-guild-novice.yaml`에는 대기·걷기·전투 준비·공격·피격 5종이 등록되어 있다. 제작 ID는 `guild-novice`다.

신규 제작은 이 경로를 사용한다. 이전 등록 경로에는 에셋 원장이 참조하는 이미지 링크만 유지한다. [NPC 색인](../npc-main.md)
