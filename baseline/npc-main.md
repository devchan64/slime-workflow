# NPC 제작 원본과 신체 비율 검수

문서 버전: main

NPC의 제작 기준과 신체 비율을 관리한다. 가람편 인물별 배정은 별도 목록에서 확인한다. [조연](npc-supporting/README.md) · [실명 단역](npc-minor-main.md) 공통 원화는 [엑스트라 전용 경로](npc-extras-main.md)에서 찾는다.

[적 NPC 분류](npc-enemy-main.md)에서 익명·실명·주요 인물의 전투 역할과 원화를 확인한다.

## 야외 필드 에셋 제작 기준

야외 전용 시트는 플레이 중 같은 인물을 반복해서 알아봐야 하는 핵심 인물에 우선 배정한다. 실명, 조연 등급, 대사량, 삽화용 전용 원화 보유나 지역 상시 분류만으로 제작을 결정하지 않는다.

1. **사용처 확인** — 작품·장면 ID와 분기별 배치, 반복 방문 가능한 거점, 동행·추적·호위 경로를 확인한다. 한 번의 만남을 나눈 장면, 회상, 대화·삽화만 있는 장면은 반복 배치로 세지 않는다. 후속 등장 구상은 배치 확정까지 보류한다.
2. **외형 선택** — 플레이어와 상시 동료, 재회하거나 지속적으로 상호작용하는 고유 인물은 기존 전용 시트를 먼저 찾는다. 익명 경비·운송인·주민과 반복 출현하는 적은 복색·장비·사용 범위가 맞는 역할별 공용 시트를 우선한다. 특정 인물·에피소드 전용 외형은 다른 배역에 돌려 쓰지 않는다. 일회성 조연은 대화·삽화로 처리할 수 있으면 신규 필드 제작을 보류한다.
3. **필요 동작 확인** — 제자리 배치는 대기만, 실제 이동이 있으면 걷기까지 확인한다. 전투 정지·이동에서 야외 시트를 참조하는 경우도 포함한다. 단발 장면이라도 진행에 필수인 동작을 기존 시트로 표현할 수 없으면 해당 동작과 사유를 별도로 기록한다.
4. **추가 제작 판정** — 인물·별칭과 배우 ID, 재사용 근거, 필요한 동작, 기존 등록과 게임 연결을 대조한다. 연결만 빠졌으면 연결 점검으로 분리하고, 실제로 부족한 동작만 제작 후보로 남긴다. 후보 선정과 제작·채택 승인은 구분한다.

### 가람편 적용 결과

가람편 414개 장면의 야외 연출 19종과 전투 단계 178개에 배정된 인간형 14종, 선택 동료 초보 길드원을 대조했다. 중복을 제외한 31종에서 추가 제작할 핵심 인물은 없다. 증언 생존자(SC0054)와 무장 해제 경비(SC0061)는 제자리 대기만 사용하므로 걷기를 생략한다.

별도 조연·실명 단역 74명 중 야외 배우 연결을 확인하지 못한 57명은 제작 대기열에 넣지 않는다. 예를 들어 태오(SC0412·SC0413)의 호위가 실제 필드 동행으로 구현되면 이동 경로와 고유 식별 필요성을 다시 확인한다.

## 제작 원본 경로

인물 ID마다 제작 원본을 한 곳에 둔다. 이 구분은 제작 자료를 찾는 기준이다. 오픈월드와 각 캐릭터 스토리는 같은 인물의 원본을 함께 사용하고 작품별 역할과 등장 조건을 따로 기록한다.

