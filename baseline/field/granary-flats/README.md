# 곡창들 필드 참조 이미지

| 이미지 | 용도 | 관리 ID | 등록 버전 | SHA-256 |
|---|---|---|---|---|
| [granary-flats-eagle-eye-main.png](granary-flats-eagle-eye-main.png) | 이글아이뷰 원경 참고 · r10 채택 | `baseline.field.granary-flats.eagle-eye` | main | `d8355623f4854ccc685aea1d9a0f5e012f2547cf1d7b773c217972ff777f697c` |
| [granary-flats-world-scene-v1.png](granary-flats-world-scene-v1.png) | 세계관 장면: 배수로를 건너는 밭길 | `baseline.field.granary-flats.world-scene` | v1 | `a80fcebef249848a70e6adf1a5e4c6944c1619e4505685a5b8c701d25f217579` |
| [granary-flats-battleaction-main.png](granary-flats-battleaction-main.png) | 전투 액션 카드 배경 · r27.3 채택 | `baseline.field.granary-flats.battleaction` | main | `dc6eb3127ce894147ad0e45a2fbfc90d2a72b670f71c52e2fa85cd75566c8ed7` |

ImageGen · 검수 리포트 `field-action-texture-top5-r27-1`에서 승인한 액션 카드 배경 원화.

### 필드 화풍 3차 검수 채택본

- 이미지젠 · [granary-flats-eagle-eye-main.png](granary-flats-eagle-eye-main.png)

## 이전 지역 환경 참고 v1 — 제작 이력

- 상태: 2026-12-15 사용자 채택. 제작용 베이스라인이며 게임에 직접 표시하는 에셋은 아니다.
- 출처: OpenAI 내장 이미지 생성 `exec-ba71cb5a-14bd-499d-8ab5-eae68fcab887.png`. `image.ui.world-map.granary-flats` v1 SHA-256 `a3b66fec538153ec6c2f2d9b2728d897301b8c18f57f0feedc12f4ce657d2a13`, 익은 들·배수로·둑과 색감. 참조 2: `image.backend.story.meadow-cart-tracks-v1.webp` v1 SHA-256 `6e2685a44e29ae84d558ecbef0ca184464a43313e0ecd1f378a82051bd92185f`, 낮은 시점의 길 장면 구성만 참고.
- 근거: `https://github.com/devchan64/slime-server-private/blob/main/data/design/world/regional-expansion.yaml`의 배수로를 피한 낮은 둑과 넓은 들, 곡온벌 접근·작황 관찰 역할; `slime-lore/world/cities/REGIONAL-LIFE.md`의 배수로와 출입로, 밭 타일은 채집 지점이 아니라는 제한; `slime-assets/assets/maps/field_tiles/granary-flats.yaml`의 익은 밀과 곡식단 배치; `slime-system-docs/world/battlefields/granary-flats-region-data.md`의 밭길·두렁 및 물길 차단. 배치·이동 판정은 맵 원본을 따른다.
- 생성 지시: Use case: stylized-concept. Create a landscape environmental reference for Granary Flats, a fantasy game field. Image 1 is the field thumbnail: use its broad golden grain fields, narrow drainage channel, low earthen bank and clear colors. Image 2 is a different field's illustration: use only its traveler-height landscape framing and rendering approach, not its meadow flowers or buildings. Show a dry low earthen path alongside a narrow water channel through ripe wheat fields, with the field and water readable into the distance. Refined 2D fantasy game illustration with fine warm brown outlines and soft cel shading. Simplify small details into clear grouped shapes while preserving subtle painted texture. Use gently softened shadow transitions, restrained highlights and material-appropriate texture. Keep silhouettes clear and readable. No people, animals, buildings, bridges, signs, text, grid or UI. Atmospheric reference, not a precise map or a harvesting instruction.
- 검토: 황금빛 밀밭과 물길 옆 마른 둑길이 보이고 인물·동물·건물·다리·문자는 보이지 않는다. 전경 나무는 구도상 생성된 표현으로 위치·존재를 맵 근거로 삼지 않는다.
- 사용 범위: 지역 분위기와 재질의 시각 참고. 세부 배치·실제 조망·통행 판정 및 게임 기능은 맵 원본과 설정을 따른다.

## 이글아이뷰 원경 참고 main

2026-12-31 OpenAI 이미지 편집본 r10을 사용자 승인으로 채택했다. 제작용 조감도에만 적용하며 장면 원화와 게임 맵은 유지한다.

## 이글아이뷰 원경 참고 v1 — 이전 제작 이력

- 상태: 2026-12-16 사용자 채택. 기존 배수로 근경을 대체하지 않는 제작용 베이스라인이다.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-16_19-30-04-c001ab21`, 1536×1024 PNG. 직접 참조는 앞선 곡창들 보정본(`2026-12-16_19-24-24-cf8538b1`, SHA-256 `c001ab2143dd80afdc7fc7887ba412e4f278d6f8aea23c82a8f1d3e5d60188e9`), 사용자 제공 전체 맵 렌더(SHA-256 `2536a046ce04ccb4dbfd9c84d9615ff83dd90c799feef21ac5763b82cfc82d16`), 교차 구조 설명도 `crossing-layout-reference.png`(SHA-256 `2f336327c42502c815c460c6a31622f78558e2cf62e58bcd87191c2bc291c963`)다.
- 사용 범위: 넓은 밀밭·배수로·마른 길, 교량과 진입로 접점, 입구 건물·작업 쉼터의 원경 표현 참고. 교량 수·갈림길·쉼터는 콘셉트 해석이며, 실제 배치·통행은 맵 원본을 따른다. 게임 런타임에는 등록하지 않는다.

## 세계관 참고 삽화 v1 — 배수로를 건너는 밭길

- 상태: 2026-12-17 제작용 베이스라인 반영. 1536×1024 PNG.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-17_04-25-35-78847c7d`.
- 직접 참조 순서: `granary-flats-channel-v1.png` (`f72d2828e7c1ff887793cbb336b9b9a6c0c6cec01412bc067f0c753bd81adaef`), `granary-flats-v1.png` (`a3b66fec538153ec6c2f2d9b2728d897301b8c18f57f0feedc12f4ce657d2a13`), `granary-flats-eagle-eye-v1.png` (`9330eb8699976f0653d7281bf1b711487443f098d188271a38c7822fbbe7f743`).
- 사용 범위: 낮은 시점에서 목교 양끝이 마른 밭길에 닿고 수로가 그 아래를 지나는 관계를 참고한다. 수로 폭·깊이와 교량의 위치는 시각적 해석이며 게임 배치·통행의 근거가 아니다.

## 현행 파일과 제작 이력

- `granary-flats-v1.png` — 기록 SHA-256 `a3b66fec538153ec6c2f2d9b2728d897301b8c18f57f0feedc12f4ce657d2a13`. 현행 베이스라인에 파일이 없다.
- `granary-flats-channel-v1.png` — 기록 SHA-256 `f72d2828e7c1ff887793cbb336b9b9a6c0c6cec01412bc067f0c753bd81adaef`. 현행 베이스라인에 파일이 없다.
