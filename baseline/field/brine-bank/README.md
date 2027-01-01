# 짠물둔덕 필드 참조 이미지

| 이미지 | 용도 | 관리 ID | 등록 버전 | SHA-256 |
|---|---|---|---|---|
| [brine-bank-eagle-view-main.png](brine-bank-eagle-view-main.png) | 필드 조감 참고 · r7 채택 | `baseline.field.brine-bank.eagle-view` | main | `c420925afeba33c2cb3a73dd62cc5ba7bbaee0c61c2bae881d7e0d38ec17ec15` |
| [brine-bank-world-scene-v1.png](brine-bank-world-scene-v1.png) | 세계관 장면: 젖은 포대를 옮기는 마른 둔덕 | `baseline.field.brine-bank.world-scene` | v1 | `5b22caa57935779e2210eb5063f65fdc5953651f06122dc72433c1b7945404d2` |
| [brine-bank-battleaction-main.png](brine-bank-battleaction-main.png) | 전투 액션 카드 배경 · r27.1 채택 | `baseline.field.brine-bank.battleaction` | main | `5250fd7027514d1e9dadd6fdfe3d3cf5a14493b611c5a2a3dd60de955189209c` |

ImageGen · 검수 리포트 `field-action-texture-16-20-r27-1`에서 승인한 액션 카드 배경 원화.

2026-12-31 검수 리포트 `field-eagle-texture-05-r1`에서 승인한 ImageGen r7을 조감도 main으로 채택했다. 생성 원본은 `exec-6c943573-56a1-4508-9555-09d4ef6ab5e8.png`이다.

2026-12-21 화풍 재검수 후 OpenAI Images API로 새로 제작했다. [brine-bank-world-scene-v1.png](brine-bank-world-scene-v1.png) — v1 채택. 아래의 이전 제작 기록은 당시 원본 기준이다.

## 필드 조감 참고 v1

- 상태: 2026-12-15 사용자 채택. 제작용 베이스라인이며 게임에 직접 표시하는 등록 에셋은 아니다.
- 출처: OpenAI 이미지 편집 작업 `2026-12-15_22-30-15-20934098`. 짠물둔덕 전체 맵 PNG SHA-256 `8948b03a27ec1b3dcee5eed35a8adc2c65fc63ce815b1c5b50f5ffc006a1c791`를 직접 참조했다.
- 근거: `regional-expansion.yaml`의 염수 웅덩이와 자갈 둔덕, `REGIONAL-LIFE.md`의 육로 인계와 젖은 포대, 등록된 `field_waypoints/brine-bank.yaml`의 조약돌 물가·소금여울 연결과 기존 전경·화물 참고를 활용했다.
- 검토 및 사용 범위: 밝은 자갈과 소금 지면, 청록 염수, 둔덕과 길 옆 운반 물품이 보인다. 주변의 바위·식생과 수면의 시각적 깊이는 생성된 해석이다. 지역 분위기와 구성 참고로 사용하며 실제 배치·통행과 물 타일의 차단 여부는 등록 맵 원본을 따른다.

## 이전 지역 환경 참고 v1 — 제작 이력

- 상태: 2026-12-15 사용자 채택. 세계관 참고 삽화와 구도가 겹쳐 현행 목록에서는 제외했다. [이전 화물 원화](https://github.com/devchan64/slime-workflow/blob/226a352c55a00cafaa3651e6c9a9c28ab4f62cb3/baseline/field/brine-bank/brine-bank-cargo-v1.png)는 Git 이력에 남아 있고, 월드맵 썸네일은 워크플로의 링크만 제거했다.
- 출처: OpenAI 내장 이미지 생성 `exec-c1c8e216-d667-4e7c-b952-384d31ff00c6.png`. `image.ui.world-map.brine-bank` v1 SHA-256 `c7ff7a4a636155b0d38d041f520c64d8794e26411d833de9f210c6b835d0382a` — 밝은 자갈 둔덕·청록 염수와 흰 가장자리. 참조 2: `image.backend.story.meadow-dewdrop-v1.webp` v1 SHA-256 `8d59a389d2e816c112744598f1bf5ddf0c938f6af4ab082d60d34f6d979a8850` — 가까운 전경과 배경 맥락을 잇는 구도만 참고한다.
- 근거: `https://github.com/devchan64/slime-server-private/blob/main/data/design/world/regional-expansion.yaml`의 염수 웅덩이와 자갈 둔덕. `slime-lore/world/cities/REGIONAL-LIFE.md`의 육로 인계와 젖은 포대·운송 중량 차이, 물 타일 통행 불가. `slime-assets/assets/maps/field_tiles/brine-bank.yaml`의 자갈·염수·소금 껍질·운반 통·상자. 실제 배치·통행은 맵 원본을 따른다.
- 생성 지시: Use case: stylized-concept. Create a landscape environmental reference for Brine Bank, a fantasy game field. Image 1 is its field thumbnail: retain pale gravel banks, white salt crust and a calm turquoise brine pool. Image 2 is another field's scene: use only its close foreground detail with the environment visible behind, not its meadow flowers, road or buildings. Show a damp plain transport sack and a small wooden carrying bucket on a pale gravel bank in the foreground, with a white salt edge and quiet turquoise brine pool behind. Refined 2D fantasy game illustration with fine warm brown outlines and soft cel shading. Simplify small details into clear grouped shapes while preserving subtle painted texture. Use gently softened shadow transitions, restrained highlights and material-appropriate texture. Keep silhouettes clear and readable. No people, animals, boats, bridges, buildings, text, grid or UI. Atmospheric reference, not a precise map or a water traversal mechanic.
- 검토: 젖은 포대와 나무 통, 자갈·흰 염분 가장자리·청록 수면이 보이고 인물·배·다리·문자는 없다. 전경 풀과 통의 내용·정확한 위치는 생성된 해석이며 수면의 통행을 뜻하지 않는다.
- 사용 범위: 지역 분위기와 재질의 시각 참고. 세부 배치·실제 조망·통행 판정 및 게임 기능은 맵 원본과 설정을 따른다.

## 세계관 참고 삽화 v1 — 젖은 포대를 옮기는 마른 둔덕

- 상태: 2026-12-17 사용자 채택. 관리 ID `baseline.field.brine-bank.world-scene`, 버전 `v1`, 1536×1024 PNG.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-17_04-43-42-70e0d4de`.
- 직접 참조 순서: `brine-bank-cargo-v1.png` (`19596e83b13586236ef4305303d768c20523b1dad0ff9d923c7eec62b15287c8`), `brine-bank-v1.png` (`c7ff7a4a636155b0d38d041f520c64d8794e26411d833de9f210c6b835d0382a`), `brine-bank-eagle-view-v1.png` (`190d946d6525584cf2c7192bf200ec6f79acab68529387cf3ac5f173ecdf9a9f`).
- 사용 범위: 염수 웅덩이 위의 자갈 둔덕에서 젖은 포대를 마른 쪽으로 따로 세운다. 작업 소품은 육지에 놓인다. 그림은 제작용 콘셉트이며 확정 게임 배치·판정이 아니다.
