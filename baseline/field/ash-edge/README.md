# 잿빛 숲가 필드 참조 이미지

| 이미지 | 용도 | 관리 ID | 확정 버전 | SHA-256 |
|---|---|---|---|---|
| [ash-edge-eagle-view-v1.png](ash-edge-eagle-view-v1.png) | 필드 조감 보완 · 이미지젠 r5 채택 | `baseline.field.ash-edge.eagle-view` | v1 | `41e8e85a0a8df07409d1b76917582e48fbf478b4e8a34a5bd2d11f59765e40fe` |
| [ash-edge-world-scene-v1.png](ash-edge-world-scene-v1.png) | 세계관 장면: 잿층과 새잎의 경계 · 이미지젠 r6 채택 | `baseline.field.ash-edge.world-scene` | v1 | `02e5599810e97a9eb1cbe42cf0642002ff11bce8049c49b8333824c6344167a3` |
| [ash-edge-battleaction-main.png](ash-edge-battleaction-main.png) | 전투 액션 카드 배경 · r27.1 채택 | `baseline.field.ash-edge.battleaction` | main | `c01822b28a8ac33226b2a3262528fe51eb14916de7fc932176dc1cb7ac9febd2` |

ImageGen · 검수 리포트 `field-action-texture-11-15-r27-1`에서 승인한 액션 카드 배경 원화.

### 필드 화풍 3차 검수 당시의 채택 기록

- 이미지젠 · [ash-edge-world-scene-v1.png](ash-edge-world-scene-v1.png)

## 필드 조감 참고 v1

- 상태: 2026-12-16 사용자 채택. 초기 v1의 출처는 아래 제작 이력을 참고한다.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 작업 `2026-12-16_20-58-48-3255c8e2`, 1536×1024 PNG. 직접 참조는 이 목록의 필드 조감 v1과 지역 환경 참고 v1이다.
- 사용 범위: 포장처럼 보이던 재층을 고운 재와 흙으로 표현하고, 그을린 밑동과 어린 나무 사이로 이어지는 숲의 회복을 원경에서 참고한다. 실제 지형·배치·통행은 맵 원본을 따르며, 게임 런타임에는 등록하지 않는다.

## 이전 필드 조감 참고 v1 — 제작 이력

- 상태: 2026-12-15 사용자 채택. 제작용 베이스라인이며 게임에 직접 표시하는 등록 에셋은 아니다.
- 출처: OpenAI 이미지 편집 작업 `2026-12-15_21-18-17-c01f1f2f`. 직접 참조한 기존 조감 원화 `2026-12-15_21-08-21-8cddd913` SHA-256 `570e5407cb082f8ae099734d3d0d6433b2dc2463f76d2141bfd20e0180299adb`는 전체 맵 PNG SHA-256 `cae975c1558d93fabe44c2437270370f7b65d18740c135bb6e0160114a154b3e`를 참조해 생성했다.
- 근거: `REGIONAL-LIFE.md`의 옛 산불 재층과 새싹, 월드 확장 설계의 회복 중인 숲, `slime-assets/assets/maps/field_waypoints/ash-edge.yaml`의 식은 잿길·강모 능선 연결과 기존 지역 베이스라인의 그을린 고목·밑동·새싹을 참고했다.
- 검토 및 사용 범위: 회색 재층과 살아 있는 수목 사이의 전이가 보이고 길 끝의 원형 표시는 제거됐다. 재층에는 여전히 돌 포장처럼 보이는 반복 무늬가 남아 있으므로 실제 포장 지형의 근거로 사용하지 않는다. 분위기와 전체 구성의 시각 참고이며 실제 배치·연결·통행 판정은 등록 맵 원본을 따른다.

## 이전 지역 환경 참고 v1 — 제작 이력

