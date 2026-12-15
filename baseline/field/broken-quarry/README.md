# 깨진 채석장 필드 참조 이미지

| 이미지 | 용도 | 관리 ID | 등록 버전 | SHA-256 |
|---|---|---|---|---|
| [broken-quarry-v1.png](broken-quarry-v1.png) | 필드 전경 | `image.ui.world-map.broken-quarry` | v1 | `4b1810e656329c8a1bf6927fa24992ce95788d0e237c8c2c265325d8bea1d714` |
| [broken-quarry-terraces-v1.png](broken-quarry-terraces-v1.png) | 지역 환경 참고 | `baseline.field.broken-quarry.terraces` | v1 | `3aa448e820ab1d2250965e677fee44a6848c69f83d877aa6380c5e27239e2bfc` |

## 지역 환경 참고 v1

- 상태: 2026-12-15 사용자 채택. 제작용 베이스라인이며 게임에 직접 표시하는 에셋은 아니다.
- 출처: OpenAI 내장 이미지 생성 `exec-77b85141-785c-4c24-9859-830d463a18bf.png`. `image.ui.world-map.broken-quarry` v1 SHA-256 `4b1810e656329c8a1bf6927fa24992ce95788d0e237c8c2c265325d8bea1d714`, 석재 단구·권양기·색감. 참조 2: `image.backend.story.meadow-cart-tracks-v1.webp` v1 SHA-256 `6e2685a44e29ae84d558ecbef0ca184464a43313e0ecd1f378a82051bd92185f`, 가까운 길 장면의 구도와 화풍만 참조한다.
- 근거: `slime-server-private/docs/design/world/cities/REGIONAL-LIFE.md`는 버려진 채석 흔적이 결정도마뱀 서식지가 되었다고 설명하며 채광·광석 드롭을 가정하지 않는다. `slime-assets/assets/maps/field_tiles/broken-quarry.yaml`에는 깨진 석판·절단 석재·갈라진 돌과 작업 도구가 있다. `slime-server-private/docs/design/world/main-story/scene-trigger-review.md`의 0029 렌더링 관찰에는 석재 단구·권양기와 돌 운반 소품이 보이나 스토리 보관함 등 실제 관계는 미확정이다. 실제 배치·이동은 맵 원본을 따른다.
- 생성 지시: Use case: stylized-concept. Create a landscape environmental reference for the fantasy field Broken Quarry. Image 1 is its field thumbnail: use the pale stone terraces, cut blocks, old timber hoist and dusty warm colors. Image 2 is another field's illustration: use only its close traveler-height framing and rendering approach, not its meadow, flowers or buildings. Show an abandoned quarry route at human eye level, bordered by broken stone slabs and cut blocks; an idle weathered wooden hoist stands on a terrace. Sparse plants grow between rocks. There is no active extraction. Refined 2D fantasy game illustration with fine warm brown outlines and soft cel shading. Simplify small details into clear grouped shapes while preserving subtle painted texture. Use gently softened shadow transitions, restrained highlights and material-appropriate texture. Keep silhouettes clear and readable. No people, animals, text, grid or UI. Atmospheric reference, not a precise map.
- 검토: 석재 단구와 권양기·마른 길이 보이고 사람·동물·문자는 없다. 권양기에 돌이 매달려 있어 작업이 진행 중인 듯 읽힐 수 있으며, 수레 자국과 전경 나무는 생성된 해석이다. 방치 상태와 현장 배치의 확정 근거로 사용하지 않는다.
- 사용 범위: 지역 분위기와 재질의 시각 참고. 세부 배치·실제 조망·통행 판정 및 게임 기능은 맵 원본과 설정을 따른다.
