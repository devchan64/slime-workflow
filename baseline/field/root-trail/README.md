# 뿌리 오솔길 필드 참조 이미지

| 이미지 | 용도 | 관리 ID | 등록 버전 | SHA-256 |
|---|---|---|---|---|
| [root-trail-eagle-view-main.png](root-trail-eagle-view-main.png) | 필드 전체 조감도 · r7 채택 | `baseline.field.root-trail.eagle-view` | main | `61892a4a9cf2d5f18376c0d9c35d10dc6c07b915ee10e11cadc1b782950ebb20` |
| [root-trail-exposed-roots-main.png](root-trail-exposed-roots-main.png) | 노출된 나무뿌리 · 국소 참고 | `baseline.field.root-trail.exposed-roots` | main | `56b0a63815402d43d8b4ea1721b01575c4f73227d86463ab165c6fb621c5a873` |
| [root-trail-world-scene-v1.png](root-trail-world-scene-v1.png) | 세계관 장면: 뿌리 아래 남은 옛 수레 홈 · r5 채택 | `baseline.field.root-trail.world-scene` | v1 | `9affdc8ab1c4292401c13ba04a337e82ab633a57ec00a31347bb4be5d6fd02e3` |
| [root-trail-battleaction-main.png](root-trail-battleaction-main.png) | 전투 액션 카드 배경 · r27.1 채택 | `baseline.field.root-trail.battleaction` | main | `21ca37efba2b14f5da9b1180e45bd3a8c28f753f4aba3aef1bff87dc1a7d6834` |

ImageGen · 검수 리포트 `field-action-texture-11-15-r27-1`에서 승인한 액션 카드 배경 원화.

## 필드 전체 조감도 main

북쪽은 화면 위다. 중앙 결계탑에서 북쪽 이끼 공터와 남쪽 푸른 숲으로 이어진다. 서쪽 샛길은 큰 나무뿌리에서 끝난다.

검수 리포트 `field-eagle-wide-04-r1`에서 승인한 ImageGen r7을 전체 조감도로 채택했다. 생성 원본은 `exec-a12871ec-a747-4003-a7db-7cf7356d4919.png`이다. 기존 조감도는 노출된 나무뿌리의 국소 참고 원화로 재분류했다.

## 노출된 나무뿌리 main

- 상태: 2026-12-15 사용자 채택. 제작용 베이스라인이며 게임에 직접 표시하는 등록 에셋은 아니다.
- 출처: OpenAI 이미지 편집 작업 `2026-12-15_23-06-56-4c04f0b8`. 뿌리 오솔길 전체 맵 PNG SHA-256 `77395a725721a7b99df43f72a127926f9b70be6fceafa10ed4b5359059c87aba`를 직접 참조했다.
- 근거: `REGIONAL-LIFE.md`와 `OLD-ROADS-AND-LANDMARKS.md`의 뿌리에 덮인 옛 수레 자국, 등록된 `field_waypoints/root-trail.yaml`의 푸른 숲·이끼 공터 연결 및 평탄한 지형과 중앙 결계탑을 참고했다.
- 검토 및 사용 범위: 숲길과 나무뿌리, 식생과 중앙의 탑이 보인다. 탑은 등록 결계탑보다 폐허처럼 표현됐고, 자국이 뿌리에 덮인 모습은 뚜렷하지 않다. 식생과 탑의 외형은 생성된 해석이며, 실제 배치·통행과 결계탑 외형은 등록 맵과 에셋을 따른다.

## 이전 지역 환경 참고 v1 — 제작 이력

