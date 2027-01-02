# 도시·야외 필드 원화 — 구도별 비교

문서 버전: main
신규 채택본은 `main`, 리비전은 `rYY.1`, `rYY.2` 순으로 표기한다. 기존 `v1` 채택본도 수정 저장하거나 재채택할 때 `main`으로 바꾸고 참조를 갱신한다. 새 리비전은 같은 자료의 한국 시각 기준 올해 최대 순번에서 이어간다. [자료 버전 규칙](../AGENTS.md#자료-버전-규칙)을 따른다.

같은 구도의 원화를 도시와 야외 필드에서 나란히 찾는 제작용 색인이다. 그림의 기능과 화면에서 차지하는 영역에 따라 묶었으며 픽셀 단위로 동일하다는 뜻은 아니다. 파일 원본과 관리 ID는 각 지역에 그대로 둔다.

## 배경 원화 기준

도시와 필드의 베이스라인은 지형과 시설의 형태와 배치를 보여 준다. 전경과 조감도부터 시설 내부와 세부 구도까지 인물을 넣지 않는다. 주요 사물의 원화는 [캐릭터 스토리](README.md#캐릭터-스토리-주요-사물)에서 관리한다.

생성 요청에 인물 제외를 명시한다. 기존 참조 이미지에 인물이 있어도 지형과 시설만 참고한다. 검수 시 원경의 행인과 실루엣까지 확인하고 인물이 포함된 이미지는 배경 베이스라인으로 채택하지 않는다.

| 구도 | 비교할 요소 |
|---|---|
| 월드맵 전경 | 정사각 썸네일에서 지역 실루엣·색·대표 지형을 비교한다. |
| 높은 사선 원경 | 이글아이뷰에서 지역 전체, 진입로, 주변 지형의 관계를 비교한다. README의 등록 버전과 해시가 맞는 현행 원화를 연결한다. |
| 눈높이·낮은 사선 장면 | 3:2 장면에서 시선이 따르는 길, 지역 생활·생태, 소재를 비교한다. |
| 국소 장면·시설 참고 | 새 장면에서 참고한 기존 원화다. 건물 실루엣이나 소품의 재질을 보며, 전경이나 원경의 대체본은 아니다. |

## 이글아이뷰 생성과 검수

### 웨이포인트와 지역 간 거리

필드 간 웨이포인트는 이동할 수 있는 두 지점을 연결한다. 연결된 지역의 지리적 인접 여부와 그 사이의 실제 거리는 미정이다. 방향과 경계 오프셋은 각 맵 안에서 출입구를 찾는 정보다. 연결 횟수·이동 비용·화면상 간격으로 지역 간 거리나 이동 시간을 추정하지 않는다.

원화에는 현재 필드의 길이 출구를 지나 화면 밖으로 이어지는 모습까지 담는다. 목적지는 제작 기록에 적는다. 별도 설정 근거가 있을 때만 목적지의 지형·식생·건물이 보이도록 그린다. 예를 들어 숲으로 가는 출구가 있어도 바로 앞에 숲이 시작된다고 단정하지 않는다.

### 생성 전

1. 지역 README에서 기존 조감도와 채택된 장면을 찾는다. `eagle-view`와 `eagle-eye`를 모두 확인한다. 도시·필드의 원경을 새로 그릴 때와 기존 배치 일부를 고칠 때를 구분한다.
2. `slime-assets/assets/maps/`의 `field_waypoints/<ID>.yaml`에서 연결 대상·방향·경계 오프셋·상대 접점 ID를 읽는다. `field_tiles/<ID>.yaml`의 길과 시설, 상대 필드의 귀환 접점 또는 `city_layouts/<ID>.yaml`의 도시 출입구를 대조한다. 확인할 수 없는 연결은 미확인으로 남긴다.
3. 출구별로 **출발 기준점 → 갈림길 → 현재 맵 출구**를 적고 목적지 맵 ID와 도착 접점은 별도로 기록한다. 방향은 기본적으로 위가 북쪽이다. 다른 시점이라면 화면 방향을 명시한다. 연결 수는 맵마다 다르다. 없는 출구를 채우거나 같은 방향의 여러 출구를 하나로 합치지 않는다.
4. 장면 문서와 채택 삽화에서 반복되는 돌자리·나무·물가·건물 같은 단서를 찾아 장면 번호와 연결한다. 실내는 외부 진입점으로 표시한다. 임시 화물이나 사건의 결과를 상시 시설로 만들지 않는다.

### 구도 설계표

지역 README에 북쪽의 화면 방향, 카메라 위치, 고정 시설을 먼저 적는다. 아래 표는 출발 접점 ID마다 한 행씩 작성한다. 같은 방향의 접점도 분리하고 출구가 없는 장면 지도는 해당 없음을 기록한다.

| 출발 접점 ID | 방향·오프셋 | 기준점 → 갈림길 → 화면 경계 | 목적지 ID·도착 접점 | 개방 조건·귀환로 | 확대 확인 위치·판정 |
|---|---|---|---|---|---|

목적지 시설이나 풍경이 보이는 구도는 가시성을 뒷받침하는 설정 출처를 함께 적는다. 근거가 없으면 현재 지역의 길을 화면 밖까지 연장하고 목적지 묘사는 제외한다.

### 원경과 시설 배치

- 카메라 높이와 후퇴 거리를 함께 정해 주요 장소, 필드 안의 길과 주변 지형이 한 화면에 들어오게 한다. 경계부의 식생·지형·건축 양식도 현재 지역 자료를 기준으로 잡는다. 원경에 압축한 거리와 실제 이동 거리는 구분한다.
- 경비센터는 해당 도시의 **도시 밖 진입로 옆**에 둔다. 입구와 시설 사이에 여백을 남기고 길을 막지 않는다. 도시별 경비센터 유형은 `slime-assets/assets/ui/guard-centers.yaml`과 건물 원화를 대조한다. 외딴 건물의 용도를 지붕색만 보고 정하지 않는다.
- 결계탑은 관리 도시의 건축 양식과 해당 탑 원화를 따른다. 실제 3층 높이가 주변 건물·수목과 어울리게 한다. 지도 아이콘 크기를 적용하거나 첫빛탑의 형태를 다른 지역에 일괄 적용하지 않는다.
- 공통 화풍과 지역별 색감을 유지한다. 화면에 글자·화살표·격자·UI를 넣지 않는다. 장면별 위치와 연출상 추가한 지형은 지역 README에 기록한다.

### 도시 이글아이뷰의 규모와 구도

한눈에 도시의 경계와 중심지를 짚고, 입구부터 목적지까지 길을 따라갈 수 있는 높은 사선 원경을 그린다. 새로 그리거나 고쳐 그리는 도시 이글아이뷰에 적용한다.

**일반 도시 한 장의 기본 규모는 주요 시설과 주택을 합쳐 15~20동이다.** 별도 규모 지정이 없으면 이 범위 안에서 목표를 정한다. 예를 들어 장터 1동과 주택 16동이면 17동이다. 사용자가 정한 동수나 실제 배치 그대로의 재현 요청이 있으면 그 조건을 우선한다. 이 수치는 원화 구도용이며 게임 맵의 건물 수를 바꾸는 규칙이 아니다.

- 독립된 건물 본체 하나를 1동으로 센다. 같은 외형의 서로 다른 주택은 각각 센다. 한 건물의 여러 층과 지붕, 붙은 처마·차양은 한 동에 포함한다. 노점·건조대·성문·담장은 제외한다.
- 생성 전에는 맵의 건물 수와 그림의 목표를 구분해 적고 구역별로 배분한다. 생성 후에는 화면을 나눠 실제로 그려진 동수를 다시 센다. 구역 경계에 걸친 건물은 입구가 있는 쪽에서 한 번만 센다. 가려져 판별하기 어려운 건물은 따로 표시하고 확대해 확인한다.
- 목표 범위를 벗어나면 출구와 주요 시설을 유지한 채 배경 건물 수와 화면 범위를 함께 조정한다. 기존 채택본을 소급해서 교체하지 않는다.

1. **화면 범위부터 정한다.** 카메라를 높이고 뒤로 물려 외곽 지형, 진입로, 시가지 전체를 한 화면에 담는다. 앞쪽 건물도 뒷골목과 다음 구역을 가리지 않게 한다. 주택 몇 채와 마당이 화면을 채우면 구역 세부도로 분류하고 도시 원경은 다시 잡는다.
2. **구역마다 다른 일을 보여 준다.** 중심 시설과 주거지, 지역의 생업을 보여 주는 작업 공간이 각각 어디인지 정한다. 시장으로 모이는 큰길, 집 사이 골목, 작업 마당으로 들어가는 짧은 길을 폭과 포장으로 구별한다. 지붕을 줄지어 반복하거나 바깥 여백만 넓혀 규모를 표현하지 않는다.
3. **생활의 흔적을 도시 전체에 배치한다.** 지역의 재료가 들어와 가공되거나 거래되는 과정을 길과 시설 배치로 보여 준다. 대표 소품을 크게 그려야만 지역을 알아볼 수 있다면 지형, 지붕선과 작업 구역의 배치를 먼저 조정한다.
4. **실제 배치와 확장 제안을 구분한다.** 현재 맵의 출구 수·방향, 주요 시설의 상대 위치와 문 앞 통로를 우선한다. 건물 외형은 맵에서 사용하는 빌보드의 지붕, 층별 창, 재료와 간판을 대조한다. 구현된 건물이 적어 원경에 주거 구역이나 작업장을 더 그리면 검수 기록에 추가 범위를 명시한다. 배경 골목이 새 출구로 보이지 않게 한다.

| 확인 크기 | 통과 기준 |
|---|---|
| 가로 384px 안팎으로 축소 | 설명 없이도 중심지, 주거지, 생업 공간과 외곽의 경계를 구별할 수 있다. 대표 건물 한 채가 화면을 압도하지 않는다. |
| 전체 화면 | 모든 출구에서 중심 시설까지 큰길이 끊기지 않는다. 서로 다른 구역이 골목으로 이어지며 실제 출구가 없는 방향은 도시 안에서 길이 끝난다. |
| 원본 확대 | 주요 건물의 출입구, 작업 공간과 길 사이 여유, 수레·차양·수목의 가림을 확인한다. 등록 건물과 추가 제안을 구분할 수 있고 인물·문자·UI가 없다. |

검수 기록에 세 크기별 결과와 출구별 판정을 함께 남긴다. 건물 수만으로 통과시키지 않는다. 축소했을 때 한 마당처럼 보이면 카메라와 구역 배치부터 보완한다.

### 수정과 채택 전 확인

- 위치만 수정할 때는 시점·화면 범위·고정 시설을 유지한다. 거리 변경은 직전 기준본에서 같은 두 지점의 화면상 직선거리를 잰다. 목표 거리는 기존 거리 × (1 + 증감률)이다. 해상도가 다르면 같은 크기로 환산한다. 길을 따라 잰 거리를 요청한 경우에는 경로 길이를 비교한다.
- 전체 그림에서 출구별로 길을 따라가고 갈림길·울타리·부두·다리·도시 입구는 확대해 확인한다. 순환로로 닫힌 출구, 시설에서 끊긴 간선, 물이나 건물에 가로막힌 길, 잘못 남은 샛길을 고친다. 현재 맵의 길이 해당 출구까지 이어지는지 확인하고 도착 지점은 목적지 맵에서 따로 검수한다.
- 수정 전후의 거리와 유지 대상, 경로별 확인 결과, 남은 차이를 기록한다. 생성 후보와 채택본을 구분하고 채택 시 파일·버전·해시·제작 이력을 대조한다. 조감도 수정으로 게임 맵이 변경되지는 않는다.

출구별로 **통과·보완·미확인**을 기록한다. 설계한 경계까지 길을 따라갈 수 있고 방향과 분기가 맞으면 통과다. 누락·추가 출구, 방향 오류, 간선 단절은 보완으로 둔다. 수목 가림이나 시점 때문에 판단할 수 없으면 미확인으로 둔다. 의도적으로 닫힌 문은 폐쇄 조건과 대체 귀환로를 대조하고 개방 시 경로를 별도로 확인한다. 보완·미확인이 남거나 목적지 가시성 근거가 없으면 채택을 보류한다.

[이슬 초원 사례](field/meadow/README.md)에서는 첫빛탑 앞에서 북쪽 이슬온·서쪽 푸른 숲·동쪽 안개 호수·남쪽 바람 구릉까지 각각 추적한다. 서쪽 출구는 왼쪽 가장자리 위쪽에 있다. 거리 기준점은 첫빛탑 출입구와 이슬온 남쪽 울타리의 열린 입구다. 이 지역에서 요청한 거리 조정률은 다른 원화에 적용하지 않는다.

## 도시: 출입구·광장·작업 마당

| 지역 | 월드맵 전경 | 높은 사선 원경 | 눈높이·낮은 사선 장면 | 국소 원화·시설 |
|---|---|---|---|---|
| [이슬온](city/iseulon/README.md) | [썸네일](../../slime-assets/assets/ui/world-map/thumbnails/iseulon-main.png) | [v1](city/iseulon/iseulon-eagle-eye-v1.png) | — | [공동 마당과 시장 차양](city/iseulon/iseulon-courtyard-v1.webp) · [길드 회관](city/iseulon/README.md#길드-회관) · [수레와 호위 동선](character-story/garam/vehicles/freight-wagon/README.md) |
| [갈대나루](city/reedhaven/README.md) | [썸네일](../../slime-assets/assets/ui/world-map/thumbnails/reedhaven-main.png) | [main](city/reedhaven/reedhaven-eagle-eye-main.png) | [서점과 기록 열람 자리](city/reedhaven/README.md#서점과-기록-열람-자리) · [보호 지점](city/reedhaven/README.md#갈대나루-보호-지점) | — |
| [돌온재](city/stonewarm/README.md) | [썸네일](../../slime-assets/assets/ui/world-map/thumbnails/stonewarm-main.png) | [main](city/stonewarm/stonewarm-eagle-eye-main.png) | — | [브루노 공방](city/stonewarm/README.md#브루노-공방) |
| [곡온벌](city/grainstead/README.md) | [썸네일](../../slime-assets/assets/ui/world-map/thumbnails/grainstead-main.png) | [v1](city/grainstead/grainstead-eagle-eye-v1.png) | — | — |
| [소금여울](city/saltford/README.md) | [썸네일](../../slime-assets/assets/ui/world-map/thumbnails/saltford-main.png) | [main](city/saltford/saltford-eagle-eye-main.png) | — | — |
| [물매듭](city/waterknot/README.md) | [썸네일](../../slime-assets/assets/ui/world-map/thumbnails/waterknot-main.png) | [main](city/waterknot/waterknot-eagle-eye-main.png) | — | — |
| [솥고개](city/potpass/README.md) | [썸네일](../../slime-assets/assets/ui/world-map/thumbnails/potpass-main.png) | [main](city/potpass/potpass-eagle-eye-main.png) | — | — |
| [별우물](city/starwell/README.md) | [썸네일](../../slime-assets/assets/ui/world-map/thumbnails/starwell-main.png) | [이글아이뷰 main](city/starwell/starwell-eagle-eye-main.png) | — | — |
| [바람매듭](city/windknot/README.md) | [썸네일](../../slime-assets/assets/ui/world-map/thumbnails/windknot-main.png) | [이글아이뷰 main](city/windknot/windknot-eagle-eye-main.png) | — | — |
| [흰마루](city/whiteridge/README.md) | [썸네일](../../slime-assets/assets/ui/world-map/thumbnails/whiteridge-main.png) | [이글아이뷰 main](city/whiteridge/whiteridge-eagle-eye-main.png) | — | — |
| [재울](city/jaeul/README.md) | [썸네일](../../slime-assets/assets/ui/world-map/thumbnails/jaeul-main.png) | [이글아이뷰 main](city/jaeul/jaeul-eagle-eye-main.png) | — | — |

## 야외: 길을 따라 시선이 이어지는 구도

| 지역 | 월드맵 전경 | 높은 사선 원경 | 눈높이·낮은 사선 장면 | 국소 원화·시설 |
|---|---|---|---|---|
| [푸른 숲](field/grove/README.md) | — | [v1](field/grove/grove-eagle-view-v1.png) | [운반길과 짐승의 영역](field/grove/grove-world-scene-v1.png) | — |
| [이슬 초원](field/meadow/README.md) | — | [main](field/meadow/meadow-eagle-view-main.png) | [결계탑](field/meadow/meadow-ward-tower-v1.png) · [외부 투상도](field/meadow/meadow-ward-tower-elevations-v1.png) · [단면도](field/meadow/meadow-ward-tower-section-v1.png) · [평면도](field/meadow/meadow-ward-tower-floorplans-v1.png) · [인계 지점 v1](field/meadow/meadow-handover-v1.html) · [저장고 v1](field/meadow/meadow-prologue-depot-v1.html) | [아침 갈림길](field/meadow/meadow-first-light-main.webp) |
| [마른 개울](field/dry-creek/README.md) | — | [main](field/dry-creek/dry-creek-eagle-view-main.png) | [물이 옮겨 간 자리](field/dry-creek/dry-creek-world-scene-v1.png) | — |
| [뿌리 오솔길](field/root-trail/README.md) | — | [main](field/root-trail/root-trail-eagle-view-main.png) | [뿌리 아래 남은 옛 수레 홈](field/root-trail/root-trail-world-scene-v1.png) | [노출된 나무뿌리](field/root-trail/root-trail-exposed-roots-main.png) |
| [바람 구릉](field/wind-hills/README.md) | — | [main](field/wind-hills/wind-hills-eagle-view-main.png) | [바람에 노출된 운반길](field/wind-hills/wind-hills-world-scene-v1.png) | — |
| [이삭바람길](field/windrow-road/README.md) | — | [main](field/windrow-road/windrow-road-eagle-eye-main.png) | [과수원권에서 곡물권으로 이어지는 인계길](field/windrow-road/windrow-road-world-scene-v1.png) | [과수와 곡물의 경계](field/windrow-road/windrow-road-orchard-grain-main.png) |
| [새벽 전망대](field/dawn-overlook/README.md) | — | [조감 main](field/dawn-overlook/dawn-overlook-eagle-eye-main.png) | [조망 원경 main](field/dawn-overlook/dawn-overlook-panorama-main.png) | — |
| [옛 경계문터](field/old-boundary-gate/README.md) | — | [main](field/old-boundary-gate/old-boundary-gate-eagle-eye-main.png) | — | [문기둥과 석판길](field/old-boundary-gate/old-boundary-gate-gate-stones-main.png) |
| [바람매듭 갈림길](field/windknot-road/README.md) | — | [조감 main](field/windknot-road/windknot-road-eagle-eye-main.png) | — | [수레 작업장과 결계탑](field/windknot-road/windknot-road-cart-workshop-main.png) |
| [흰마루 고갯길](field/whiteridge-pass/README.md) | — | [조감 main](field/whiteridge-pass/whiteridge-pass-eagle-eye-main.png) | — | — |
| [첫솥터](field/first-hearth/README.md) | — | [조감 main](field/first-hearth/first-hearth-eagle-eye-main.png) | — | — |
| [돌비탈](field/stone-slope/README.md) | — | [조감 main](field/stone-slope/stone-slope-eagle-eye-main.png) | — | — |
| [윗골](field/upper-valley/README.md) | — | [조감 main](field/upper-valley/upper-valley-eagle-eye-main.png) | — | — |
| [흰턱](field/white-ledge/README.md) | — | [조감 main](field/white-ledge/white-ledge-eagle-eye-main.png) | — | — |
| [풀무릎](field/reed-knee/README.md) | — | [조감 main](field/reed-knee/reed-knee-eagle-eye-main.png) | — | — |
| [줄둑](field/rope-bank/README.md) | — | [조감 main](field/rope-bank/rope-bank-eagle-eye-main.png) | — | [줄말뚝과 둑 단면](field/rope-bank/rope-bank-levee-detail-main.png) |
| [달돌밭](field/moonstone-flat/README.md) | — | [조감 main](field/moonstone-flat/moonstone-flat-eagle-eye-main.png) | — | — |
| [광주릿길](field/basket-road/README.md) | — | [조감 main](field/basket-road/basket-road-eagle-eye-main.png) | — | [광주리 건조대와 과수원](field/basket-road/basket-road-basket-drying-main.png) |
| [옛 중계로](field/jaeul-road/README.md) | — | [조감 main](field/jaeul-road/jaeul-road-eagle-eye-main.png) | — | — |

## 야외: 물과 마른 길의 경계

| 지역 | 월드맵 전경 | 높은 사선 원경 | 눈높이·낮은 사선 장면 | 국소 원화·시설 |
|---|---|---|---|---|
| [안개 호수](field/mist-lake/README.md) | — | [조감 main](field/mist-lake/mist-lake-eagle-eye-main.png) | [안개 속 육상 길과 물 경계](field/mist-lake/mist-lake-world-scene-v1.png) | — |
| [재울 지하 수로](field/jaeul-sluice/README.md) | — | [조감 main](field/jaeul-sluice/jaeul-sluice-eagle-eye-main.png) | — | — |
| [흰소금벌](field/salt-flat/README.md) | — | [main](field/salt-flat/salt-flat-eagle-view-main.png) | [소금 껍질과 얕은 염수의 건조선](field/salt-flat/salt-flat-world-scene-v1.png) | — |
| [짠물둔덕](field/brine-bank/README.md) | — | [main](field/brine-bank/brine-bank-eagle-view-main.png) | [젖은 포대를 옮기는 마른 둔덕](field/brine-bank/brine-bank-world-scene-v1.png) | 이전 원화는 지역 README의 이력 참조 |
| [조약돌 물가](field/pebble-shore/README.md) | — | [조감 main](field/pebble-shore/pebble-shore-eagle-eye-main.png) | [둥근 돌과 호숫가 마른 길](field/pebble-shore/pebble-shore-world-scene-v1.png) | — |
| [은빛 습지](field/silver-marsh/README.md) | — | [main](field/silver-marsh/silver-marsh-eagle-eye-main.png) | [갈대 사이 작은 수면과 마른 길](field/silver-marsh/silver-marsh-world-scene-v1.png) | — |
| [곡창들](field/granary-flats/README.md) | — | [main](field/granary-flats/granary-flats-eagle-eye-main.png) | [밭길이 배수로를 건너는 지점](field/granary-flats/granary-flats-world-scene-v1.png) | — |
| [갈대 여울](field/reed-crossing/README.md) | — | [main](field/reed-crossing/reed-crossing-eagle-eye-main.png) | [호위 지점](field/reed-crossing/reed-crossing-escort-v1.png) · [인계터 2장](field/reed-crossing/README.md#갈대-여울-인계터) · [중계소 7장](field/reed-crossing/README.md#수로-중계소) · [빈 적재장 3장](field/reed-crossing/README.md#빈-적재장) | — |

## 야외: 가까운 생태 표식과 뒤편 환경

| 지역 | 월드맵 전경 | 높은 사선 원경 | 눈높이·낮은 사선 장면 | 국소 원화·시설 |
|---|---|---|---|---|
| [잿빛 숲가](field/ash-edge/README.md) | — | [조감 v1](field/ash-edge/ash-edge-eagle-view-v1.png) | [잿층과 새잎의 경계](field/ash-edge/ash-edge-world-scene-v1.png) | — |
| [강모 능선](field/boar-ridge/README.md) | — | [조감 v1](field/boar-ridge/boar-ridge-eagle-view-v1.png) | [길 밖으로 이어지는 짐승 자국](field/boar-ridge/boar-ridge-world-scene-v1.png) | 이전 원화는 지역 README의 이력 참조 |
| [토끼풀 언덕](field/clover-bank/README.md) | — | [main](field/clover-bank/clover-bank-eagle-eye-main.png) | [밭 가장자리의 토끼굴](field/clover-bank/clover-bank-world-scene-v1.png) | [언덕 사면과 밭](field/clover-bank/clover-bank-slope-fields-main.png) |
| [묵은 과수원](field/old-orchard/README.md) | — | [main](field/old-orchard/old-orchard-eagle-eye-main.png) | [낙과와 다시 돌보는 과수](field/old-orchard/old-orchard-world-scene-v1.png) | — |
| [등불 숲](field/lantern-wood/README.md) | — | [main](field/lantern-wood/lantern-wood-eagle-eye-main.png) | [숲길의 여러 빛무리](field/lantern-wood/lantern-wood-world-scene-v1.png) | [숲길 야간 조명](field/lantern-wood/lantern-wood-trail-lighting-main.png) |
| [이끼 공터](field/moss-clearing/README.md) | — | [main](field/moss-clearing/moss-clearing-eagle-eye-main.png) | [벌목이 멈춘 뒤의 큰 그루터기](field/moss-clearing/moss-clearing-world-scene-v1.png) | [그루터기와 이끼 식생](field/moss-clearing/moss-clearing-stump-moss-main.png) |

## 야외: 작업 흔적과 재질이 중심인 구도

| 지역 | 월드맵 전경 | 높은 사선 원경 | 눈높이·낮은 사선 장면 | 국소 원화·시설 |
|---|---|---|---|---|
| [맷돌등성이](field/mill-ridge/README.md) | — | [v1](field/mill-ridge/mill-ridge-eagle-view-v1.png) | [맷돌을 살피는 돌턱 길](field/mill-ridge/mill-ridge-world-scene-v1.png) | — |
| [식은 잿길](field/cinder-path/README.md) | — | [main](field/cinder-path/cinder-path-eagle-eye-main.png) | — | — |
| [결정 절개지](field/crystal-cut/README.md) | — | [조감 main](field/crystal-cut/crystal-cut-eagle-eye-main.png) | [석영 줄기와 통과로](field/crystal-cut/crystal-cut-world-scene-v1.png) | — |
| [깨진 채석장](field/broken-quarry/README.md) | — | [main](field/broken-quarry/broken-quarry-eagle-eye-main.png) | — | — |

## 같은 구도의 버전 비교

- **잿빛 숲가:** [현행 조감](field/ash-edge/ash-edge-eagle-view-v1.png)은 확정본 v1이다. 이전 판본 정보는 [지역 README](field/ash-edge/README.md)에서 확인한다.
- **강모 능선:** [현행 조감](field/boar-ridge/boar-ridge-eagle-view-v1.png)은 확정본 v1이다. 이전 판본 정보는 [지역 README](field/boar-ridge/README.md)에서 확인한다.
- **이슬 초원:** 결계탑 앞 돌자리, 인계 공터와 나무 뒤 굽이를 비교한다. 남아 있는 원화와 제작 이력은 [지역 README](field/meadow/README.md)에서 확인한다.

모든 장면·시설·판본의 전체 목록과 출처는 각 지역 README에서 확인한다.
