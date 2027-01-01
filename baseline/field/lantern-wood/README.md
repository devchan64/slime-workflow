# 등불 숲 필드 참조 이미지

| 이미지 | 용도 | 관리 ID | 등록 버전 | SHA-256 |
|---|---|---|---|---|
| [lantern-wood-eagle-eye-main.png](lantern-wood-eagle-eye-main.png) | 필드 전체 조감도 · r7 채택 | `baseline.field.lantern-wood.eagle-eye` | main | `aece4a3e1ff1405e403f30f018840a5f8a45983edf3cc24e802782f37e161d0d` |
| [lantern-wood-trail-lighting-main.png](lantern-wood-trail-lighting-main.png) | 숲길 야간 조명 · 국소 참고 | `baseline.field.lantern-wood.trail-lighting` | main | `7bb4e74de1ade5e308deb5d16abffb11698aff69925ca0d50d119de3a2b37312` |
| [lantern-wood-world-scene-v1.png](lantern-wood-world-scene-v1.png) | 세계관 장면: 숲길의 여러 빛무리 | `baseline.field.lantern-wood.world-scene` | v1 | `f140355087df2221705d0489e62f8028c6e37e094c657c57f045444d4a9f589e` |
| [lantern-wood-battleaction-main.png](lantern-wood-battleaction-main.png) | 전투 액션 카드 배경 · r27.1 채택 | `baseline.field.lantern-wood.battleaction` | main | `119c8f4279a3b165b6d8896ba71b4af341b671030502dce0db89c9cc678d075e` |

ImageGen · 검수 리포트 `field-action-texture-16-20-r27-1`에서 승인한 액션 카드 배경 원화.

## 필드 전체 조감도 main

북쪽은 화면 위다. 중앙 결계탑 앞 삼거리에서 서쪽 이슬온, 동쪽 달돌밭, 남쪽 은빛 습지로 이어진다. 동쪽 이동 제한은 유지한다. 이전 조감도 v1은 숲길 야간 조명 자료로 재분류했다. 게임 맵은 유지한다.

2026-12-31 검수 리포트 `field-eagle-wide-01-r1`에서 승인한 ImageGen r7을 채택했다. 생성 원본은 `exec-510b6a3c-fd46-4c19-a8f0-1a80d7c5cd50.png`이다.

## 이전 지역 환경 참고 v1 — 제작 이력

- 상태: 2026-12-15 사용자 채택. 제작용 베이스라인이며 게임에 직접 표시하는 에셋은 아니다.
- 출처: OpenAI 내장 이미지 생성 `exec-1dbd46b0-2629-4843-8d25-57652e5b2193.png`. `image.ui.world-map.lantern-wood` v1 SHA-256 `ac8255e0f79ce8bb909ef24bbc72a6b273d70b5b5a91fc61b71cf7ea6d749678` — 숲의 청록·황금색과 빛나는 버섯·길. 참조 2: `image.backend.story.meadow-dewdrop-v1.webp` v1 SHA-256 `8d59a389d2e816c112744598f1bf5ddf0c938f6af4ab082d60d34f6d979a8850` — 가까운 전경과 뒤의 맥락을 잇는 구도만 참고한다.
- 근거: `slime-lore/world/cities/REGIONAL-LIFE.md`는 나방과 균사의 빛이 여행자의 길 이름에 남았다고 설명하며 야간 시야 버프를 가정하지 않는다. `slime-assets/assets/maps/field_tiles/lantern-wood.yaml`에는 버섯·고사리·오래된 나무가 배치되어 있다. 웨이포인트는 이슬온과 은빛 습지를 연결한다. 실제 위치·이동은 맵 원본을 따른다.
- 생성 지시: Use case: stylized-concept. Create a landscape environmental reference for Lantern Wood, a fantasy game field. Image 1 is its field thumbnail: retain the cool blue-green forest, warm softly glowing fungi at old tree roots, ferns and winding woodland path. Image 2 is another field's scene: use only its close foreground detail with the landscape visible behind, not its meadow, flowers or bright sky. In the foreground show a small cluster of gently luminous mushrooms beside an old tree root; behind it the path winds through trees and ferns. Refined 2D fantasy game illustration with fine warm brown outlines and soft cel shading. Simplify small details into clear grouped shapes while preserving subtle painted texture. Use gently softened shadow transitions, restrained highlights and material-appropriate texture. Keep silhouettes clear and readable. No people, animals, artificial lanterns, text, grid or UI. Atmospheric reference, not a precise map or a gameplay lighting effect.
- 검토: 나무뿌리 옆 빛나는 버섯과 고사리, 뒤로 이어지는 숲길이 보이며 인물·동물·인공 등불·문자는 없다. 버섯의 발광과 크기는 시각적 해석이며 실제 조명 효과·오브젝트 위치를 뜻하지 않는다.
- 사용 범위: 지역 분위기와 재질의 시각 참고. 세부 배치·실제 조망·통행 판정 및 게임 기능은 맵 원본과 설정을 따른다.

## 숲길 야간 조명 main

- 상태: 2026-12-16 사용자 채택. 기존 균류 근경을 대체하지 않는 제작용 베이스라인이다.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-16_18-23-25-d7e519ab`, 1536×1024 PNG. 직접 참조는 앞선 등불 숲 발광 보강본(`2026-12-16_18-21-59-724f57ff`, SHA-256 `d7e519abcb2dcf5018d218ac4d2a1801d2a548fa607f927d5a74ae151b6815b5`)과 위 지역 환경 참고 v1이다.
- 사용 범위: 숲길의 자연 광원이 길 양옆, 수관 틈, 뿌리와 먼 공터에 여러 밝기의 빛무리로 보이는 표현을 참고한다. 반딧불과 세부 발광은 시각적 해석이며 실제 조명·배치·통행 효과를 뜻하지 않는다. 게임 런타임에는 등록하지 않는다.

## 세계관 참고 삽화 v1 — 숲길의 여러 빛무리

- 상태: 2026-12-17 제작용 베이스라인 반영. 1536×1024 PNG.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-17_04-25-35-ba29dbf2`.
- 직접 참조 순서: `lantern-wood-fungi-v1.png` (`fdac6b5bcea5fbe3871ec777140926e6b07203b497cabd512d1a978d15d1b249`), `lantern-wood-v1.png` (`ac8255e0f79ce8bb909ef24bbc72a6b273d70b5b5a91fc61b71cf7ea6d749678`), `lantern-wood-eagle-eye-v1.png` (`7e79de028574d27ba409025e5239dca07b34e90340a78a98e519c4a9e9e32dcf`).
- 사용 범위: 낮은 시점에서 뿌리와 수관에 흩어진 빛무리, 나방과 길의 어두운 구간을 참고한다. 게임 조명이나 실제 배치를 뜻하지 않는다.

## 현행 파일과 제작 이력

- `lantern-wood-v1.png` — 기록 SHA-256 `ac8255e0f79ce8bb909ef24bbc72a6b273d70b5b5a91fc61b71cf7ea6d749678`. 현행 베이스라인에 파일이 없다.
- `lantern-wood-fungi-v1.png` — 기록 SHA-256 `fdac6b5bcea5fbe3871ec777140926e6b07203b497cabd512d1a978d15d1b249`. 현행 베이스라인에 파일이 없다.
