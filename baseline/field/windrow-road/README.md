# 이삭바람길 필드 참조 이미지

| 이미지 | 용도 | 관리 ID | 등록 버전 | SHA-256 |
|---|---|---|---|---|
| [windrow-road-eagle-eye-main.png](windrow-road-eagle-eye-main.png) | 필드 전체 조감도 · r6 채택 | `baseline.field.windrow-road.eagle-eye` | main | `a5f7e517ea800f8c0fb0115fa03105ce093777634678fdd187aba6b27386ade0` |
| [windrow-road-orchard-grain-main.png](windrow-road-orchard-grain-main.png) | 과수와 곡물의 경계 · 국소 참고 | `baseline.field.windrow-road.orchard-grain` | main | `2a9d4264f1be1155d3cf423142e78d86bc0ee4c9d1c6ed778a8f888cee91df12` |
| [windrow-road-world-scene-v1.png](windrow-road-world-scene-v1.png) | 세계관 장면: 과수원권에서 곡물권으로 이어지는 인계길 | `baseline.field.windrow-road.world-scene` | v1 | `1c471c3acce6338655f798c1f54caf006f721eda951cd56a0f5070f010258fd9` |
| [windrow-road-battleaction-main.png](windrow-road-battleaction-main.png) | 전투 액션 카드 배경 · r27.1 채택 | `baseline.field.windrow-road.battleaction` | main | `d4873dbcff82177b07b0850bd68cd46dd587d3e4a53cf18bd2eb32b12720c978` |

ImageGen · 검수 리포트 `field-action-texture-next5-r27-1`에서 승인한 액션 카드 배경 원화.

검수 리포트 `field-eagle-wide-03-r1`에서 승인한 r6 후보를 전체 조감도로 채택했다. 기존 조감도는 「과수와 곡물의 경계」 국소 참고 원화로 보존했다.

## 조감도 main

2026-12-31 검수 리포트 `field-eagle-texture-02-r1`에서 승인한 OpenAI 이미지 편집본 r3을 조감도 main으로 채택했다. 제작 원본은 `exec-d89c6b03-2254-4d6d-b77c-3c52cb4d4344.png`이다.

### 이전 필드 화풍 2차 검수 이력

- OpenAI API · `windrow-road-eagle-eye-v1.png`

2026-12-21 화풍 재검수 후 OpenAI Images API로 새로 제작했다. [windrow-road-world-scene-v1.png](windrow-road-world-scene-v1.png) — v1 채택. 아래의 이전 제작 기록은 당시 원본 기준이다.

## 이전 지역 환경 참고 v1 — 제작 이력

- 상태: 2026-12-15 사용자 채택. 제작용 베이스라인이며 게임에 직접 표시하는 에셋은 아니다.
- 출처: OpenAI 내장 이미지 생성 `exec-fa840529-0462-4301-a92c-cca415dda5bf.png`. `image.ui.world-map.windrow-road` v1 SHA-256 `4913798795ac15bda4e33fc33232f789f1f298f68e67c9e92f3156f01a62eee8` — 풀 둔덕·굽은 길·금빛 이삭. 참조 2: `image.backend.story.meadow-cart-tracks-v1.webp` v1 SHA-256 `6e2685a44e29ae84d558ecbef0ca184464a43313e0ecd1f378a82051bd92185f` — 가까운 수레길 장면의 구도와 표현만 참고한다.
- 근거: `https://github.com/devchan64/slime-server-private/blob/main/data/design/world/regional-expansion.yaml`의 풀 둔덕 사이 굽은 수레길과 과수원권·곡물 생활권 사이 육로 인계 역할. `slime-lore/world/cities/REGIONAL-LIFE.md`의 적재 흔적·납기 확인, 자동 호송 보상은 없음. `slime-system-docs/world/battlefields/windrow-road-region-data.md`의 곡식 포대·상자·익은 밀·흙길. `slime-assets/assets/maps/field_tiles/windrow-road.yaml`에 수레·포대·상자와 익은 밀이 있다. 실제 배치·통행은 맵 원본을 따른다.
- 생성 지시: Use case: stylized-concept. Create a landscape environmental reference for Windrow Road, a fantasy game field. Image 1 is its field thumbnail: retain the curving earthen route between grassy low hills and golden wheat heads. Image 2 is another field's illustration: use only its traveler-height path composition and rendering approach, not its meadow flowers, lake, tree or buildings. At the side of the road show a modest stationary wooden handcart with a couple of grain sacks and a small crate, leaving the winding road visible between green banks and ripe grain. Refined 2D fantasy game illustration with fine warm brown outlines and soft cel shading. Simplify small details into clear grouped shapes while preserving subtle painted texture. Use gently softened shadow transitions, restrained highlights and material-appropriate texture. Keep silhouettes clear and readable. No people, animals, buildings, signs, text, grid or UI. Atmospheric reference, not a precise map or an escort reward mechanic.
- 검토: 수레와 포대·상자, 이삭과 굽은 길이 보이고 인물·건물·문자는 없다. 포대의 이삭 장식과 시간대는 생성된 표현으로 등록 문양이나 특정 사건을 뜻하지 않는다.
- 사용 범위: 지역 분위기와 재질의 시각 참고. 세부 배치·실제 조망·통행 판정 및 게임 기능은 맵 원본과 설정을 따른다.

## 이글아이뷰 환경 참고 v1 — 이전 제작 이력

- 상태: 2026-12-16 사용자 채택. 기존 수레 근경을 대체하지 않는 제작용 베이스라인이다.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-16_18-55-05-1f8ae9ff`, 1536×1024 PNG. 전체 맵 렌더(SHA-256 `1f8ae9ffb074387c01c113f28685423878b3feff58b846de922edcead619b61f`)와 위 지역 환경 참고 v1을 직접 참조했다.
- 사용 범위: 완만한 풀 둔덕과 이삭 군락 사이의 굽은 수레길 및 길가의 운송 흔적을 사선으로 표현하는 데 참고한다. 정확한 배치·통행은 맵 원본을 따르며 게임 런타임에는 등록하지 않는다.

## 세계관 참고 삽화 v1 — 과수원권에서 곡물권으로 이어지는 인계길

- 상태: 2026-12-17 사용자 채택. 관리 ID `baseline.field.windrow-road.world-scene`, 버전 `v1`, 1536×1024 PNG.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-17_04-43-42-03d96b46`.
- 직접 참조 순서: `windrow-road-handoff-v1.png` (`b919d8d1b9a6a7dba4b01e2cf2f05eaf29a93c617c577d3be8def901d9d0e998`), `windrow-road-v1.png` (`4913798795ac15bda4e33fc33232f789f1f298f68e67c9e92f3156f01a62eee8`), `windrow-road-eagle-eye-v1.png` (`ec5824c4b4b75c1dc16480bd1448c6ecea6c721468f9949d9d2dee33ad6c581f`).
- 사용 범위: 풀 둔덕 사이 수레길 한쪽에서 포대와 상자를 확인한다. 수레 옆으로 통행이 이어진다. 그림은 제작용 콘셉트이며 확정 게임 배치·판정이 아니다.

## 현행 파일과 제작 이력

- `windrow-road-v1.png` — 기록 SHA-256 `4913798795ac15bda4e33fc33232f789f1f298f68e67c9e92f3156f01a62eee8`. 현행 베이스라인에 파일이 없다.
- `windrow-road-handoff-v1.png` — 기록 SHA-256 `b919d8d1b9a6a7dba4b01e2cf2f05eaf29a93c617c577d3be8def901d9d0e998`. 현행 베이스라인에 파일이 없다.
