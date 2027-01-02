# 새녘 제작 베이스라인

문서 버전: main

[4방향 전신 채택본](mimyeong-four-directions-main.png)은 야외 활동복 r5를 그대로 사용한다. 위쪽은 정면과 우측 사선, 아래쪽은 우측 측면과 후면이다. 네 방향 모두 상아색 빗과 옷자락의 천체 자수를 유지하고 기록 가방은 본인 오른쪽 허리에 둔다.

[플레이어 6인 신장 비교](../../height-comparison/player-height-main.png)

설정 키는 165cm다. 정면에서 쪽머리와 빗을 제외한 정수리를 Y 44px로 추정했다. 턱끝 123px, 밑창 599px를 기준으로 약 7.03등신이다. 정수리 추정 위치에 따라 값이 달라지므로 작화에는 r5의 비율을 우선한다.

정면 머리 너비는 잔머리를 포함해 r3에서 73px, r4에서 92px였다. r5는 두 검수본의 중간인 83px다.

[제작 기록](manifest.yaml) · 이전 채택본 r2 · r2 신장 비교

## 코스튬용 공통 동작

[기본 복장 사방도](saenyeok-outfit-four-directions-main.png)는 r27.1 채택본이다. 짙은 회색 민소매와 반바지, 맨손과 맨발, 쪽머리와 상아색 빗을 유지한다. 야외 대기·걷기·휴식은 우측 상단 사선을 공통으로 사용한다. 야외 활동복과 기록 가방은 코스튬 파생 단계에서 적용한다.

[야외 대기 main](sprite-sheets/saenyeok-idle-front-right-28frames-main.png)은 r27.1 채택본이다. 512×768px 셀 28개를 7열×4행으로 배치하고 12fps로 반복한다. 원본 배경과 그림자를 유지한다.

[야외 걷기 main](sprite-sheets/saenyeok-walk-front-right-20frames-main.png)은 r27.1 채택본이다. 원본 38~76번에서 두 프레임 간격으로 선정한 512×768px 셀 20개를 5열×4행으로 배치하고 12fps로 반복한다. 원본 배경과 그림자를 유지한다.

[야외 휴식 main](sprite-sheets/saenyeok-rest-front-right-56frames-main.png)은 r27.1 채택본이다. 원본 6~116번에서 두 프레임 간격으로 선정한 512×768px 셀 56개를 8열×7행으로 배치했다. 원본 배경과 그림자를 유지하고 앉기부터 일어서기까지 12fps로 한 번 재생한다.

## 양손 스태프 전투 원화

기본 복장 r27.3을 채택했다. 오른쪽을 바라보고 두 발에 체중을 고르게 싣는다. 어깨를 내리고 오른손은 허벅지 옆에서 봉 뒤쪽을 잡고 왼손은 앞쪽을 받친다. 밝은 눈금 세 줄이 있는 봉 끝이 전방을 향한다.

[준비와 피격](saenyeok-staff-ready-hurt-right-main.png)은 768×768 시작 원화를 공유한다. [공격](saenyeok-staff-attack-right-main.png)은 같은 원화에 위 224px, 오른쪽 256px, 아래 32px 여백을 더한 1024×1024 입력이다.

## 양손 스태프 전투 동작 시트

기본 복장 r27.1 두 시트를 채택했다. 원본 배경과 그림자를 유지한 768×768px 셀을 12fps로 재생한다. 시작 자세에서 양발의 가로 중심과 발바닥 하단을 기준으로 두 동작의 앵커를 (375, 705)에 고정했다.

- [전투 준비 main](sprite-sheets/saenyeok-staff-ready-right-28frames-main.png) · 28프레임 · 7열×4행 · 반복
- [피격 main](sprite-sheets/saenyeok-staff-hurt-right-20frames-main.png) · 20프레임 · 5열×4행 · 단발

[베이스라인 원장](../../../ledger/baselines/player-mimyeong.yaml)에 영상 작업 ID와 원본 프레임 번호를 기록했다.
