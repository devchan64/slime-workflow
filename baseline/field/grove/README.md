# 푸른 숲 필드 참조 이미지

| 이미지 | 용도 | 관리 ID | 등록 버전 | SHA-256 |
|---|---|---|---|---|
| [grove-v1.png](grove-v1.png) | 필드 전경 | `image.ui.world-map.grove` | v1 | `9eebec1d8efa379a10f701a98ab48dd7a9f202bf9fd85d4ea053a7a074fe1dc5` |
| [grove-transport-path-v1.png](grove-transport-path-v1.png) | 지역 환경 참고 | `baseline.field.grove.transport-path` | v1 | `35cb2df4d388590bd5e8aa92dd168d6bf44b3c4148cd21e8c961f8f562a8a0fb` |

## 지역 환경 참고 v1

- 상태: 2026-12-15 사용자 채택. 제작용 베이스라인이며 게임에 직접 표시하는 에셋은 아니다.
- 출처: OpenAI 내장 이미지 생성 `exec-8200a1de-bb13-4df0-b076-9f3f3b04c955.png`. `image.ui.world-map.grove` v1 SHA-256 `9eebec1d8efa379a10f701a98ab48dd7a9f202bf9fd85d4ea053a7a074fe1dc5` — 푸른 수목·흙길·수레 자국. 참조 2: `image.backend.story.meadow-cart-tracks-v1.webp` v1 SHA-256 `6e2685a44e29ae84d558ecbef0ca184464a43313e0ecd1f378a82051bd92185f` — 가까운 수레길 장면의 구도와 표현만 참고한다.
- 근거: `slime-server-private/docs/design/world/cities/REGIONAL-LIFE.md`의 오래된 목재 운반길과 짐승의 영역이 겹치는 설정; NPC가 적 위험도를 대신 판정하지 않는다. `slime-server-private/docs/design/world-expansion/README.md`의 숲과 나무 장애물·우회. `slime-assets/assets/maps/field_tiles/grove.yaml`에 고사리·오래된 나무·관목이 있다. 실제 배치·통행은 맵 원본을 따른다.
- 생성 지시: Use case: stylized-concept. Create a landscape environmental reference for Grove, a fantasy game field. Image 1 is its field thumbnail: retain the old green broadleaf trees, ferns, mossy rocks and winding dirt road with old wheel tracks. Image 2 is another field's illustration: use only its close traveler-height path composition and rendering approach, not its meadow, lake or buildings. Show an old woodland transport route between mature trees and ferns, with faint cart ruts and dappled daylight. The forest is quiet and living, with no active logging. Refined 2D fantasy game illustration with fine warm brown outlines and soft cel shading. Simplify small details into clear grouped shapes while preserving subtle painted texture. Use gently softened shadow transitions, restrained highlights and material-appropriate texture. Keep silhouettes clear and readable. No people, animals, carts, tools, buildings, text, grid or UI. Atmospheric reference, not a precise map or a danger indicator.
- 검토: 나무·고사리 사이 흙길과 수레 자국이 보이며 인물·동물·수레·문자는 없다. 자국이 요청보다 깊고 선명하게 표현되었으며 실제 운반 빈도나 위험도의 증거는 아니다.
- 사용 범위: 지역 분위기와 재질의 시각 참고. 세부 배치·실제 조망·통행 판정 및 게임 기능은 맵 원본과 설정을 따른다.
