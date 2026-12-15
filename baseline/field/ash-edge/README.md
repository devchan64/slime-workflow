# 잿빛 숲가 필드 참조 이미지

| 이미지 | 용도 | 관리 ID | 등록 버전 | SHA-256 |
|---|---|---|---|---|
| [ash-edge-v1.png](ash-edge-v1.png) | 필드 전경 | `image.ui.world-map.ash-edge` | v1 | `395aa2663c06de0467993cafc5aa631e4b9d07c591059250208022def193b04d` |
| [ash-edge-regrowth-v1.png](ash-edge-regrowth-v1.png) | 지역 환경 참고 | `baseline.field.ash-edge.regrowth` | v1 | `8a96e31dff7cae29014ab262c99ebb8a6f0dbc43cd7b632a5b844328bc183146` |

## 지역 환경 참고 v1

- 상태: 2026-12-15 사용자 채택. 제작용 베이스라인이며 게임에 직접 표시하는 에셋은 아니다.
- 출처: OpenAI 내장 이미지 생성 `exec-6dceb7f4-b89b-4f41-adf0-aa90d9449662.png`. `image.ui.world-map.ash-edge` v1 SHA-256 `395aa2663c06de0467993cafc5aa631e4b9d07c591059250208022def193b04d` — 그을린 그루터기와 밝은 새싹의 대비. 참조 2: `image.backend.story.meadow-dewdrop-v1.webp` v1 SHA-256 `8d59a389d2e816c112744598f1bf5ddf0c938f6af4ab082d60d34f6d979a8850` — 가까운 전경과 뒤의 환경을 잇는 구도만 참고한다.
- 근거: `slime-server-private/docs/design/world/cities/REGIONAL-LIFE.md`의 옛 산불 재층과 새싹; 현재 산불 이벤트를 뜻하지 않는다. `slime-server-private/docs/design/world-expansion/README.md`의 회복 중인 숲. `slime-assets/assets/maps/field_tiles/ash-edge.yaml`의 새싹·그을린 재생목·밑동·묻힌 고목·어린 나무. 실제 배치·통행은 맵 원본을 따른다.
- 생성 지시: Use case: stylized-concept. Create a landscape environmental reference for Ash Edge, a fantasy game field. Image 1 is its field thumbnail: retain the old charred stump, cool gray ash and contrast of fresh green shoots. Image 2 is another field's scene: use only its close foreground detail with the environment visible behind, not its meadow flowers, lake or buildings. Show a few green shoots emerging beside a weathered charred stump in the foreground; behind them a quiet recovering forest edge contains fallen deadwood and young saplings among gray ash. The old fire is long extinguished. Refined 2D fantasy game illustration with fine warm brown outlines and soft cel shading. Simplify small details into clear grouped shapes while preserving subtle painted texture. Use gently softened shadow transitions, restrained highlights and material-appropriate texture. Keep silhouettes clear and readable. No flames, smoke, embers, people, animals, text, grid or UI. Atmospheric reference, not a precise map or an active fire event.
- 검토: 그을린 그루터기와 새싹·고목·어린 나무가 보이고 불·연기·인물·문자는 없다. 식생의 수와 위치는 생성된 해석이다.
- 사용 범위: 지역 분위기와 재질의 시각 참고. 세부 배치·실제 조망·통행 판정 및 게임 기능은 맵 원본과 설정을 따른다.
