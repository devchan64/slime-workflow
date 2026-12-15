# 마른 개울 필드 참조 이미지

| 이미지 | 용도 | 관리 ID | 등록 버전 | SHA-256 |
|---|---|---|---|---|
| [dry-creek-v1.png](dry-creek-v1.png) | 필드 전경 | `image.ui.world-map.dry-creek` | v1 | `50c22fdc4fc900fcae282fe99114de60aa3a5899978398d1e8e12f859075d4cf` |
| [dry-creek-bed-v1.png](dry-creek-bed-v1.png) | 지역 환경 참고 | `baseline.field.dry-creek.bed` | v1 | `1512fd73711020dc5c1211c98ab9d0148a8a7c9610bed0a5df057bcfa253e900` |

## 지역 환경 참고 v1

- 상태: 2026-12-15 사용자 채택. 제작용 베이스라인이며 게임에 직접 표시하는 에셋은 아니다.
- 출처: OpenAI 내장 이미지 생성 `exec-ea23d3a8-9632-4ef9-a9c4-cbeafeaaa0f2.png`. `image.ui.world-map.dry-creek` v1 SHA-256 `50c22fdc4fc900fcae282fe99114de60aa3a5899978398d1e8e12f859075d4cf` — 밝은 마른 바닥·바위·풀과 색감. 참조 2: `image.backend.story.meadow-cart-tracks-v1.webp` v1 SHA-256 `6e2685a44e29ae84d558ecbef0ca184464a43313e0ecd1f378a82051bd92185f` — 가까운 경관 구도와 표현 방식만 참고한다.
- 근거: `slime-server-private/docs/design/world/cities/REGIONAL-LIFE.md`는 물길이 옮겨 간 과거와 오래된 운송 장부를 설명하며 실시간 수위 변화를 가정하지 않는다. `slime-server-private/docs/design/world/battlefields/dry-creek-region-data.md`는 마른 개울 바닥·마른 길·석회암과 마른 풀을 설명하고 물과 다리를 사용하지 않는다. `slime-assets/assets/maps/field_tiles/dry-creek.yaml`에는 침식 모래·마른 풀·풍화 바위가 있다. 실제 배치·이동은 맵 원본을 따른다.
- 생성 지시: Use case: stylized-concept. Create a landscape environmental reference for Dry Creek, a fantasy game field. Image 1 is the field thumbnail: retain its pale dry eroded sandy creek bed, weathered gray limestone boulders and sparse golden dry grass. Image 2 is another field's illustration: use only its traveler-height landscape framing and rendering approach, not its meadow, tree or buildings. Show the dry former watercourse curving between low sandy banks and rocks, viewed from near ground level. The water moved away in the past; the bed is dry and the scene implies no current water-level change. Refined 2D fantasy game illustration with fine warm brown outlines and soft cel shading. Simplify small details into clear grouped shapes while preserving subtle painted texture. Use gently softened shadow transitions, restrained highlights and material-appropriate texture. Keep silhouettes clear and readable. No water, bridges, people, animals, buildings, text, grid or UI. Atmospheric reference, not a precise map.
- 검토: 마른 밝은 바닥과 바위·황색 풀, 이어지는 굽이가 보이며 물·다리·인물·건물·문자는 없다. 먼 산과 시간대는 시각적 해석이다.
- 사용 범위: 지역 분위기와 재질의 시각 참고. 세부 배치·실제 조망·통행 판정 및 게임 기능은 맵 원본과 설정을 따른다.
