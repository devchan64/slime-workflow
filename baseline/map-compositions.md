# 도시·야외 필드 원화 — 구도별 비교

신규 채택본은 `main`, 리비전은 `r1`, `r2` 순으로 표기한다. 기존 채택본은 `v1`을 유지하고 새 리비전은 기존 `v1-rN`을 포함한 최대 번호에서 이어간다. [자료 버전 규칙](../AGENTS.md#자료-버전-규칙)을 따른다.

같은 구도의 원화를 도시와 야외 필드에서 나란히 찾는 제작용 색인이다. 그림의 기능과 화면에서 차지하는 영역에 따라 묶었으며 픽셀 단위로 동일하다는 뜻은 아니다. 파일 원본과 관리 ID는 각 지역에 그대로 둔다.

## 배경 원화 기준

도시와 필드의 베이스라인은 지형과 시설의 형태와 배치를 보여 준다. 전경과 조감도부터 시설 내부와 세부 구도까지 인물을 넣지 않는다. 주요 사물의 원화는 [메인스토리](README.md#메인스토리-주요-사물)에서 관리한다.

생성 요청에 인물 제외를 명시한다. 기존 참조 이미지에 인물이 있어도 지형과 시설만 참고한다. 검수 시 원경의 행인과 실루엣까지 확인하고 인물이 포함된 이미지는 배경 베이스라인으로 채택하지 않는다.

| 구도 | 비교할 요소 |
|---|---|
| 월드맵 전경 | 정사각 썸네일에서 지역 실루엣·색·대표 지형을 비교한다. |
| 높은 사선 원경 | 이글아이뷰에서 지역 전체, 진입로, 주변 지형의 관계를 비교한다. README의 등록 버전과 해시가 맞는 현행 원화를 연결한다. |
| 눈높이·낮은 사선 장면 | 3:2 장면에서 시선이 따르는 길, 지역 생활·생태, 소재를 비교한다. |
| 국소 장면·시설 참고 | 새 장면에서 참고한 기존 원화다. 건물 실루엣이나 소품의 재질을 보며, 전경이나 원경의 대체본은 아니다. |

## 이글아이뷰 생성과 검수

### 생성 전

1. 지역 README에서 기존 조감도와 채택된 장면을 찾는다. `eagle-view`와 `eagle-eye`를 모두 확인한다. 도시·필드의 원경을 새로 그릴 때와 기존 배치 일부를 고칠 때를 구분한다.
2. `slime-assets/assets/maps/`의 `field_waypoints/<ID>.yaml`에서 연결 대상·방향·경계 오프셋·상대 접점 ID를 읽는다. `field_tiles/<ID>.yaml`의 길과 시설, 상대 필드의 귀환 접점 또는 `city_layouts/<ID>.yaml`의 도시 출입구를 대조한다. 확인할 수 없는 연결은 미확인으로 남긴다.
3. 출구별로 **출발 기준점 → 갈림길 → 경계 위치 → 도착 지역과 진입 지형**을 적는다. 방향은 기본적으로 위가 북쪽이다. 다른 시점이라면 화면 방향을 명시한다. 연결 수는 맵마다 다르다. 없는 출구를 채우거나 같은 방향의 여러 출구를 하나로 합치지 않는다.
4. 장면 문서와 채택 삽화에서 반복되는 돌자리·나무·물가·건물 같은 단서를 찾아 장면 번호와 연결한다. 실내는 외부 진입점으로 표시한다. 임시 화물이나 사건의 결과를 상시 시설로 만들지 않는다.

### 원경과 시설 배치

- 카메라 높이와 후퇴 거리를 함께 정해 주요 장소, 길의 양끝과 인접 지형이 한 화면에 들어오게 한다. 인접 지역의 원화는 경계 가까이의 식생·지형·건축 양식에 적용한다. 원경에 압축한 거리와 실제 이동 거리는 구분한다.
- 경비센터는 해당 도시의 **도시 밖 진입로 옆**에 둔다. 입구와 시설 사이에 여백을 남기고 길을 막지 않는다. 도시별 경비센터 유형은 `slime-assets/assets/ui/guard-centers.yaml`과 건물 원화를 대조한다. 외딴 건물의 용도를 지붕색만 보고 정하지 않는다.
- 결계탑은 관리 도시의 건축 양식과 해당 탑 원화를 따른다. 실제 3층 높이가 주변 건물·수목과 어울리게 한다. 지도 아이콘 크기를 적용하거나 첫빛탑의 형태를 다른 지역에 일괄 적용하지 않는다.
- 공통 화풍과 지역별 색감을 유지한다. 화면에 글자·화살표·격자·UI를 넣지 않는다. 장면별 위치와 연출상 추가한 지형은 지역 README에 기록한다.

### 수정과 채택 전 확인

- 위치만 수정할 때는 시점·화면 범위·고정 시설을 유지한다. 거리 변경은 직전 기준본에서 같은 두 지점의 화면상 직선거리를 잰다. 목표 거리는 기존 거리 × (1 + 증감률)이다. 해상도가 다르면 같은 크기로 환산한다. 길을 따라 잰 거리를 요청한 경우에는 경로 길이를 비교한다.
- 전체 그림에서 출구별로 길을 따라가고 갈림길·울타리·부두·다리·도시 입구는 확대해 확인한다. 순환로로 닫힌 출구, 시설에서 끊긴 간선, 물이나 건물에 가로막힌 길, 잘못 남은 샛길을 고친다. 반대편 지역으로 넘어가는 길이 그림 밖으로 이어지거나 도시 진입점까지 연결되는지 확인한다.
- 수정 전후의 거리와 유지 대상, 경로별 확인 결과, 남은 차이를 기록한다. 생성 후보와 채택본을 구분하고 채택 시 파일·버전·해시·제작 이력을 대조한다. 조감도 수정으로 게임 맵이 변경되지는 않는다.

[이슬 초원 사례](field/meadow/README.md)에서는 첫빛탑 앞에서 북쪽 이슬온·서쪽 푸른 숲·동쪽 안개 호수·남쪽 바람 구릉까지 각각 추적한다. 서쪽 출구는 왼쪽 가장자리 위쪽에 있다. 거리 기준점은 첫빛탑 출입구와 이슬온 남쪽 울타리의 열린 입구다. 이 지역에서 요청한 거리 조정률은 다른 원화에 적용하지 않는다.

## 도시: 출입구·광장·작업 마당

| 지역 | 월드맵 전경 | 높은 사선 원경 | 눈높이·낮은 사선 장면 | 국소 원화·시설 |
|---|---|---|---|---|
| [이슬온](city/iseulon/README.md) | — | [v1](city/iseulon/iseulon-eagle-eye-v1.png) | — | [공동 마당과 시장 차양](city/iseulon/iseulon-courtyard-v1.webp) · [길드 회관](city/iseulon/iseulon-guild-v1.html) · [모라 인계 작업대](city/iseulon/README.md#모라-인계-작업대) · [운송대 출발](city/iseulon/iseulon-caravan-market-v1.png) · [수레와 호위 동선](main-story/season-1/vehicles/freight-wagon/README.md) |
| [갈대나루](city/reedhaven/README.md) | [썸네일](city/reedhaven/reedhaven-v1.png) | [v1](city/reedhaven/reedhaven-eagle-eye-v1.png) | [서점과 기록 열람 자리](city/reedhaven/README.md#서점과-기록-열람-자리) · [보호 지점](city/reedhaven/README.md#갈대나루-보호-지점) · [면담 자리](city/reedhaven/README.md#25장면-면담-자리) | — |
| [돌온재](city/stonewarm/README.md) | [썸네일](city/stonewarm/stonewarm-v1.png) | [v1](city/stonewarm/stonewarm-eagle-eye-v1.png) | [돌을 분류하고 작업을 인계하는 공방](city/stonewarm/stonewarm-world-scene-v1.png) | [무겸 공방](city/stonewarm/README.md#무겸-공방) |
| [곡온벌](city/grainstead/README.md) | — | [v1](city/grainstead/grainstead-eagle-eye-v1.png) | [건조 마당에서 공동 창고로](city/grainstead/grainstead-world-scene-v1.png) | — |
| [소금여울](city/saltford/README.md) | [썸네일](city/saltford/saltford-v1.png) | [v1](city/saltford/saltford-eagle-eye-v1.png) | [마른 소금과 젖은 화물의 검수](city/saltford/saltford-world-scene-v1.png) | — |

## 야외: 길을 따라 시선이 이어지는 구도

| 지역 | 월드맵 전경 | 높은 사선 원경 | 눈높이·낮은 사선 장면 | 국소 원화·시설 |
|---|---|---|---|---|
| [푸른 숲](field/grove/README.md) | — | [v1](field/grove/grove-eagle-view-v1.png) | [운반길과 짐승의 영역](field/grove/grove-world-scene-v1.png) | — |
| [이슬 초원](field/meadow/README.md) | — | [v1](field/meadow/meadow-eagle-view-v1.png) | [결계탑](field/meadow/meadow-ward-tower-v1.png) · [외부 투상도](field/meadow/meadow-ward-tower-elevations-v1.png) · [단면도](field/meadow/meadow-ward-tower-section-v1.png) · [평면도](field/meadow/meadow-ward-tower-floorplans-v1.png) · [인계 지점 v1](field/meadow/meadow-handover-v1.html) · [저장고 v1](field/meadow/meadow-prologue-depot-v1.html) | [meadow-cart-tracks-v1.webp](field/meadow/meadow-cart-tracks-v1.webp) |
| [마른 개울](field/dry-creek/README.md) | — | [v1](field/dry-creek/dry-creek-eagle-view-v1.png) | [물이 옮겨 간 자리](field/dry-creek/dry-creek-world-scene-v1.png) | — |
| [뿌리 오솔길](field/root-trail/README.md) | — | [v1](field/root-trail/root-trail-eagle-view-v1.png) | [뿌리 아래 남은 옛 수레 홈](field/root-trail/root-trail-world-scene-v1.png) | — |
| [바람 구릉](field/wind-hills/README.md) | — | [v1](field/wind-hills/wind-hills-eagle-view-v1.png) | [바람에 노출된 운반길](field/wind-hills/wind-hills-world-scene-v1.png) | — |
| [이삭바람길](field/windrow-road/README.md) | — | [v1](field/windrow-road/windrow-road-eagle-eye-v1.png) | [과수원권에서 곡물권으로 이어지는 인계길](field/windrow-road/windrow-road-world-scene-v1.png) | — |
| [새벽 전망대](field/dawn-overlook/README.md) | — | [v1](field/dawn-overlook/dawn-overlook-eagle-eye-v1.png) | [새벽 접근로 끝에서 보는 탑빛](field/dawn-overlook/dawn-overlook-world-scene-v1.png) | — |
| [옛 경계문터](field/old-boundary-gate/README.md) | — | [v1](field/old-boundary-gate/old-boundary-gate-eagle-eye-v1.png) | [오래된 문기둥과 계속 이어지는 길](field/old-boundary-gate/old-boundary-gate-world-scene-v1.png) | — |

## 야외: 물과 마른 길의 경계

| 지역 | 월드맵 전경 | 높은 사선 원경 | 눈높이·낮은 사선 장면 | 국소 원화·시설 |
|---|---|---|---|---|
| [안개 호수](field/mist-lake/README.md) | — | [v1](field/mist-lake/mist-lake-eagle-view-v1.png) | [안개 속 육상 길과 물 경계](field/mist-lake/mist-lake-world-scene-v1.png) | — |
| [흰소금벌](field/salt-flat/README.md) | — | [v1](field/salt-flat/salt-flat-eagle-view-v1.png) | [소금 껍질과 얕은 염수의 건조선](field/salt-flat/salt-flat-world-scene-v1.png) | — |
| [짠물둔덕](field/brine-bank/README.md) | — | [v1](field/brine-bank/brine-bank-eagle-view-v1.png) | [젖은 포대를 옮기는 마른 둔덕](field/brine-bank/brine-bank-world-scene-v1.png) | 이전 원화는 지역 README의 이력 참조 |
| [조약돌 물가](field/pebble-shore/README.md) | — | [v1](field/pebble-shore/pebble-shore-eagle-eye-v1.png) | [둥근 돌과 호숫가 마른 길](field/pebble-shore/pebble-shore-world-scene-v1.png) | — |
| [은빛 습지](field/silver-marsh/README.md) | — | [v1](field/silver-marsh/silver-marsh-eagle-eye-v1.png) | [갈대 사이 작은 수면과 마른 길](field/silver-marsh/silver-marsh-world-scene-v1.png) | — |
| [곡창들](field/granary-flats/README.md) | — | [v1](field/granary-flats/granary-flats-eagle-eye-v1.png) | [밭길이 배수로를 건너는 지점](field/granary-flats/granary-flats-world-scene-v1.png) | — |
| [갈대 여울](field/reed-crossing/README.md) | — | [v1](field/reed-crossing/reed-crossing-eagle-eye-v1.png) | [갈대 물가를 지나는 마른 둑길](field/reed-crossing/reed-crossing-world-scene-v1.png) · [호위 지점](field/reed-crossing/reed-crossing-escort-v1.png) · [인계터 5장](field/reed-crossing/README.md#갈대-여울-인계터) · [중계소 17장](field/reed-crossing/README.md#수로-중계소) · [빈 적재장 6장](field/reed-crossing/README.md#빈-적재장) | — |

## 야외: 가까운 생태 표식과 뒤편 환경

| 지역 | 월드맵 전경 | 높은 사선 원경 | 눈높이·낮은 사선 장면 | 국소 원화·시설 |
|---|---|---|---|---|
| [잿빛 숲가](field/ash-edge/README.md) | — | [조감 v1](field/ash-edge/ash-edge-eagle-view-v1.png) | [잿층과 새잎의 경계](field/ash-edge/ash-edge-world-scene-v1.png) | — |
| [강모 능선](field/boar-ridge/README.md) | — | [조감 v1](field/boar-ridge/boar-ridge-eagle-view-v1.png) | [길 밖으로 이어지는 짐승 자국](field/boar-ridge/boar-ridge-world-scene-v1.png) | 이전 원화는 지역 README의 이력 참조 |
| [토끼풀 언덕](field/clover-bank/README.md) | — | [v1](field/clover-bank/clover-bank-eagle-eye-v1.png) | [밭 가장자리의 토끼굴](field/clover-bank/clover-bank-world-scene-v1.png) | — |
| [묵은 과수원](field/old-orchard/README.md) | — | [v1](field/old-orchard/old-orchard-eagle-eye-v1.png) | [낙과와 다시 돌보는 과수](field/old-orchard/old-orchard-world-scene-v1.png) | — |
| [등불 숲](field/lantern-wood/README.md) | — | [v1](field/lantern-wood/lantern-wood-eagle-eye-v1.png) | [숲길의 여러 빛무리](field/lantern-wood/lantern-wood-world-scene-v1.png) | — |
| [이끼 공터](field/moss-clearing/README.md) | — | [v1](field/moss-clearing/moss-clearing-eagle-eye-v1.png) | [벌목이 멈춘 뒤의 큰 그루터기](field/moss-clearing/moss-clearing-world-scene-v1.png) | — |

## 야외: 작업 흔적과 재질이 중심인 구도

| 지역 | 월드맵 전경 | 높은 사선 원경 | 눈높이·낮은 사선 장면 | 국소 원화·시설 |
|---|---|---|---|---|
| [맷돌등성이](field/mill-ridge/README.md) | — | [v1](field/mill-ridge/mill-ridge-eagle-view-v1.png) | [맷돌을 살피는 돌턱 길](field/mill-ridge/mill-ridge-world-scene-v1.png) | — |
| [식은 잿길](field/cinder-path/README.md) | — | [v1](field/cinder-path/cinder-path-eagle-eye-v1.png) | [식은 재가 묻은 화물](field/cinder-path/cinder-path-world-scene-v1.png) | — |
| [결정 절개지](field/crystal-cut/README.md) | — | [v1](field/crystal-cut/crystal-cut-eagle-eye-v1.png) | [석영 줄기와 통과로](field/crystal-cut/crystal-cut-world-scene-v1.png) | — |
| [깨진 채석장](field/broken-quarry/README.md) | — | [v1](field/broken-quarry/broken-quarry-eagle-eye-v1.png) | [폐석재 운반대와 권양 흔적](field/broken-quarry/broken-quarry-world-scene-v1.png) | — |

## 같은 구도의 버전 비교

- **잿빛 숲가:** [현행 조감](field/ash-edge/ash-edge-eagle-view-v1.png)은 확정본 v1이다. 이전 판본 정보는 [지역 README](field/ash-edge/README.md)에서 확인한다.
- **강모 능선:** [현행 조감](field/boar-ridge/boar-ridge-eagle-view-v1.png)은 확정본 v1이다. 이전 판본 정보는 [지역 README](field/boar-ridge/README.md)에서 확인한다.
- **이슬 초원:** 결계탑 앞 돌자리, 인계 공터와 나무 뒤 굽이를 비교한다. 남아 있는 원화와 제작 이력은 [지역 README](field/meadow/README.md)에서 확인한다.

모든 장면·시설·판본의 전체 목록과 출처는 각 지역 README에서 확인한다.
