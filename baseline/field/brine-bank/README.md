# 짠물둔덕 필드 참조 이미지

| 이미지 | 용도 | 관리 ID | 등록 버전 | SHA-256 |
|---|---|---|---|---|
| [brine-bank-v1.png](brine-bank-v1.png) | 필드 전경 | `image.ui.world-map.brine-bank` | v1 | `c7ff7a4a636155b0d38d041f520c64d8794e26411d833de9f210c6b835d0382a` |
| [brine-bank-cargo-v1.png](brine-bank-cargo-v1.png) | 지역 환경 참고 | `baseline.field.brine-bank.cargo` | v1 | `19596e83b13586236ef4305303d768c20523b1dad0ff9d923c7eec62b15287c8` |

## 지역 환경 참고 v1

- 상태: 2026-12-15 사용자 채택. 제작용 베이스라인이며 게임에 직접 표시하는 에셋은 아니다.
- 출처: OpenAI 내장 이미지 생성 `exec-c1c8e216-d667-4e7c-b952-384d31ff00c6.png`. `image.ui.world-map.brine-bank` v1 SHA-256 `c7ff7a4a636155b0d38d041f520c64d8794e26411d833de9f210c6b835d0382a` — 밝은 자갈 둔덕·청록 염수와 흰 가장자리. 참조 2: `image.backend.story.meadow-dewdrop-v1.webp` v1 SHA-256 `8d59a389d2e816c112744598f1bf5ddf0c938f6af4ab082d60d34f6d979a8850` — 가까운 전경과 배경 맥락을 잇는 구도만 참고한다.
- 근거: `slime-server-private/docs/design/world/regional-expansion.yaml`의 염수 웅덩이와 자갈 둔덕. `slime-server-private/docs/design/world/cities/REGIONAL-LIFE.md`의 육로 인계와 젖은 포대·운송 중량 차이, 물 타일 통행 불가. `slime-assets/assets/maps/field_tiles/brine-bank.yaml`의 자갈·염수·소금 껍질·운반 통·상자. 실제 배치·통행은 맵 원본을 따른다.
- 생성 지시: Use case: stylized-concept. Create a landscape environmental reference for Brine Bank, a fantasy game field. Image 1 is its field thumbnail: retain pale gravel banks, white salt crust and a calm turquoise brine pool. Image 2 is another field's scene: use only its close foreground detail with the environment visible behind, not its meadow flowers, road or buildings. Show a damp plain transport sack and a small wooden carrying bucket on a pale gravel bank in the foreground, with a white salt edge and quiet turquoise brine pool behind. Refined 2D fantasy game illustration with fine warm brown outlines and soft cel shading. Simplify small details into clear grouped shapes while preserving subtle painted texture. Use gently softened shadow transitions, restrained highlights and material-appropriate texture. Keep silhouettes clear and readable. No people, animals, boats, bridges, buildings, text, grid or UI. Atmospheric reference, not a precise map or a water traversal mechanic.
- 검토: 젖은 포대와 나무 통, 자갈·흰 염분 가장자리·청록 수면이 보이고 인물·배·다리·문자는 없다. 전경 풀과 통의 내용·정확한 위치는 생성된 해석이며 수면의 통행을 뜻하지 않는다.
- 사용 범위: 지역 분위기와 재질의 시각 참고. 세부 배치·실제 조망·통행 판정 및 게임 기능은 맵 원본과 설정을 따른다.
