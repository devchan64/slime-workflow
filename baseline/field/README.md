# 필드맵 참조 이미지

지형과 시설을 담고 인물은 넣지 않는다. 주요 사물은 [캐릭터 스토리](../README.md#캐릭터-스토리-주요-사물)에 포함한다. [배경 원화 기준](../map-compositions.md#배경-원화-기준)

[이글아이뷰 생성과 검수](../map-compositions.md#이글아이뷰-생성과-검수) · [웨이포인트와 지역 간 거리](../map-compositions.md#웨이포인트와-지역-간-거리)

월드맵에 등록된 야외 필드를 한국어 이름순으로 정리했다. **자료 수**는 각 지역 README의 현행 목록에 있으며 실제로 열 수 있는 이미지 파일만 센다. 목록에서 빠진 이전 파일의 출처와 생성 참조는 각 지역 README의 제작 이력에 남긴다.

- **조감**: 지형 전체와 주요 동선을 높은 사선에서 비교할 때 사용한다.
- **세계관 삽화**: 눈높이 또는 낮은 사선에서 지역의 생활·생태·길을 참고한다.
- **전경·국소·스토리 원화**: 해당 지역 폴더에 남아 있는 자료만 개별 README에 표시한다. 월드맵과 게임 데이터의 원본은 `slime-assets`에서 관리한다.

길의 원근, 물가 경계, 근경 생태, 작업 흔적처럼 비슷한 화면 구성을 비교하려면 [구도별 비교](../map-compositions.md)를 사용한다.

- 결계탑은 인근 도시가 관리하며 실제 높이는 3층 건물 규모다. 맵의 축소 비율을 삽화에 옮기지 않는다. 관리 도시의 건축 양식과 해당 탑의 원화를 확인해 실루엣·지붕·석재·창과 장식을 정한다. 이슬 초원 첫빛탑을 다른 도시의 표준형으로 복제하지 않는다.
- 결계탑은 관리 도시별로 건물 빌보드 한 종을 제작하고 같은 도시가 관리하는 필드에서 공유한다. 현재 공용 `assets/buildings/ward-tower-v1.png`는 사용자 확인을 거친 임시 디자인이다. 이슬온을 포함한 모든 도시의 최종 외형 기준과 MiniMax 제작 참조에서 제외한다. 도시별 채택본으로 교체할 때까지 게임 표시용으로만 유지한다.
- 경비센터는 입장 대상 도시별로 건물 빌보드 한 종을 제작해 그 도시의 모든 입구에서 공유한다. 같은 도시의 결계탑과 건축 양식을 맞추되 경비센터의 출입구와 표식은 분명히 구별한다. 현재 7개 도시가 나눠 쓰는 목조·붉은 기와·청록 지붕 3종은 도시별 교체 전까지 유지한다.

| 필드 | 맵 ID | 대표 이미지 | 자료 수 |
|---|---|---|---:|
| [갈대 여울](reed-crossing/README.md) | `reed-crossing` | [조감 main](reed-crossing/reed-crossing-eagle-eye-main.png) · [호위 지점](reed-crossing/reed-crossing-escort-v1.png) · [인계터 2장](reed-crossing/README.md#갈대-여울-인계터) · [중계소 7장](reed-crossing/README.md#수로-중계소) · [빈 적재장 3장](reed-crossing/README.md#빈-적재장) · [액션 카드 main](reed-crossing/reed-crossing-battleaction-main.png) | 15 |
| [강모 능선](boar-ridge/README.md) | `boar-ridge` | [조감 v1](boar-ridge/boar-ridge-eagle-view-v1.png) · [세계관 삽화](boar-ridge/boar-ridge-world-scene-v1.png) · [액션 카드 main](boar-ridge/boar-ridge-battleaction-main.png) | 3 |
| [결정 절개지](crystal-cut/README.md) | `crystal-cut` | [조감 main](crystal-cut/crystal-cut-eagle-eye-main.png) · [세계관 삽화](crystal-cut/crystal-cut-world-scene-v1.png) · [액션 카드 main](crystal-cut/crystal-cut-battleaction-main.png) | 3 |
| [곡창들](granary-flats/README.md) | `granary-flats` | [조감 main](granary-flats/granary-flats-eagle-eye-main.png) · [세계관 삽화](granary-flats/granary-flats-world-scene-v1.png) · [액션 카드 main](granary-flats/granary-flats-battleaction-main.png) | 3 |
| [광주릿길](basket-road/README.md) | `basket-road` | [조감 main](basket-road/basket-road-eagle-eye-main.png) · [광주리 건조대와 과수원](basket-road/basket-road-basket-drying-main.png) · [전투 바닥 main](basket-road/basket-road-battlefloor-main.png) · [액션 카드 main](basket-road/basket-road-battleaction-main.png) | 4 |
| [깨진 채석장](broken-quarry/README.md) | `broken-quarry` | [조감 main](broken-quarry/broken-quarry-eagle-eye-main.png) · [액션 카드 main](broken-quarry/broken-quarry-battleaction-main.png) | 2 |
| [달돌밭](moonstone-flat/README.md) | `moonstone-flat` | [조감 main](moonstone-flat/moonstone-flat-eagle-eye-main.png) · [전투 바닥 main](moonstone-flat/moonstone-flat-battlefloor-main.png) · [액션 카드 main](moonstone-flat/moonstone-flat-battleaction-main.png) | 4 |
| [돌비탈](stone-slope/README.md) | `stone-slope` | [조감 main](stone-slope/stone-slope-eagle-eye-main.png) · [전투 바닥 main](stone-slope/stone-slope-battlefloor-main.png) · [액션 카드 main](stone-slope/stone-slope-battleaction-main.png) | 4 |
| [등불 숲](lantern-wood/README.md) | `lantern-wood` | [조감 main](lantern-wood/lantern-wood-eagle-eye-main.png) · [세계관 삽화](lantern-wood/lantern-wood-world-scene-v1.png) · [숲길 야간 조명](lantern-wood/lantern-wood-trail-lighting-main.png) · [액션 카드 main](lantern-wood/lantern-wood-battleaction-main.png) | 4 |
| [마른 개울](dry-creek/README.md) | `dry-creek` | [조감 main](dry-creek/dry-creek-eagle-view-main.png) · [세계관 삽화](dry-creek/dry-creek-world-scene-v1.png) · [액션 카드 main](dry-creek/dry-creek-battleaction-main.png) | 3 |
| [맷돌등성이](mill-ridge/README.md) | `mill-ridge` | [조감 v1](mill-ridge/mill-ridge-eagle-view-v1.png) · [세계관 삽화](mill-ridge/mill-ridge-world-scene-v1.png) · [액션 카드 main](mill-ridge/mill-ridge-battleaction-main.png) | 3 |
| [묵은 과수원](old-orchard/README.md) | `old-orchard` | [조감 main](old-orchard/old-orchard-eagle-eye-main.png) · [세계관 삽화](old-orchard/old-orchard-world-scene-v1.png) · [액션 카드 main](old-orchard/old-orchard-battleaction-main.png) | 3 |
| [바람 구릉](wind-hills/README.md) | `wind-hills` | [조감 main](wind-hills/wind-hills-eagle-view-main.png) · [세계관 삽화](wind-hills/wind-hills-world-scene-v1.png) · [액션 카드 main](wind-hills/wind-hills-battleaction-main.png) | 3 |
| [바람매듭 갈림길](windknot-road/README.md) | `windknot-road` | [조감 main](windknot-road/windknot-road-eagle-eye-main.png) · [수레 작업장과 결계탑](windknot-road/windknot-road-cart-workshop-main.png) · [전투 바닥 main](windknot-road/windknot-road-battlefloor-main.png) · [액션 카드 main](windknot-road/windknot-road-battleaction-main.png) | 4 |
| [뿌리 오솔길](root-trail/README.md) | `root-trail` | [조감 main](root-trail/root-trail-eagle-view-main.png) · [세계관 삽화](root-trail/root-trail-world-scene-v1.png) · [노출된 나무뿌리](root-trail/root-trail-exposed-roots-main.png) · [액션 카드 main](root-trail/root-trail-battleaction-main.png) | 4 |
| [새벽 전망대](dawn-overlook/README.md) | `dawn-overlook` | [조감 main](dawn-overlook/dawn-overlook-eagle-eye-main.png) · [조망 원경 main](dawn-overlook/dawn-overlook-panorama-main.png) · [액션 카드 main](dawn-overlook/dawn-overlook-battleaction-main.png) | 3 |
| [식은 잿길](cinder-path/README.md) | `cinder-path` | [조감 main](cinder-path/cinder-path-eagle-eye-main.png) · [액션 카드 main](cinder-path/cinder-path-battleaction-main.png) | 2 |
| [안개 호수](mist-lake/README.md) | `mist-lake` | [조감 main](mist-lake/mist-lake-eagle-eye-main.png) · [세계관 삽화](mist-lake/mist-lake-world-scene-v1.png) · [액션 카드 main](mist-lake/mist-lake-battleaction-main.png) | 3 |
| [옛 경계문터](old-boundary-gate/README.md) | `old-boundary-gate` | [조감 main](old-boundary-gate/old-boundary-gate-eagle-eye-main.png) · [문기둥과 석판길](old-boundary-gate/old-boundary-gate-gate-stones-main.png) · [액션 카드 main](old-boundary-gate/old-boundary-gate-battleaction-main.png) | 3 |
| [옛 중계로](jaeul-road/README.md) | `jaeul-road` | [조감 main](jaeul-road/jaeul-road-eagle-eye-main.png) · [전투 바닥 main](jaeul-road/jaeul-road-battlefloor-main.png) · [액션 카드 main](jaeul-road/jaeul-road-battleaction-main.png) | 3 |
| [윗골](upper-valley/README.md) | `upper-valley` | [조감 main](upper-valley/upper-valley-eagle-eye-main.png) · [전투 바닥 main](upper-valley/upper-valley-battlefloor-main.png) · [액션 카드 main](upper-valley/upper-valley-battleaction-main.png) | 3 |
| [은빛 습지](silver-marsh/README.md) | `silver-marsh` | [조감 main](silver-marsh/silver-marsh-eagle-eye-main.png) · [세계관 삽화](silver-marsh/silver-marsh-world-scene-v1.png) · [액션 카드 main](silver-marsh/silver-marsh-battleaction-main.png) | 3 |
| [이끼 공터](moss-clearing/README.md) | `moss-clearing` | [조감 main](moss-clearing/moss-clearing-eagle-eye-main.png) · [세계관 삽화](moss-clearing/moss-clearing-world-scene-v1.png) · [그루터기와 이끼 식생](moss-clearing/moss-clearing-stump-moss-main.png) · [액션 카드 main](moss-clearing/moss-clearing-battleaction-main.png) | 4 |
| [이삭바람길](windrow-road/README.md) | `windrow-road` | [조감 main](windrow-road/windrow-road-eagle-eye-main.png) · [세계관 삽화](windrow-road/windrow-road-world-scene-v1.png) · [과수와 곡물의 경계](windrow-road/windrow-road-orchard-grain-main.png) · [액션 카드 main](windrow-road/windrow-road-battleaction-main.png) | 4 |
| [이슬 초원](meadow/README.md) | `meadow` | [조감 main](meadow/meadow-eagle-view-main.png) · [결계탑](meadow/meadow-ward-tower-v1.png) · [외부 투상도](meadow/meadow-ward-tower-elevations-v1.png) · [단면도](meadow/meadow-ward-tower-section-v1.png) · [평면도](meadow/meadow-ward-tower-floorplans-v1.png) · [인계 지점 v1](meadow/meadow-handover-v1.html) · [저장고 v1](meadow/meadow-prologue-depot-v1.html) · [액션 카드 main](meadow/meadow-battleaction-main.png) | 14 |
| [재울 지하 수로](jaeul-sluice/README.md) | `jaeul-sluice` | [조감 main](jaeul-sluice/jaeul-sluice-eagle-eye-main.png) · [전투 바닥 main](jaeul-sluice/jaeul-sluice-battlefloor-main.png) · [액션 카드 main](jaeul-sluice/jaeul-sluice-battleaction-main.png) | 3 |
| [잿빛 숲가](ash-edge/README.md) | `ash-edge` | [조감 v1](ash-edge/ash-edge-eagle-view-v1.png) · [세계관 삽화](ash-edge/ash-edge-world-scene-v1.png) · [액션 카드 main](ash-edge/ash-edge-battleaction-main.png) | 3 |
| [조약돌 물가](pebble-shore/README.md) | `pebble-shore` | [조감 main](pebble-shore/pebble-shore-eagle-eye-main.png) · [세계관 삽화](pebble-shore/pebble-shore-world-scene-v1.png) · [액션 카드 main](pebble-shore/pebble-shore-battleaction-main.png) | 3 |
| [줄둑](rope-bank/README.md) | `rope-bank` | [조감 main](rope-bank/rope-bank-eagle-eye-main.png) · [줄말뚝과 둑 단면](rope-bank/rope-bank-levee-detail-main.png) · [전투 바닥 main](rope-bank/rope-bank-battlefloor-main.png) · [액션 카드 main](rope-bank/rope-bank-battleaction-main.png) | 4 |
| [짠물둔덕](brine-bank/README.md) | `brine-bank` | [조감 main](brine-bank/brine-bank-eagle-view-main.png) · [세계관 삽화](brine-bank/brine-bank-world-scene-v1.png) · [액션 카드 main](brine-bank/brine-bank-battleaction-main.png) | 3 |
| [첫솥터](first-hearth/README.md) | `first-hearth` | [조감 main](first-hearth/first-hearth-eagle-eye-main.png) · [전투 바닥 main](first-hearth/first-hearth-battlefloor-main.png) · [액션 카드 main](first-hearth/first-hearth-battleaction-main.png) | 3 |
| [토끼풀 언덕](clover-bank/README.md) | `clover-bank` | [조감 main](clover-bank/clover-bank-eagle-eye-main.png) · [세계관 삽화](clover-bank/clover-bank-world-scene-v1.png) · [언덕 사면과 밭](clover-bank/clover-bank-slope-fields-main.png) · [액션 카드 main](clover-bank/clover-bank-battleaction-main.png) | 4 |
| [푸른 숲](grove/README.md) | `grove` | [조감 v1](grove/grove-eagle-view-v1.png) · [세계관 삽화](grove/grove-world-scene-v1.png) · [액션 카드 main](grove/grove-battleaction-main.png) | 3 |
| [풀무릎](reed-knee/README.md) | `reed-knee` | [조감 main](reed-knee/reed-knee-eagle-eye-main.png) · [전투 바닥 main](reed-knee/reed-knee-battlefloor-main.png) · [액션 카드 main](reed-knee/reed-knee-battleaction-main.png) | 3 |
| [흰마루 고갯길](whiteridge-pass/README.md) | `whiteridge-pass` | [조감 main](whiteridge-pass/whiteridge-pass-eagle-eye-main.png) · [전투 바닥 main](whiteridge-pass/whiteridge-pass-battlefloor-main.png) · [액션 카드 main](whiteridge-pass/whiteridge-pass-battleaction-main.png) | 3 |
| [흰소금벌](salt-flat/README.md) | `salt-flat` | [조감 main](salt-flat/salt-flat-eagle-view-main.png) · [세계관 삽화](salt-flat/salt-flat-world-scene-v1.png) · [액션 카드 main](salt-flat/salt-flat-battleaction-main.png) | 3 |
| [흰턱](white-ledge/README.md) | `white-ledge` | [조감 main](white-ledge/white-ledge-eagle-eye-main.png) · [전투 바닥 main](white-ledge/white-ledge-battlefloor-main.png) · [액션 카드 main](white-ledge/white-ledge-battleaction-main.png) | 3 |

## 캐릭터 스토리 전용 지도

- [별우물](starwell/README.md) · 새녘편 조감 원화 1장, 장면 위치 19곳

## 캐릭터 스토리 전용 필드

- [별우물](starwell-terrace/README.md) · 동쪽 마른 능선 연결
- [마른 능선](dry-ridge/README.md) · 서쪽 별우물 연결
- [도장과 대관 마루](feinn-court/README.md) · 페인편 조감도와 시설 배경 2장, 독립 소품 6종
