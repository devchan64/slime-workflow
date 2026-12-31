# 가람 기준 자료

가람의 키는 **160cm**다. [키 비교 시트](../../height-comparison/height-01.png)에서는 라이트아머 정면을 100% 기준으로 사용한다.

[플레이어 6인 신장 비교](../../height-comparison/player-height-main.png)

동작별 베이스라인은 [스프라이트 시트 폴더](sprite-sheets/)에 보관한다. PNG 원본은 이 폴더에 두고 프레임 좌표와 재생 설정은 [가람 베이스라인 원장](../../../ledger/baselines/player-garam.yaml)에서 함께 관리한다.

버클러가 포함된 자세 자료는 과거 생성 기록으로 보존하며 현행 전투 에셋의 기준으로 사용하지 않는다.

## 코스튬용 공통 동작

[기본 복장 사방도](garam-outfit-four-directions-v1.png)와 [롱소드 준비 자세](garam-longsword-combat-side-main.png)의 회갈색 짧은 민소매 상의, 짙은 갈색 반바지, 맨손과 맨발을 유지한다. 라이트아머와 풀플레이트는 [코스튬별 파생 단계](../../../docs/character-baseline-body-first.md#플레이어-코스튬용-공통-동작)에서 입힌다. 아래 삽화용 건틀릿은 공통 동작에 추가하지 않는다.

롱소드는 왼쪽을 향한 제작 원화에서 가람 본인의 오른손이 가드 바로 아래, 왼손이 손잡이 끝에 있어야 한다. 기존 입력도 어깨부터 손목까지 따라가며 확인한다.

[전투 액션 렌더링](../../../docs/character-baseline-body-first.md#전투-액션-렌더링용-모션)에서 예약은 연출하지 않는다. 흘리기는 발동 동작만 제작한다. 폐기한 돌려베기·칼 빼어 베기·검끝 겨누기는 영상·시트·코스튬 제작 대상에서 제외한다.

| 롱소드 액션 | 모션 사용 기준 |
|---|---|
| 방어 | 해당 코스튬의 전투 준비 시트를 그대로 사용한다. 방어 전용 원화·영상·시트는 만들지 않는다. |
| 흘리기 | 상대 검을 짧게 바깥으로 쳐내고 방어선이 열리는 즉시 한 번 사선으로 되벤다. 반격을 시작한 뒤 상대가 물러난다. |

## 가람편 삽화의 손 장비

가람의 기본 손 장비는 라이트아머 사방도에 그려진 **두꺼운 갈색 가죽 건틀릿**이다. 손가락 끝과 손등을 감싸는 가죽은 손을 구부려도 두께가 보이고, 손목 위까지 올라오는 넓은 통은 형태를 유지한다. 얇은 장갑에 버클만 붙인 형태는 반려한다. [라이트아머 사방도 원화](garam-light-armor-four-directions-v1.png)를 생성 입력에 직접 첨부하고 통의 길이와 폭, 두 줄의 간격을 대조한다. 손목 쪽과 소매 쪽에 각각 버클 하나가 보이도록 한다. 손목에 두 줄을 몰아 그리거나 가려진 버클을 보이게 하려고 팔에 띠를 추가하지 않는다. 긴소매를 걷지 않고 건틀릿 안으로 넣는다. 일반 가죽 장갑이나 손목 보호대로 대체하거나 팔에 별도 가죽띠와 버클을 더하지 않는다.

필기·세밀한 선 긋기·작은 부품 조작처럼 손끝의 정밀한 움직임이 필요한 작업은 시작 전에 작업하는 손의 건틀릿을 벗는다. 양손으로 정밀하게 다루면 양쪽 모두 벗는다. 종이를 받치기만 하는 반대손은 착용을 유지할 수 있다. 맨손은 긴소매 끝에서 손목과 손끝까지 맨살로 그린다. 작업 전후에는 어느 손에서 벗었는지, 벗은 건틀릿을 둔 곳과 다시 착용하는 시점을 이어서 확인한다.

## 외형과 시작 자세

- 중성형 6.4등신 마네킨 기준 정식 채택본 · [가람 전신 8방향](garam-eight-directions-v1.png) · [가람 기본복장 4방향](garam-outfit-four-directions-v1.png)
- [가람 롱소드 시작 원화 main](garam-longsword-combat-side-main.png) · 왼쪽 정측면 1024×1024 · [반전 출처와 5종 영상 입력 기록](garam-longsword-combat-side-main.yaml)
- 이전 자료 · [경계 자세](garam-longsword-combat-side-v1.png) · [생성 기록](garam-longsword-combat-side-v1.yaml) · [768×768 준비 자세](garam-longsword-combat-side-768x768-v1.png) · [변환 기록](garam-longsword-combat-side-768x768-v1.yaml)
- [가람 맨손 복싱 준비 자세](garam-boxing-ready-right-v1.png) · 오른쪽 방향
- 이전 자료 · [가람 롱소드 전투 시작 프레임](garam-longsword-combat-left-1280x1024-v1.png) · 왼쪽 방향, 1280×1024

## 야외 필드

- 가람 오른쪽 앞 제자리 대기 · 12fps, 28프레임 · [대기 시트](sprite-sheets/idle-front-right-28frames-v1.png)
- 가람 오른쪽 앞 제자리 걷기 · 12fps, 13프레임 반복, 5열 · [걷기 시트](sprite-sheets/garam-walk-front-right-13frames-v1.png)
- [가람 휴식 45프레임 v1](sprite-sheets/garam-rest-front-right-60frames-v1.png) · 기본복장 오른쪽 앞, 512×768px, 9열×5행, 12fps, 3.75초 반복. 마지막 두 프레임의 자세를 보정했다. 기존 링크 호환을 위해 파일명의 60frames를 유지한다.

## 전투 액션

- [가람 복싱 원투 v1](sprite-sheets/garam-boxing-one-two-right-12fps-v1.png) · r2 조정본 채택 · 오른쪽 방향, 20프레임, 12fps·1배속, 4열×5행.
- 가람 롱소드 전투 준비 v1 · 12fps, 28프레임 반복, 768×768 · [준비 시트](sprite-sheets/garam-longsword-ready-right-28frames-v1.png)
- [가람 롱소드 흘리기 main](sprite-sheets/garam-longsword-parry-left-28frames-main.png) · r1 채택 · 왼쪽, 28프레임, 12fps 단발, 1024×1024px, 7열×4행. r20의 배경을 흰색으로 통일하고 발밑 그림자를 제거했다.
- [가람 롱소드 피격 main](sprite-sheets/garam-longsword-hurt-right-12frames-main.png) · r4 개선본 채택 · 오른쪽, 12프레임, 12fps 단발, 768×768px, 4열×3행.
- [가람 롱소드 강격 main](sprite-sheets/garam-longsword-strong-strike-right-42frames-main.png) · r1 최적화본 채택 · 오른쪽, 42프레임, 12fps 단발, 1024×1024px, 7열×6행. 원본 11~93번에서 2프레임 간격으로 추출했다.
- [가람 롱소드 강베기 main](sprite-sheets/garam-longsword-heavy-slash-right-28frames-main.png) · r1 압축본 채택 · 오른쪽, 28프레임, 12fps 단발, 1024×1024px, 7열×4행. 원본 19·20번 검끝 보정 유지(7·8번).
- [가람 롱소드 틈새 찌르기 v1](sprite-sheets/garam-longsword-thrust-right-56frames-v1.png) · 오른쪽, 56프레임, 24fps, 1배속 단발, 1024×768px, 8열×7행. 모션 영역 중앙 정렬.
- [가람 롱소드 전진 올려베기 v1](sprite-sheets/garam-longsword-rising-slash-right-37frames-v1.png) · 오른쪽, 37프레임, 12fps, 1배속 단발, 1024×1024px, 8열×5행. 24fps 원본 `2026-12-19_21-50-19-b95bac16`에서 1~73번 홀수 프레임을 원본 크기와 여백 그대로 수록했다.
- [가람 롱소드 밀치기 main](sprite-sheets/garam-longsword-push-kick-right-22frames-main.png) · r1 최적화본 채택 · 오른쪽, 22프레임, 12fps, 1.83초 단발, 768×1024px, 11열×2행. 기존 2·13번 제외, 14번 최대 타점 유지.
- 가람 롱소드 전진·베기·복귀 v1 · 12fps, 36프레임, 1024×1024 공통 크롭 · [베기 시트](sprite-sheets/garam-longsword-slash-return-left-36frames-v1.png). 이전 4쪽 시트는 작업 트리에서 삭제했으며 기존 게임 에셋의 출처는 Git 이력으로 보존한다.

## 초상화와 의상

- [가람 정면 대화 초상화](garam-face-front-v1.png) · [생성 기록](garam-face-front-v1.yaml): 채택된 8방향 시트의 정면 얼굴을 기준으로 생성했다.
- [가람 라이트아머 4방향 복장](garam-light-armor-four-directions-v1.png) · [등록 기록](garam-light-armor-four-directions-v1.yaml): 가슴·복부 가죽 갑옷, 셔츠, 긴바지, 가죽 건틀릿과 부츠를 갖춘 사용자 지정 복장 기준. 체형 비율의 정밀 검수는 필요하다.
- [가람 풀플레이트 아머 4방향 복장](garam-full-plate-armor-four-directions-v1.png) · [등록 기록](garam-full-plate-armor-four-directions-v1.yaml): 가죽 속갑옷 위에 성형 가죽 보호판을 겹치고 금속 버클로 결합한 사용자 지정 복장 기준. 헬멧·끈 결합은 제외하며 원본 체형 일치와 동작 시 관절 간섭은 정밀 검수가 필요하다.

## 원장 미등록 자료

[가람 라이트아머 휴식 21프레임](sprite-sheets/garam-light-armor-rest-front-right-21frames-v1.png)은 시트 편집기 원장에 등록되지 않은 보관본이다.

기준 자료 등록은 생성기의 기본 입력이나 게임 에셋을 자동으로 변경하지 않는다.

과거 쇼트소드 480p 자세와 허수아비 동작 자료는 현재 저장소에 포함되어 있지 않다.
