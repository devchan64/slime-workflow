# 등불 숲 필드 참조 이미지

| 이미지 | 용도 | 관리 ID | 등록 버전 | SHA-256 |
|---|---|---|---|---|
| [lantern-wood-v1.png](lantern-wood-v1.png) | 필드 전경 | `image.ui.world-map.lantern-wood` | v1 | `ac8255e0f79ce8bb909ef24bbc72a6b273d70b5b5a91fc61b71cf7ea6d749678` |
| [lantern-wood-fungi-v1.png](lantern-wood-fungi-v1.png) | 지역 환경 참고 | `baseline.field.lantern-wood.fungi` | v1 | `fdac6b5bcea5fbe3871ec777140926e6b07203b497cabd512d1a978d15d1b249` |

## 지역 환경 참고 v1

- 상태: 2026-12-15 사용자 채택. 제작용 베이스라인이며 게임에 직접 표시하는 에셋은 아니다.
- 출처: OpenAI 내장 이미지 생성 `exec-1dbd46b0-2629-4843-8d25-57652e5b2193.png`. `image.ui.world-map.lantern-wood` v1 SHA-256 `ac8255e0f79ce8bb909ef24bbc72a6b273d70b5b5a91fc61b71cf7ea6d749678` — 숲의 청록·황금색과 빛나는 버섯·길. 참조 2: `image.backend.story.meadow-dewdrop-v1.webp` v1 SHA-256 `8d59a389d2e816c112744598f1bf5ddf0c938f6af4ab082d60d34f6d979a8850` — 가까운 전경과 뒤의 맥락을 잇는 구도만 참고한다.
- 근거: `slime-server-private/docs/design/world/cities/REGIONAL-LIFE.md`는 나방과 균사의 빛이 여행자의 길 이름에 남았다고 설명하며 야간 시야 버프를 가정하지 않는다. `slime-assets/assets/maps/field_tiles/lantern-wood.yaml`에는 버섯·고사리·오래된 나무가 배치되어 있다. 웨이포인트는 이슬온과 은빛 습지를 연결한다. 실제 위치·이동은 맵 원본을 따른다.
- 생성 지시: Use case: stylized-concept. Create a landscape environmental reference for Lantern Wood, a fantasy game field. Image 1 is its field thumbnail: retain the cool blue-green forest, warm softly glowing fungi at old tree roots, ferns and winding woodland path. Image 2 is another field's scene: use only its close foreground detail with the landscape visible behind, not its meadow, flowers or bright sky. In the foreground show a small cluster of gently luminous mushrooms beside an old tree root; behind it the path winds through trees and ferns. Refined 2D fantasy game illustration with fine warm brown outlines and soft cel shading. Simplify small details into clear grouped shapes while preserving subtle painted texture. Use gently softened shadow transitions, restrained highlights and material-appropriate texture. Keep silhouettes clear and readable. No people, animals, artificial lanterns, text, grid or UI. Atmospheric reference, not a precise map or a gameplay lighting effect.
- 검토: 나무뿌리 옆 빛나는 버섯과 고사리, 뒤로 이어지는 숲길이 보이며 인물·동물·인공 등불·문자는 없다. 버섯의 발광과 크기는 시각적 해석이며 실제 조명 효과·오브젝트 위치를 뜻하지 않는다.
- 사용 범위: 지역 분위기와 재질의 시각 참고. 세부 배치·실제 조망·통행 판정 및 게임 기능은 맵 원본과 설정을 따른다.
