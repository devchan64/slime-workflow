# 마른 개울 필드 참조 이미지

| 이미지 | 용도 | 관리 ID | 등록 버전 | SHA-256 |
|---|---|---|---|---|
| [dry-creek-eagle-view-main.png](dry-creek-eagle-view-main.png) | 필드 조감 참고 | `baseline.field.dry-creek.eagle-view` | main | `f60aa3feabb98d8f51274bc398b1ec241fc1ad88e34fe55c5b03181b2eec3f54` |
| [dry-creek-world-scene-v1.png](dry-creek-world-scene-v1.png) | 세계관 장면: 물이 옮겨 간 자리 | `baseline.field.dry-creek.world-scene` | v1 | `29ead0ef218dcd341d3f3b33573cd93076837741940adde13fbb8af079305e13` |
| [dry-creek-battleaction-main.png](dry-creek-battleaction-main.png) | 전투 액션 카드 배경 · r27.1 채택 | `baseline.field.dry-creek.battleaction` | main | `14d2f7602cebf1f29ebda3310fd8c936a8cc41b936a569e206c3b7cc08f4f82f` |

ImageGen · 검수 리포트 `field-action-texture-11-15-r27-1`에서 승인한 액션 카드 배경 원화.

## 조감도 main

2026-12-31 검수 리포트 `field-eagle-texture-02-r1`에서 승인한 OpenAI 이미지 편집본 r3을 조감도 main으로 채택했다. 제작 원본은 `exec-041b4264-a330-41f6-95d0-44ee4078ba0a.png`이다.

### 이전 필드 화풍 2차 검수 이력

- OpenAI API · `dry-creek-eagle-view-v1.png`

2026-12-21 화풍 재검수 후 OpenAI Images API로 새로 제작했다. [dry-creek-world-scene-v1.png](dry-creek-world-scene-v1.png) — v1 채택. 아래의 이전 제작 기록은 당시 원본 기준이다.

## 필드 조감 참고 v1 — 이전 제작 이력

- 상태: 2026-12-15 사용자 채택. 제작용 베이스라인이며 게임에 직접 표시하는 등록 에셋은 아니다.
- 출처: OpenAI 이미지 편집 작업 `2026-12-15_21-50-33-7359347a`. 직접 참조한 기존 조감 원화 `2026-12-15_21-31-11-6b19caf8` SHA-256 `e64212c29b35d97b52ed7b9b5ea6cbfc64a16686567ca3eb8332fbc1456a7895`는 전체 맵 PNG SHA-256 `a6123b41fdfc6912b1fbc337bc0770f3ab12cc0c852a9c57c7b7d1d88af7cb15`를 참조해 생성했다.
- 근거: `REGIONAL-LIFE.md`의 과거에 옮겨 간 물길, `dry-creek-region-data.md`의 마른 개울 바닥·석회암·마른 풀, 등록된 `field_waypoints/dry-creek.yaml`의 결정 절개지·조약돌 물가 연결과 기존 지역 베이스라인을 참고했다.
- 검토 및 사용 범위: 밝은 마른 물길과 양쪽 둑, 바위와 황색 풀이 보이며 검은 배경이 제거됐다. 둑과 돌 일부에는 직선적이고 반복적인 표현이 남아 있다. 지역 분위기와 전체 구성을 위한 시각 참고이며 실제 배치·연결·통행 판정은 등록 맵 원본을 따른다.

## 이전 지역 환경 참고 v1 — 제작 이력

- 상태: 2026-12-15 사용자 채택. 제작용 베이스라인이며 게임에 직접 표시하는 에셋은 아니다.
- 출처: OpenAI 내장 이미지 생성 `exec-ea23d3a8-9632-4ef9-a9c4-cbeafeaaa0f2.png`. `image.ui.world-map.dry-creek` v1 SHA-256 `50c22fdc4fc900fcae282fe99114de60aa3a5899978398d1e8e12f859075d4cf` — 밝은 마른 바닥·바위·풀과 색감. 참조 2: `image.backend.story.meadow-cart-tracks-v1.webp` v1 SHA-256 `6e2685a44e29ae84d558ecbef0ca184464a43313e0ecd1f378a82051bd92185f` — 가까운 경관 구도와 표현 방식만 참고한다.
- 근거: `slime-lore/world/cities/REGIONAL-LIFE.md`는 물길이 옮겨 간 과거와 오래된 운송 장부를 설명하며 실시간 수위 변화를 가정하지 않는다. `slime-system-docs/world/battlefields/dry-creek-region-data.md`는 마른 개울 바닥·마른 길·석회암과 마른 풀을 설명하고 물과 다리를 사용하지 않는다. `slime-assets/assets/maps/field_tiles/dry-creek.yaml`에는 침식 모래·마른 풀·풍화 바위가 있다. 실제 배치·이동은 맵 원본을 따른다.
- 생성 지시: Use case: stylized-concept. Create a landscape environmental reference for Dry Creek, a fantasy game field. Image 1 is the field thumbnail: retain its pale dry eroded sandy creek bed, weathered gray limestone boulders and sparse golden dry grass. Image 2 is another field's illustration: use only its traveler-height landscape framing and rendering approach, not its meadow, tree or buildings. Show the dry former watercourse curving between low sandy banks and rocks, viewed from near ground level. The water moved away in the past; the bed is dry and the scene implies no current water-level change. Refined 2D fantasy game illustration with fine warm brown outlines and soft cel shading. Simplify small details into clear grouped shapes while preserving subtle painted texture. Use gently softened shadow transitions, restrained highlights and material-appropriate texture. Keep silhouettes clear and readable. No water, bridges, people, animals, buildings, text, grid or UI. Atmospheric reference, not a precise map.
- 검토: 마른 밝은 바닥과 바위·황색 풀, 이어지는 굽이가 보이며 물·다리·인물·건물·문자는 없다. 먼 산과 시간대는 시각적 해석이다.
- 사용 범위: 지역 분위기와 재질의 시각 참고. 세부 배치·실제 조망·통행 판정 및 게임 기능은 맵 원본과 설정을 따른다.

## 세계관 참고 삽화 v1 — 물이 옮겨 간 자리

- 상태: 2026-12-17 사용자 채택. 관리 ID `baseline.field.dry-creek.world-scene`, 버전 `v1`, 1536×1024 PNG.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-17_04-43-42-3adf9386`.
- 직접 참조 순서: `dry-creek-bed-v1.png` (`1512fd73711020dc5c1211c98ab9d0148a8a7c9610bed0a5df057bcfa253e900`), `dry-creek-v1.png` (`50c22fdc4fc900fcae282fe99114de60aa3a5899978398d1e8e12f859075d4cf`), `dry-creek-eagle-view-v1.png` (`730463b9afa56eb577cc47945d9d2f774e3ac63a8a376284fb15775315204e33`).
- 사용 범위: 굽은 마른 바닥과 서로 다른 높이의 둑에 오래된 물 자국을 남긴다. 현재 흐르는 개울로 표현하지 않는다. 그림은 제작용 콘셉트이며 확정 게임 배치·판정이 아니다.

## 현행 파일과 제작 이력

- `dry-creek-v1.png` — 기록 SHA-256 `50c22fdc4fc900fcae282fe99114de60aa3a5899978398d1e8e12f859075d4cf`. 현행 베이스라인에 파일이 없다.
- `dry-creek-bed-v1.png` — 기록 SHA-256 `1512fd73711020dc5c1211c98ab9d0148a8a7c9610bed0a5df057bcfa253e900`. 현행 베이스라인에 파일이 없다.