| 구분 | 원본 경로 | 인물 수 |
|---|---|---:|
| 동행 인물 | [npc-companions/](npc-companions/) | 4 |
| 주요 사건 인물 | [npc-key-figures/](npc-key-figures/README.md) | 7 |
| 지역 인물 | [npc-regional/](npc-regional/) | 13 |
| 길드 대여 동료 | [npc-guild/](npc-guild/README.md) | 1 |
| 조연 | [npc-supporting/](npc-supporting/README.md) · [트레이스편 조연 4명](npc-supporting/README.md#트레이스편) · [페인편 조연 8명](npc-supporting/README.md#페인편) | 26 |
| 실명 단역 · 일반 | [npc-minor/](npc-minor/README.md) · [페인편 일반 단역 5명](npc-minor/README.md#페인편-전용-원화) | 60 |
| 지역 고정 단역 · 상시 검토 | [npc-minor-regular/](npc-minor-regular/README.md) | 14 |
| 지역 고정 단역 · 조건부 | [npc-minor-conditional/](npc-minor-conditional/README.md) | 10 |
| 공용 외형 | [유형별 경로](npc-extras-main.md) | 인물 수에서 제외 |

가람편 실명 단역 60명과 [새녘편 전용 원화](npc-minor/README.md#새녘편-전용-원화) 19명은 모두 전용 원화를 사용한다. [이관 내역](npc-minor-main.md#전용-원화-이관)

페인편의 삽화 전용 NPC 15명은 [주요 사건 인물 2명](npc-key-figures/README.md#페인편), [조연 8명](npc-supporting/README.md#페인편), [일반 단역 5명](npc-minor/README.md#페인편-전용-원화)이다.

각 폴더에서 `<경로명>/manifest.yaml`을 확인한다. 개명한 인물의 경로명은 현재 이름을 따른다. 등록 ID는 매니페스트의 `character_id`를 사용하고 폴더명으로 추정하지 않는다. 다미와 이든의 동작 입력은 실명 단역 폴더에 있다. 이든의 전신 제작 이력은 인물 폴더 안의 four-directions에 둔다. [지역 고정 단역](npc-minor-main.md#지역-고정-단역)은 실명 단역의 하위 분류이며 위 지역 인물에 중복 등록하지 않는다.

## 인물과 배역별 제작 기록

동행·사건·지역 인물과 길드 대여 동료 25명과 필드 동작 기준이 있는 조연 3명, 실명 단역 9명의 제작 기록을 정리했다. 나머지 실명 단역은 [실명 단역 목록](npc-minor-main.md)에서 확인한다.

이름을 누르면 현행 제작 기록이 열린다. 등록 ID와 현재 폴더명이 다른 10명만 괄호에 `등록 ID → 폴더명`을 표시했다.

| 분류 | 인원 | 현재 이름과 경로 |
|---|---:|---|
| 동행 인물 | 4 | [미레](npc-companions/mire/README.md) · [라온](npc-companions/raon/README.md) · [세온](npc-companions/seon/README.md) · [테사](npc-companions/tesa/README.md) |
| 주요 사건 인물 | 7 | [카일](npc-key-figures/kyle/README.md) (`doyun` → `kyle`) · [에드란](npc-key-figures/edran/README.md) · [오르센](npc-key-figures/orsen/README.md) · [사벨](npc-key-figures/sabel/README.md) · [세르크](npc-key-figures/serk/README.md) · [만월](npc-key-figures/manwol/README.md) · [갈피](npc-key-figures/galpi/README.md) |
| 지역 인물 | 13 | [토빈](npc-regional/tobin/README.md) (`damho` → `tobin`) · [키란](npc-regional/kieran/README.md) (`eungyeol` → `kieran`) · [볼커](npc-regional/volker/README.md) (`goram` → `volker`) · [하제](npc-regional/haje/README.md) · [리네](npc-regional/rine/README.md) (`harin` → `rine`) · [이레크](npc-regional/irek/README.md) · [이솔](npc-regional/isol/README.md) · [베라](npc-regional/vera/README.md) (`jiseo` → `vera`) · [나린](npc-regional/narin/README.md) · [로미](npc-regional/romi/README.md) · [시루](npc-regional/siru/README.md) · [니카](npc-regional/nika/README.md) (`suan` → `nika`) · [샛별](npc-regional/saetbyeol/README.md) (`yeonsu` → `saetbyeol`) |
| 조연 | 3 | [유나](npc-supporting/yuna/README.md) · [줄리안](npc-supporting/julian/README.md) (`jiwan` → `julian`) · [마엘](npc-supporting/mael/README.md) |
| 길드 대여 동료 | 1 | [초보 길드원](npc-guild/guild-novice/README.md) |
| 실명 단역 | 9 | [다온](npc-minor-regular/daon/README.md) · [모라](npc-minor-regular/mora/README.md) · [브루노](npc-minor-regular/bruno/README.md) (`mugyeom` → `bruno`) · [로엔](npc-minor-regular/roen/README.md) · [서린](npc-minor-regular/seorin/README.md) · [바르덴](npc-minor-conditional/barden/README.md) · [드렌](npc-minor-conditional/dren/README.md) ·  [다미](npc-minor/dami/README.md) · [이든](npc-minor/eden/README.md) |

## 신체 비율 검수

가람 대비 키는 캐릭터 원장에서 관리한다. 화풍 차이로 [비교 시트](height-comparison/)에서 제외해도 NPC 채택 기록은 유지한다.

정면 전신 높이는 머리카락 아래 추정 정수리에서 신발 밑창까지로 잡았다. 머리 높이는 추정 정수리에서 턱끝까지다. 신발 굽과 머리 모양에 따른 오차가 있다. 폭은 정면 높이의 23%, 49%, 60% 지점에서 본 의상 포함 윤곽이며 순서대로 어깨, 골반, 한쪽 허벅지의 비교 지표다. 치마·앞치마로 다리가 분리되지 않는 지점은 생략했다. 무릎은 보호대나 관절 중심을 육안으로 추정했다. 수치는 해부학적 치수의 확정값이 아니다.

| 인물 | 기준 등신 | 채택본 추정 등신 | 전신·얼굴·전투 및 측정 좌표 |
|---|---:|---:|---|
| 초보 길드원 | 6.4 | 약 6.5 | [채택본](npc-guild/guild-novice/README.md) · [기록](npc-guild/guild-novice/manifest.yaml) |
| 다온 | 6.4 | 6.4 | [채택본](npc-minor-regular/daon/README.md) · [좌표](npc-minor-regular/daon/manifest.yaml) |
| 카일 | 6.7 | 7.3 | [채택본](npc-key-figures/kyle/README.md) |
| 리네 | 6.4 | 6.3 | [채택본](npc-regional/rine/README.md) · [좌표](npc-regional/rine/manifest.yaml) |
| 미레 | 6.7 | 6.5 | [채택본](npc-companions/mire/README.md) · [좌표](npc-companions/mire/manifest.yaml) |
| 모라 | 6.5 | 6.3 | [채택본](npc-minor-regular/mora/README.md) · [좌표](npc-minor-regular/mora/manifest.yaml) |
| 브루노 | 6.4 | 6.3 | [채택본](npc-minor-regular/bruno/README.md) · [좌표](npc-minor-regular/bruno/manifest.yaml) |
| 라온 | 6.4 | 6.4 | [채택본](npc-companions/raon/README.md) · [좌표](npc-companions/raon/manifest.yaml) |
| 로엔 | 6.7 | 6.3 | [채택본](npc-minor-regular/roen/README.md) · [좌표](npc-minor-regular/roen/manifest.yaml) |
| 서린 | 6.7 | 6.4 | [채택본](npc-minor-regular/seorin/README.md) · [좌표](npc-minor-regular/seorin/manifest.yaml) |
| 세르크 | 6.7 | 6.6 | [채택본](npc-key-figures/serk/README.md) · [좌표](npc-key-figures/serk/manifest.yaml) |
| 유나 | 6.7 | 6.6 | [채택본](npc-supporting/yuna/README.md) · [좌표](npc-supporting/yuna/manifest.yaml) |
| 드렌 | 6.4 | 6.4 | [채택본](npc-minor-conditional/dren/README.md) · [좌표](npc-minor-conditional/dren/manifest.yaml) |
| 마엘 | 6.4 | 6.4 | [채택본](npc-supporting/mael/README.md) · [좌표](npc-supporting/mael/manifest.yaml) |
| 오르센 | 6.6 | 6.3 | [채택본](npc-key-figures/orsen/README.md) · [좌표](npc-key-figures/orsen/manifest.yaml) |
| 다미 | 6.7 | 6.7 | [채택본](npc-minor/dami/README.md) · [좌표](npc-minor/dami/manifest.yaml) |
| 토빈 | 6.4 | 6.3 | [채택본](npc-regional/tobin/README.md) · [좌표](npc-regional/tobin/manifest.yaml) |
| 줄리안 | 6.4 | 6.7 | [채택본](npc-supporting/julian/README.md) · [좌표](npc-supporting/julian/manifest.yaml) |
| 이든 | 6.7 | 6.3 | [채택본](npc-minor/eden/README.md) · [좌표](npc-minor/eden/manifest.yaml) |
| 테사 | 6.4 | 6.5 | [채택본](npc-companions/tesa/README.md) · [좌표](npc-companions/tesa/manifest.yaml) |
| 로미 | 6.4 | 6.6 | [채택본](npc-regional/romi/README.md) · [좌표](npc-regional/romi/manifest.yaml) |

## 정면 전신·4방향·대화 초상화 채택

- [베라 main](npc-regional/vera/README.md): 정면 전신과 4방향 채택, 등신 미측정. 대화 초상화 main 채택.
- [키란 main](npc-regional/kieran/README.md): 정면 전신과 4방향 채택, 등신 미측정. 대화 초상화 main 채택.
- [에드란](npc-key-figures/edran/README.md)은 정면 전신·4방향·대화 초상화 v1을 채택했다. 등신은 미측정이며 비율 재검증이 필요하다.
- [사벨](npc-key-figures/sabel/README.md)은 정면 전신·4방향·대화 초상화 v1을 채택했다. 등신과 관절 높이는 미측정이다.
- [하제 v1](npc-regional/haje/README.md)은 정면 전신과 4방향 채택, 정면 7.2등신 추정. 대화 초상화 v1 채택. 발가락 노출 오류 확인.
- [바르덴 v1](npc-minor-conditional/barden/README.md): 정면 전신과 4방향 채택, 등신 미측정. 대화 초상화 v1 채택.
- [시루 v1](npc-regional/siru/README.md): 정면 전신과 4방향 채택, 등신 미측정. 대화 초상화 v1 채택.
- [니카 main](npc-regional/nika/README.md)은 정면 전신·4방향·대화 초상화를 채택했다. 등신은 미측정이며 비율 재검증이 필요하다.
- [샛별 main](npc-regional/saetbyeol/README.md)은 정면 전신과 4방향 채택, 정면 7.3등신 추정. 대화 초상화 main 채택.
- [세온](npc-companions/seon/README.md)은 정면 전신·4방향·대화 초상화와 [양손 조사봉 전투 준비 원화 및 영상 입력본](npc-companions/seon/README.md#전투-무기)을 채택했다. 등신은 미측정이며 비율 재검증이 필요하다.
- [이레크 v1](npc-regional/irek/README.md)은 정면 전신·4방향·대화 초상화를 채택했다. 등신은 미측정이며 비율 재검증이 필요하다.
- [이솔 v1](npc-regional/isol/README.md): 정면 전신 채택, 등신 미측정. 4방향·대화 초상화 v1 채택.
- [나린 v1](npc-regional/narin/README.md): 정면 전신 채택, 등신 미측정. 4방향·대화 초상화 v1 채택.
- [볼커 main](npc-regional/volker/README.md)은 정면 전신·4방향·대화 초상화를 채택했다. 등신은 미측정이다.

## 가람편 대화 초상화

[베라](npc-regional/vera/character-vera-face-front-square-main.png) · [키란](npc-regional/kieran/character-kieran-face-front-square-main.png) · [사벨](npc-key-figures/sabel/character-sabel-face-front-square-v1.png) · [오르센](npc-key-figures/orsen/character-orsen-face-front-square-v1.png) · [테사](npc-companions/tesa/character-tesa-face-front-square-v1.png) · [드렌](npc-minor-conditional/dren/character-dren-face-front-square-v1.png) · [하제](npc-regional/haje/character-haje-face-front-square-v1.png) · [줄리안](npc-supporting/julian/character-julian-face-front-square-main.png) · [니카](npc-regional/nika/character-nika-face-front-square-main.png) · [로미](npc-regional/romi/character-romi-face-front-square-v1.png) · [에드란](npc-key-figures/edran/character-edran-face-front-square-v1.png) · [샛별](npc-regional/saetbyeol/character-saetbyeol-face-front-square-main.png) · [세온](npc-companions/seon/character-seon-face-front-square-v1.png) · [마엘](npc-supporting/mael/character-mael-face-front-square-v1.png) · [이레크](npc-regional/irek/character-irek-face-front-square-v1.png) · [토빈](npc-regional/tobin/character-tobin-face-front-square-main.png) · [이솔](npc-regional/isol/character-isol-face-front-square-v1.png) · [바르덴](npc-minor-conditional/barden/character-barden-face-front-square-v1.png) · [나린](npc-regional/narin/character-narin-face-front-square-v1.png) · [볼커](npc-regional/volker/character-volker-face-front-square-main.png) · [시루](npc-regional/siru/character-siru-face-front-square-v1.png)

## 2026-12-20 재제작 검수와 v1 채택

12월 19일 등록한 야외 대기·걷기 입력 중 12명에 대해 마네킨을 적용한 4방향 원화와 512×768 시작 프레임을 제작했다. 아래 수치는 재제작 당시의 정면 및 사선 추정치다. 테사와 로미는 보정한 후속 채택본의 값이다. 채택 범위는 마지막 열에 표시한다. 미채택 인물은 이전 원장을 유지한다.

| 인물 | 비교 마네킨 | 후보 정면 | 후보 사선 | 상태 |
|---|---|---:|---:|---|
| 토빈 | 중성 기본형 | 6.28 | 6.43 | 전신·필드 v1 채택 |
| 드렌 | 중성 기본형 | 6.40 | 6.48 | 전신·필드 v1 채택 |
| 줄리안 | 중성 기본형 | 6.69 | 6.47 | 전신·필드 v1 채택 |
| 마엘 | 중성 기본형 | 6.37 | 6.46 | 전신·필드 v1 채택 |
| 오르센 | 남성 다부형 | 6.34 | 6.35 | 전신·필드 v1 채택 |
| 로미 | 중성 기본형 | 6.60 | 6.62 | 부분 보정 후 전신·필드 v1 채택 |
| 서린 | 여성 기본형 | 6.40 | 6.40 | 전신·필드 v1 채택 |
| 세르크 | 근육형 남성 | 6.61 | 6.80 | 전신·필드 v1 채택 |
| 테사 | 중성 기본형 | 6.54 | 6.49 | 재생성 후 전신·필드 v1 채택 |
| 이든 | 남성 기본형 | 6.30 | 6.26 | 전신·필드 v1 채택 |
| 브루노 | 운동형 남성 | 6.31 | 6.40 | 필드만 v1 채택 |

추정 정수리와 신발 밑창을 사용했다. 정면은 소수 첫째 자리로 반올림하면 모두 6.3~6.7 범위다. 다미와 이든은 기존 정면 원화가 없어 남성 기본형을 선택했다. 다미와 부상자는 부상 표현을 뺀 v1을 채택했다. 브루노는 기존 정면을 유지하고 필드 입력만 교체했다. 세르크는 사선이 6.80으로 마네킨 사선 6.61보다 약간 높다.

부분 보정 검토 대상도 현재 그림을 v1으로 채택했다. 토빈은 어깨와 팔의 굵기, 줄리안은 어깨폭, 이든은 머리 크기를 다음 보정 시 확인한다.

[전신과 야외 대기 검수 절차](../docs/character-baseline-body-first.md#전신과-야외-대기-검수)에 따라 원화와 사선을 구분한다.

## 스토리 인물 걷기·대기 기준 이미지

대기 자세로 표시한 4명은 원화 오른쪽 걷기 자세에 오류가 있어 왼쪽 대기 자세만 채택했다. 걷기 영상도 대기 자세에서 시작한다.

공통 프레임은 두 동작에 같은 512×768 이미지를 사용한다. 대기만 표시된 인물은 별도 걷기 입력이 없다.

| 인물 | 기준 이미지 | 출처 및 해시 |
|---|---|---|
| 볼커 | [공통](npc-regional/volker/volker-front-right-512x768-main.png) | [기록](npc-regional/volker/goram-front-right-v1.md) |
| 나린 | [공통](npc-regional/narin/narin-front-right-512x768-v1.png) | [기록](npc-regional/narin/narin-front-right-v1.md) |
| 다미 | [공통](npc-minor/dami/dami-front-right-512x768-v1.png) | [기록](npc-minor/dami/manifest.yaml) |
| 다온 | [대기 자세](npc-minor-regular/daon/daon-front-right-512x768-v1.png) | [기록](npc-minor-regular/daon/daon-front-right-v1.md) |
| 토빈 | [공통](npc-regional/tobin/tobin-front-right-512x768-main.png) | [기록](npc-regional/tobin/damho-front-right-v1.md) |
| 카일 | [대기](npc-key-figures/kyle/character-kyle-field-idle-quarter-512x768-main.png) [걷기](npc-key-figures/kyle/character-kyle-field-walk-quarter-512x768-main.png)  | [기록](npc-key-figures/kyle/manifest.yaml) |
| 드렌 | [공통](npc-minor-conditional/dren/dren-front-right-512x768-v1.png) | [기록](npc-minor-conditional/dren/dren-front-right-v1.md) |
| 라온 | [공통](npc-companions/raon/character-raon-field-idle-quarter-512x768-v1.png)  | [기록](npc-companions/raon/manifest.yaml) |
| 로미 | [공통](npc-regional/romi/romi-front-right-512x768-v1.png) | [기록](npc-regional/romi/romi-front-right-v1.md) |
| 로엔 | [대기 자세](npc-minor-regular/roen/roen-front-right-512x768-v1.png) | [기록](npc-minor-regular/roen/roen-front-right-v1.md) |
| 마엘 | [공통](npc-supporting/mael/mael-front-right-512x768-v1.png) | [기록](npc-supporting/mael/mael-front-right-v1.md) |
| 모라 | [대기 자세](npc-minor-regular/mora/mora-front-right-512x768-v1.png) | [기록](npc-minor-regular/mora/mora-front-right-v1.md) |
| 브루노 | [공통](npc-minor-regular/bruno/bruno-front-right-512x768-main.png) | [기록](npc-minor-regular/bruno/mugyeom-front-right-v1.md) |
| 미레 | [공통](npc-companions/mire/character-mire-field-idle-quarter-512x768-v1.png)  | [기록](npc-companions/mire/manifest.yaml) |
| 바르덴 | [공통](npc-minor-conditional/barden/barden-front-right-512x768-v1.png) | [기록](npc-minor-conditional/barden/barden-front-right-v1.md) |
| 사벨 | [공통](npc-key-figures/sabel/sabel-front-right-512x768-v1.png) | [기록](npc-key-figures/sabel/sabel-front-right-v1.md) |
| 서린 | [공통](npc-minor-regular/seorin/seorin-front-right-512x768-v1.png) | [기록](npc-minor-regular/seorin/seorin-front-right-v1.md) |
| 세르크 | [공통](npc-key-figures/serk/serk-front-right-512x768-v1.png) | [기록](npc-key-figures/serk/serk-front-right-v1.md) |
| 세온 | [공통](npc-companions/seon/seon-front-right-512x768-v1.png) | [기록](npc-companions/seon/seon-front-right-v1.md) |
| 니카 | [공통](npc-regional/nika/nika-front-right-512x768-main.png) | [기록](npc-regional/nika/suan-front-right-v1.md) |
| 시루 | [공통](npc-regional/siru/siru-front-right-512x768-v1.png) | [기록](npc-regional/siru/siru-front-right-v1.md) |
| 에드란 | [공통](npc-key-figures/edran/edran-front-right-512x768-v1.png) | [기록](npc-key-figures/edran/edran-front-right-v1.md) |
| 샛별 | [공통](npc-regional/saetbyeol/saetbyeol-front-right-512x768-main.png) | [기록](npc-regional/saetbyeol/yeonsu-front-right-v1.md) |
| 오르센 | [공통](npc-key-figures/orsen/orsen-front-right-512x768-v1.png) | [기록](npc-key-figures/orsen/orsen-front-right-v1.md) |
| 유나 | [대기](npc-supporting/yuna/character-yuna-field-idle-quarter-512x768-v1.png) [걷기](npc-supporting/yuna/character-yuna-field-walk-quarter-512x768-v1.png)  | [기록](npc-supporting/yuna/manifest.yaml) |
| 키란 | [공통](npc-regional/kieran/kieran-front-right-512x768-main.png) | [기록](npc-regional/kieran/eungyeol-front-right-v1.md) |
| 이든 | [공통](npc-minor/eden/eden-front-right-512x768-v1.png) | [기록](npc-minor/eden/eden-front-right-v1.md) |
| 이레크 | [공통](npc-regional/irek/irek-front-right-512x768-v1.png) | [기록](npc-regional/irek/irek-front-right-v1.md) |
| 이솔 | [공통](npc-regional/isol/isol-front-right-512x768-v1.png) | [기록](npc-regional/isol/isol-front-right-v1.md) |
| 베라 | [공통](npc-regional/vera/vera-front-right-512x768-main.png) | [기록](npc-regional/vera/jiseo-front-right-v1.md) |
| 줄리안 | [공통](npc-supporting/julian/julian-front-right-512x768-main.png) | [기록](npc-supporting/julian/julian-front-right-main.md) |
| 테사 | [공통](npc-companions/tesa/tesa-front-right-512x768-v1.png) | [기록](npc-companions/tesa/tesa-front-right-v1.md) |
| 리네 | [대기 자세](npc-regional/rine/rine-front-right-512x768-main.png) | [기록](npc-regional/rine/harin-front-right-v1.md) |
| 하제 | [공통](npc-regional/haje/haje-front-right-512x768-v1.png) | [기록](npc-regional/haje/haje-front-right-v1.md) |

## 가람편 실명 전용 원화

[조연](npc-supporting/README.md) · [실명 단역](npc-minor-main.md)

두 목록의 전용 원화는 같은 인물에게만 사용한다. 배역명과 참조 ID는 유지한다. [서사 등급과 원화 유형](npc-catalog/README.md#서사-등급과-원화-유형)을 따로 확인한다.

제3부의 이전 배치안에서 SC0102·0106의 호위 대역으로 제안한 오웬, SC0105 헬렌의 대역으로 제안한 달래는 재사용 대상에서 제외한다. SC0105에는 헬렌 전용 원화를 사용한다. 호위 대역은 별도로 선정한다.
