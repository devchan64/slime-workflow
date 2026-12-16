# 전투필드 배경 제작과 교체

[전투필드 생성 규칙](battlefield-generation.md)에서 지형을 정한 뒤 [지역별 기준 그림](../../baseline/field/README.md)으로 식생과 색을 확인한다. 같은 야외 맵에서 시작한 전투는 전투판 번호와 관계없이 같은 배경을 쓴다.

| 용도 | slime-assets 원본 | 선택 기준 |
|---|---|---|
| 전술 이동과 지형 표시 | `assets/backgrounds/battlefield/<mapId>-<version>.png` | 안개 호수 v2, 나머지 v1 |
| 공격·회복 연출과 스프라이트 편집기 | `assets/backgrounds/battle/<imageId>-v1.png` | 맵 ID와 동일하되 푸른 숲은 `forest-clearing` |

## 작업 순서

1. `assets/maps/field_tiles/index.yaml`에서 맵 ID를, `assets/maps/map_names/<mapId>.yaml`에서 한국어 이름을 확인한다. 아래 표의 지형 단서로 주변부를 구성한다.
2. 가로 2:1 PNG 한 장을 제작한다. 80×40 마름모 타일에 맞춰 수평선에서 아래로 약 30°, 방위각 45°의 평행 투영을 목표로 한다. 지면이 네 변까지 이어지게 하고 하늘, 지평선, 격자, 글자, 캐릭터를 제외한다.
3. 원본을 축소해 위아래의 사물 크기와 바닥 방향을 비교한다. 중앙은 타일에 가려지므로 물가·수목·석단 등은 외곽에서 읽혀야 한다. 게임은 배경을 전투판 중앙에 맞추고 가로 1.15배, 세로 1.35배 여유 중 큰 배율을 적용하며 불투명도는 50%다. 원본 검수와 실제 화면 검수 결과를 구분한다.
4. 채택본을 필드 경로에 넣고 `asset-registry.yaml`에 `image.backgrounds.battlefield.<mapId>-<version>`, 버전, 경로, 이름, 실제 너비·높이, SHA-256, 출처와 원본 파일명을 기록한다. 기존 버전을 교체할 때는 새 버전을 만들고 아래 로더와 테스트의 파일 패턴 및 텍스처 키도 갱신한다.
5. `slime-frontend/src/game/battle/actionEffects.ts`에서 필드와 액션 파일을 따로 읽는다. 필드 전용 파일이 없으면 액션 배경을 사용한다. 양쪽에 없는 ID는 기본 숲을 쓴다. `MainScene.ts`의 지형은 terrain, 액션 연출은 action 키를 사용한다.
6. 형제 저장소에 slime-assets가 있는 개발 환경에서 slime-frontend를 작업 디렉터리로 하여 아래 명령을 실행한다. 목록 전체의 선택 경로, 기본 숲 예외, 미등록 ID, 등록부와 PNG의 크기·해시 및 중복 여부를 확인한다. 새 필드를 추가하면 표도 함께 갱신한다.

```sh
node --test tests/battle-background-catalog.test.mjs
node_modules/.bin/tsc -p tsconfig.app.json --noEmit
```

## 맵별 제작 기준

| 지역 | 맵 ID | 외곽 지형과 색 |
|---|---|---|
| 푸른 숲 | `grove` | 활엽수와 양치류, 풀밭 |
| 잿빛 숲가 | `ash-edge` | 잿빛 흙과 그루터기 |
| 마른 개울 | `dry-creek` | 마른 하상과 자갈 |
| 흰소금벌 | `salt-flat` | 백색 소금 결정 |
| 강모 능선 | `boar-ridge` | 황토와 소나무 |
| 짠물둔덕 | `brine-bank` | 분홍 갯벌과 염생화 |
| 맷돌등성이 | `mill-ridge` | 풍차 부품과 풀밭 |
| 뿌리 오솔길 | `root-trail` | 노출된 뿌리와 흙길 |
| 바람 구릉 | `wind-hills` | 바람에 누운 풀 |
| 식은 잿길 | `cinder-path` | 검은 현무암과 불씨 |
| 토끼풀 언덕 | `clover-bank` | 클로버와 개울 |
| 결정 절개지 | `crystal-cut` | 보랏빛 수정과 석재 |
| 묵은 과수원 | `old-orchard` | 과수와 낙과 |
| 등불 숲 | `lantern-wood` | 청색 숲과 등불 |
| 조약돌 물가 | `pebble-shore` | 호숫가 자갈 |
| 은빛 습지 | `silver-marsh` | 은빛 습지 |
| 이삭바람길 | `windrow-road` | 밀밭 사이 농로 |
| 새벽 전망대 | `dawn-overlook` | 새벽빛 바위와 단풍 |
| 곡창들 | `granary-flats` | 볏짚과 곡물 포대 |
| 이끼 공터 | `moss-clearing` | 이끼와 바위 |
| 갈대 여울 | `reed-crossing` | 갈대와 징검돌 |
| 옛 경계문터 | `old-boundary-gate` | 무너진 돌기둥과 포석 |
| 이슬 초원 | `meadow` | 야생화와 풀밭 |
| 안개 호수 | `mist-lake` | v2 · 작은 수련과 물가 자갈, 전투판과 호수 사이의 잔디 |
| 깨진 채석장 | `broken-quarry` | 석단과 파쇄석 |

## 안개 호수 수변 검수

전투필드용 `mist-lake-v2.png`와 액션용 `battle/mist-lake-v1.png`를 구분한다. 이전 전투필드 v1은 등록부와 원본에 보존하며 게임의 필드 로딩 목록에서 제외한다.

12×12 전투판의 좌상단 변은 원본 좌표를 가로·세로 크기로 각각 나눈 값의 합이 약 0.630인 선이다. 이는 정사각형 맵의 세로 여유 배율 1.35에서 계산한 값이다. 배율이나 판 비율이 바뀌면 다시 계산한다.

- 기본 배율에서 수면·안개·수련을 알아볼 수 있고, 상단 꼭짓점에 큰 바위가 겹치지 않는지 확인한다.
- 축소 시 좌상단 변을 따라 물가와 판 사이에 잔디가 이어지는지 살핀다. 수면이 직선으로 잘리거나 호수가 화면 밖으로 밀려나면 구도를 조정한다.
- 이동 한계선과 장애물 표시는 판 안에서 구별돼야 한다. 기존 캡처 좌표로 구도를 검토한 경우 새 플레이 화면의 확인 여부를 별도로 기록한다.