- 상태: 2026-12-15 사용자 채택. 제작용 베이스라인이며 게임에 직접 표시하는 에셋은 아니다.
- 출처: OpenAI 내장 이미지 생성 `exec-1c4d3836-90a2-441c-b7ed-8d71e3ff16f7.png`. `image.ui.world-map.root-trail` v1 SHA-256 `fc18ea535e6d47901d536a9c5af1c0134340aa390cfc2b6af240fc3a93c2adc6` — 이끼 낀 뿌리·흙길·색감. 참조 2: `image.backend.story.meadow-cart-tracks-v1.webp` v1 SHA-256 `6e2685a44e29ae84d558ecbef0ca184464a43313e0ecd1f378a82051bd92185f` — 가까운 수레 자국 장면의 구성과 표현만 참고한다.
- 근거: `slime-lore/world/cities/REGIONAL-LIFE.md`의 뿌리에 덮인 수레 자국과 옛 물류; 길 뚫기·나무 파괴는 별도 기능. `slime-system-docs/world/battlefields/root-trail-region-data.md`는 야외 맵에 배치된 빌보드가 없어 썸네일과 숲 에셋을 참고했다고 명시하며 이끼 숲·낙엽·흙길을 구분한다. `slime-assets/assets/maps/field_waypoints/root-trail.yaml`은 푸른 숲과 이끼 공터를 연결한다. 이미지의 식생은 야외 맵 배치의 증거가 아니다.
- 생성 지시: Use case: stylized-concept. Create a landscape environmental reference for Root Trail, a fantasy game field. Image 1 is its field thumbnail: retain the forest path framed by old mossy roots and green woodland colors. Image 2 is another field's illustration: use only its close traveler-height cart-track composition and rendering approach, not its meadow, flowers, lake or buildings. Show faint old wheel ruts in a dirt woodland path, partly covered by living tree roots and fallen leaves, with the path continuing into the forest. The tracks are traces of old transport, not active construction. Refined 2D fantasy game illustration with fine warm brown outlines and soft cel shading. Simplify small details into clear grouped shapes while preserving subtle painted texture. Use gently softened shadow transitions, restrained highlights and material-appropriate texture. Keep silhouettes clear and readable. No people, animals, carts, buildings, text, grid or UI. Atmospheric reference, not a precise map or a tree-clearing mechanic.
- 검토: 이끼 낀 뿌리가 수레 자국을 가로지르고 숲길이 이어진다. 인물·동물·수레·건물·문자는 없다. 요청한 가로 구도와 달리 정사각형에 가까운 결과이며 자국은 다소 선명하다. 숲의 배치·통행은 미확정이고
- 사용 범위: 지역 분위기와 재질의 시각 참고. 세부 배치·실제 조망·통행 판정 및 게임 기능은 맵 원본과 설정을 따른다.

## 세계관 참고 삽화 v1 — 뿌리 아래 남은 옛 수레 홈

- 상태: 2026-12-17 사용자 채택. 관리 ID `baseline.field.root-trail.world-scene`, 버전 `v1`, 1536×1024 PNG.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-17_04-43-42-64ad801d`.
- 직접 참조 순서: `root-trail-ruts-v1.png` (`d7eb8c1b2122d95468a6166a04434a4365622217223851812354ce6a9eaea1d6`), `root-trail-v1.png` (`fc18ea535e6d47901d536a9c5af1c0134340aa390cfc2b6af240fc3a93c2adc6`), `root-trail-eagle-view-v1.png` (`579eff88c38483b432333e3cecc4f1dc9d4f66cc6d03a19b147ec7567cf06947`).
- 사용 범위: 얕은 홈이 굵은 뿌리 밑으로 사라졌다가 마른 오솔길에 다시 드러난다. 탑이나 폐허를 중심에 두지 않는다. 그림은 제작용 콘셉트이며 확정 게임 배치·판정이 아니다.

## 현행 파일과 제작 이력

- `root-trail-v1.png` — 기록 SHA-256 `fc18ea535e6d47901d536a9c5af1c0134340aa390cfc2b6af240fc3a93c2adc6`. 현행 베이스라인에 파일이 없다.
- `root-trail-ruts-v1.png` — 기록 SHA-256 `d7eb8c1b2122d95468a6166a04434a4365622217223851812354ce6a9eaea1d6`. 현행 베이스라인에 파일이 없다.