- 상태: 2026-12-15 사용자 채택. 제작용 베이스라인이며 게임에 직접 표시하는 에셋은 아니다.
- 출처: OpenAI 내장 이미지 생성 `exec-6dceb7f4-b89b-4f41-adf0-aa90d9449662.png`. `image.ui.world-map.ash-edge` v1 SHA-256 `395aa2663c06de0467993cafc5aa631e4b9d07c591059250208022def193b04d` — 그을린 그루터기와 밝은 새싹의 대비. 참조 2: `image.backend.story.meadow-dewdrop-v1.webp` v1 SHA-256 `8d59a389d2e816c112744598f1bf5ddf0c938f6af4ab082d60d34f6d979a8850` — 가까운 전경과 뒤의 환경을 잇는 구도만 참고한다.
- 근거: `slime-lore/world/cities/REGIONAL-LIFE.md`의 옛 산불 재층과 새싹; 현재 산불 이벤트를 뜻하지 않는다. `https://github.com/devchan64/slime-server-private/blob/main/docs/design/world-expansion/README.md`의 회복 중인 숲. `slime-assets/assets/maps/field_tiles/ash-edge.yaml`의 새싹·그을린 재생목·밑동·묻힌 고목·어린 나무. 실제 배치·통행은 맵 원본을 따른다.
- 생성 지시: Use case: stylized-concept. Create a landscape environmental reference for Ash Edge, a fantasy game field. Image 1 is its field thumbnail: retain the old charred stump, cool gray ash and contrast of fresh green shoots. Image 2 is another field's scene: use only its close foreground detail with the environment visible behind, not its meadow flowers, lake or buildings. Show a few green shoots emerging beside a weathered charred stump in the foreground; behind them a quiet recovering forest edge contains fallen deadwood and young saplings among gray ash. The old fire is long extinguished. Refined 2D fantasy game illustration with fine warm brown outlines and soft cel shading. Simplify small details into clear grouped shapes while preserving subtle painted texture. Use gently softened shadow transitions, restrained highlights and material-appropriate texture. Keep silhouettes clear and readable. No flames, smoke, embers, people, animals, text, grid or UI. Atmospheric reference, not a precise map or an active fire event.
- 검토: 그을린 그루터기와 새싹·고목·어린 나무가 보이고 불·연기·인물·문자는 없다. 식생의 수와 위치는 생성된 해석이다.
- 사용 범위: 지역 분위기와 재질의 시각 참고. 세부 배치·실제 조망·통행 판정 및 게임 기능은 맵 원본과 설정을 따른다.

## 세계관 참고 삽화 v1 — 잿층과 새잎의 경계

- 상태: 2026-12-17 사용자 채택. 관리 ID `baseline.field.ash-edge.world-scene`, 버전 `v1`, 1536×1024 PNG.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-17_04-43-42-dee08626`.
- 직접 참조 순서: `ash-edge-regrowth-v1.png` (`8a96e31dff7cae29014ab262c99ebb8a6f0dbc43cd7b632a5b844328bc183146`), `ash-edge-v1.png` (`395aa2663c06de0467993cafc5aa631e4b9d07c591059250208022def193b04d`).
- 사용 범위: 그을린 그루터기 뒤로 어린 나무가 올라오는 숲가. 고운 재와 살아난 흙이 한 화면에서 이어진다. 그림은 제작용 콘셉트이며 확정 게임 배치·판정이 아니다.

## 현행 파일과 제작 이력

- `ash-edge-eagle-view-v1.png`는 현행 확정본 v1이다. 채택 당시 등록 버전은 v2였으며 원본과 SHA-256을 유지했다.
- `ash-edge-v1.png` — 기록 SHA-256 `395aa2663c06de0467993cafc5aa631e4b9d07c591059250208022def193b04d`. 현행 베이스라인에 파일이 없다.
- `ash-edge-regrowth-v1.png` — 기록 SHA-256 `8a96e31dff7cae29014ab262c99ebb8a6f0dbc43cd7b632a5b844328bc183146`. 현행 베이스라인에 파일이 없다.
- `ash-edge-eagle-view-v1.png` — 기록 SHA-256 `3255c8e246941c40b38ee1e1ea9ce5abef348d0f8b08c9eaf8808fb12510ef0c`. 같은 경로에 다른 판본이 있다.
