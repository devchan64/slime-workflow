# 트레이스 제작 베이스라인

문서 버전: main

## 사냥복

[사냥복 사방도](trace-four-directions-main.png) · r5 채택

위쪽은 정면과 우측 사선, 아래쪽은 우측 측면과 후면이다. 본인 왼쪽 허리에 채집 주머니를, 오른쪽에 도구집과 줄을 찬다. 양쪽 장화 바깥에는 주황색 버클 끈을 두 개씩 단다.

[플레이어 6인 신장 비교](../../height-comparison/player-height-main.png)

트레이스는 28세, 키 157cm이며 목표 비율은 6.4등신이다. 정면에서 곱슬머리 안쪽의 정수리를 추정해 밑창까지 측정한 결과는 약 6.41등신이다.

[제작 기록](manifest.yaml) · 표정·장면별 원화와 검수 이력

## 전투 원화

트레이스의 주무기는 사냥창이다. 기본 복장 사방도의 오른쪽 정측면을 기준으로 오른손은 창대 뒤쪽, 왼손은 앞쪽을 잡는다. 창끝과 창대 끝이 모두 보이게 그린다. 사냥용 단검은 보조무기로 둔다.

[준비와 피격](trace-spear-ready-hurt-right-main.png)은 768×768 시작 원화를 공유한다. [공격](trace-spear-attack-right-main.png)은 인물과 창의 크기를 유지한 채 오른쪽과 위쪽으로 여백을 늘린 1024×1024 입력을 쓴다. 공통 동작 검수 후 사냥복을 입힌다.

## 코스튬용 공통 동작

[기본 복장 사방도](trace-outfit-four-directions-main.png)

회갈색 민소매와 짙은 갈색 반바지를 입고 맨손과 맨발로 공통 동작을 제작한다. 사냥복과 장비는 [코스튬 파생 단계](../../../docs/character-baseline-body-first.md#플레이어-코스튬용-공통-동작)에서 적용한다.

## 대화 초상화

[사냥복 정면 초상화](trace-portrait-main.png) · trace-portrait-r1 승인본. 공용 대화창에서 트레이스가 발화할 때 사용한다.

## 야외 동작 시트

r27.3 채택. 기본 복장 우측 사선이며 512×768px 원본 셀의 배경과 그림자를 유지한다. 24fps 원본에서 두 프레임 간격으로 선정해 12fps로 재생한다.

- [대기 main](sprite-sheets/trace-idle-front-right-28frames-main.png) · 28프레임 · 7열×4행 · 반복
- [걷기 main](sprite-sheets/trace-walk-front-right-20frames-main.png) · 20프레임 · 5열×4행 · 반복
- [휴식 main](sprite-sheets/trace-rest-front-right-48frames-main.png) · 48프레임 · 8열×6행 · 앉기부터 일어서기까지 단발

## 사냥창 전투 동작 시트

기본 복장 우측 자세를 사냥복 편집의 기준으로 사용한다. 원본 배경과 그림자를 유지하고 12fps로 재생한다. 각 시트의 원본 작업과 입력 해시, 프레임 순서는 [트레이스 원장](../../../ledger/baselines/player-trace.yaml)에 기록한다.

- [준비 main](sprite-sheets/trace-spear-ready-right-28frames-main.png) · r27.1 · 768×768 · 28프레임 · 반복
- [공격 전진 찌르기 main](sprite-sheets/trace-spear-attack-right-24frames-main.png) · r27.2 · 1024×1024 · 24프레임 · 단발
- [피격 main](sprite-sheets/trace-spear-hurt-right-20frames-main.png) · r27.1 · 768×768 · 20프레임 · 단발

공격 영상은 창의 이동 여백을 확보하기 위해 시작 원화에서 인물을 왼쪽 14px, 위쪽 26px 옮긴 입력을 사용했다. 창 끝부분이 화면 밖으로 나간 구간은 시트에서 제외했다.
