# 흰소금벌 필드 참조 이미지

| 이미지 | 용도 | 관리 ID | 등록 버전 | SHA-256 |
|---|---|---|---|---|
| [salt-flat-eagle-view-main.png](salt-flat-eagle-view-main.png) | 필드 조감 참고 · r6 채택 | `baseline.field.salt-flat.eagle-view` | main | `76c9eb959630b98bf3c3c1ed92f657af832394e8d0cb3b545507fd21608fe2cc` |
| [salt-flat-world-scene-v1.png](salt-flat-world-scene-v1.png) | 세계관 장면: 소금 껍질과 얕은 염수의 건조선 · 이미지젠 r5 채택 | `baseline.field.salt-flat.world-scene` | v1 | `3b59015d1c34f4e38de2b383ee7477a7c20a2072b50cbb6f9abfd659fd85d7d5` |
| [salt-flat-battleaction-main.png](salt-flat-battleaction-main.png) | 전투 액션 카드 배경 · r27.1 채택 | `baseline.field.salt-flat.battleaction` | main | `84320c8b53634d84cee48500484c144ed1e52e371b21aedf874c039ba8acc24b` |

ImageGen · 검수 리포트 `field-action-texture-21-25-r27-1`에서 승인한 액션 카드 배경 원화.

2026-12-31 검수 리포트 `field-eagle-texture-05-r1`에서 승인한 ImageGen r6을 조감도 main으로 채택했다. 생성 원본은 `exec-8144509a-27d9-4f2a-aabd-3f5678c7e884.png`이다.

## 필드 조감 참고 v1

- 상태: 2026-12-15 사용자 채택. 제작용 베이스라인이며 게임에 직접 표시하는 등록 에셋은 아니다.
- 출처: OpenAI 이미지 편집 작업 `2026-12-15_22-10-23-3eba69e3`. 직접 참조한 조감 원화 `2026-12-15_22-02-44-33e76e53` SHA-256 `69c02c72eb4bd1af0f5e72e361b98b858a96dbd9b263611d3c3dbd5e63ed5e1b`는 전체 맵 PNG SHA-256 `e321c678ffc0af4c47c50fc656fa1aa88dc559b3225ab0d57450803b91352170`를 참조해 생성했다.
- 근거: `regional-expansion.yaml`의 얕은 염수와 마른 땅의 경계, `REGIONAL-LIFE.md`의 건조 상태 관찰, 등록된 `field_waypoints/salt-flat.yaml`의 소금여울 연결과 기존 전경·지역 참고의 소금 껍질 및 염생 관목을 참고했다.
- 검토 및 사용 범위: 마른 모래·흰 소금 껍질·청록색 염수의 전이와 낮은 관목, 기존 건물과 소품이 보이며 길은 주변 지면에 부드럽게 이어진다. 실제 배치·통행과 수집 기능은 등록 맵 원본과 설정을 따른다.

## 이전 지역 환경 참고 v1 — 제작 이력

- 상태: 2026-12-15 사용자 채택. 제작용 베이스라인이며 게임에 직접 표시하는 에셋은 아니다.
- 출처: OpenAI 내장 이미지 생성 `exec-6d4c0a74-c9ff-4d8e-bbfd-a0c9b7cc0ab3.png`. `image.ui.world-map.salt-flat` v1 SHA-256 `d09aa163b2bc8676b01516d6ff49ac64798d5531a32b4dc6c9ebf5f523ad5efb` — 흰 갈라진 소금 지면·청록 염수 경계. 참조 2: `image.backend.story.meadow-dewdrop-v1.webp` v1 SHA-256 `8d59a389d2e816c112744598f1bf5ddf0c938f6af4ab082d60d34f6d979a8850` — 가까운 전경과 뒤의 환경을 잇는 구도만 참고한다.
- 근거: `https://github.com/devchan64/slime-server-private/blob/main/data/design/world/regional-expansion.yaml`의 얕은 염수와 마른 땅의 경계. `slime-lore/world/cities/REGIONAL-LIFE.md`의 건조 상태 관찰·염수와 마른 지면의 변화, 소금 무한 수집 기능 없음. `slime-assets/assets/maps/field_tiles/salt-flat.yaml`의 소금 껍질·잔잔한 염수·마른 모래와 염생 관목. 실제 배치·통행은 맵 원본을 따른다.
- 생성 지시: Use case: stylized-concept. Create a landscape environmental reference for Salt Flat, a fantasy game field. Image 1 is its field thumbnail: retain the pale cracked salt crust, calm turquoise shallow brine and open sky. Image 2 is another field's scene: use only its close foreground detail with the environment visible behind, not its meadow, flowers or buildings. Show the textured edge where dry white salt crust meets a still shallow brine pool in the foreground, continuing into an open flat landscape. A sparse low salt-tolerant shrub may sit on dry ground. Refined 2D fantasy game illustration with fine warm brown outlines and soft cel shading. Simplify small details into clear grouped shapes while preserving subtle painted texture. Use gently softened shadow transitions, restrained highlights and material-appropriate texture. Keep silhouettes clear and readable. No people, animals, tools, buildings, text, grid or UI. Atmospheric reference, not a precise map, real-time water-level change or salt collection mechanic.
- 검토: 흰 소금 껍질과 청록 염수·낮은 관목이 보이고 인물·도구·건물·문자는 없다. 수면의 범위와 관목 위치는 생성된 해석이며 실제 통행·수집·실시간 변화를 뜻하지 않는다.
- 사용 범위: 지역 분위기와 재질의 시각 참고. 세부 배치·실제 조망·통행 판정 및 게임 기능은 맵 원본과 설정을 따른다.

## 세계관 참고 삽화 v1 — 소금 껍질과 얕은 염수의 건조선

- 상태: 2026-12-17 사용자 채택. 관리 ID `baseline.field.salt-flat.world-scene`, 버전 `v1`, 1536×1024 PNG.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-17_04-43-42-687a3988`.
- 직접 참조 순서: `salt-flat-edge-v1.png` (`94d718fe4b1806d9b260152a011d8ca57f413eae750ceba4a527154563aaf154`), `salt-flat-v1.png` (`d09aa163b2bc8676b01516d6ff49ac64798d5531a32b4dc6c9ebf5f523ad5efb`), `salt-flat-eagle-view-v1.png` (`3f0786956de6d0cce2f00c767bbbbc79f24c5c6d59b665431df1e982f8296cf4`).
- 사용 범위: 하얀 소금층·축축한 경계·청록 염수를 층으로 나누고, 낮은 관목과 마른 관찰 자리를 남긴다. 그림은 제작용 콘셉트이며 확정 게임 배치·판정이 아니다.

## 현행 파일과 제작 이력

- `salt-flat-v1.png` — 기록 SHA-256 `d09aa163b2bc8676b01516d6ff49ac64798d5531a32b4dc6c9ebf5f523ad5efb`. 현행 베이스라인에 파일이 없다.
- `salt-flat-edge-v1.png` — 기록 SHA-256 `94d718fe4b1806d9b260152a011d8ca57f413eae750ceba4a527154563aaf154`. 현행 베이스라인에 파일이 없다.
