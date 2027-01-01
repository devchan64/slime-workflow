# 바람 구릉 필드 참조 이미지

| 이미지 | 용도 | 관리 ID | 등록 버전 | SHA-256 |
|---|---|---|---|---|
| [wind-hills-eagle-view-main.png](wind-hills-eagle-view-main.png) | 필드 조감 참고 · r8 채택 | `baseline.field.wind-hills.eagle-view` | main | `cc257d21dd4a9524b36b37944e12930f5c7bfd15a183979460a1e55a44340162` |
| [wind-hills-world-scene-v1.png](wind-hills-world-scene-v1.png) | 세계관 장면: 바람에 노출된 운반길 · r5 채택 | `baseline.field.wind-hills.world-scene` | v1 | `fb659806edd075a904ad9fc8266d9c90bc3ac5609e8bd6769a22c8a7cafd84ad` |
| [wind-hills-battleaction-main.png](wind-hills-battleaction-main.png) | 전투 액션 카드 배경 · r27.1 채택 | `baseline.field.wind-hills.battleaction` | main | `a891fefafbea16117239a60d04154b98e1e3b3a5df4c9587224fadba9f18911e` |

ImageGen · 검수 리포트 `field-action-texture-21-25-r27-1`에서 승인한 액션 카드 배경 원화.

## 필드 조감 참고 main

2026-12-31 OpenAI 이미지 편집본 r8을 사용자 승인으로 채택했다. 제작용 조감도에만 적용하며 장면 원화와 게임 맵은 유지한다.

## 필드 조감 참고 v1 — 이전 제작 이력

- 상태: 2026-12-16 사용자 채택. 제작용 베이스라인이며 게임에 직접 표시하는 등록 에셋은 아니다.
- 출처: OpenAI 이미지 편집 작업 `2026-12-16_07-47-41-28d7b383`. 이전 조감 원화 `2026-12-16_06-58-30-ad1d9457` SHA-256 `a77d79b22c1c5b584f2ac91738ffca30a8e904fd9584af77f9e56b3146d186ec`에서 결계탑을 제거한 편집본이다. 최초 원화의 전체 맵 참조 PNG SHA-256은 `af04571cbaee7d45411ec2243b5cd6a47fc3924053bc945238ab36f5d6b5ffe6`이다.
- 근거: `REGIONAL-LIFE.md`의 바람 강한 운반로, `WARD-TOWERS.md`의 바람마루탑, 등록 지형과 `field_waypoints/wind-hills.yaml`의 이슬 초원·강모 능선 연결, 기존 풀 구릉·석회암 참고를 활용했다.
- 검토 및 사용 범위: 굽은 길과 낮은 구릉, 바람에 기운 풀과 지면에 섞인 바위가 보인다. 이 조감 원화에서는 결계탑을 제거했으며, 등록 맵에는 중앙 결계탑이 있다. 풀·바위의 배치는 생성된 해석이다. 지역 분위기와 구성 참고로 사용하며 실제 지형·통행과 결계탑 배치·외형은 등록 맵과 에셋을 따른다.

## 이전 지역 환경 참고 v1 — 제작 이력

- 상태: 2026-12-15 사용자 채택. 제작용 베이스라인이며 게임에 직접 표시하는 에셋은 아니다.
- 출처: OpenAI 내장 이미지 생성 `exec-e931c84a-7798-4b91-b877-d347bf954e62.png`. `image.ui.world-map.wind-hills` v1 SHA-256 `5a5bed1bfc9cd3a7d9a60d9db59a71d6463eac4d24c1990a98df097a7628ec98` — 바람에 눕는 풀·석회암 능선과 색감. 참조 2: `image.backend.story.meadow-cart-tracks-v1.webp` v1 SHA-256 `6e2685a44e29ae84d558ecbef0ca184464a43313e0ecd1f378a82051bd92185f` — 가까운 길 장면의 구도와 표현 방식만 참고한다.
- 근거: `slime-lore/world/cities/REGIONAL-LIFE.md`의 강한 바람과 운반인이 길을 고르는 능선, 날씨 피해는 추가하지 않는다는 제한. `slime-system-docs/world/battlefields/wind-hills-region-data.md`의 풀 구릉·흙길·석회암과 바람에 눕는 풀. `slime-assets/assets/maps/field_tiles/wind-hills.yaml`의 바람 풀·씨앗 풀·석회암 배치. 실제 배치·통행은 맵 원본을 따른다.
- 생성 지시: Use case: stylized-concept. Create a landscape environmental reference for Wind Hills, a fantasy game field. Image 1 is its field thumbnail: use its wind-bent green grasses, pale limestone ridge and open rolling hills. Image 2 is another field's illustration: use only its traveler-height path composition and rendering approach, not its flowers, tree, lake or buildings. Show a broad earthen route curving through wind-swept grassy hills past a low limestone outcrop. Grasses lean consistently in the wind; distant background is only rolling land and sky. Refined 2D fantasy game illustration with fine warm brown outlines and soft cel shading. Simplify small details into clear grouped shapes while preserving subtle painted texture. Use gently softened shadow transitions, restrained highlights and material-appropriate texture. Keep silhouettes clear and readable. No people, animals, water, buildings, text, grid or UI. Atmospheric reference, not a precise map or a gameplay weather effect.
- 검토: 바람에 기운 풀과 돌 능선, 구불구불 이어지는 흙길이 보이며 인물·동물·물·건물·문자는 없다. 두 줄의 수레 자국은 참조를 따른 시각적 해석이며 구체적인 운송 사건이나 위치를 확정하지 않는다.
- 사용 범위: 지역 분위기와 재질의 시각 참고. 세부 배치·실제 조망·통행 판정 및 게임 기능은 맵 원본과 설정을 따른다.

## 세계관 참고 삽화 v1 — 바람에 노출된 운반길

- 상태: 2026-12-17 사용자 채택. 관리 ID `baseline.field.wind-hills.world-scene`, 버전 `v1`, 1536×1024 PNG.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-17_04-43-42-8e50e394`.
- 직접 참조 순서: `wind-hills-road-v1.png` (`5a111fcfb589545dc19d2dfa6b84ddad8bbf482fb778024bf3607201dec30288`), `wind-hills-v1.png` (`5a5bed1bfc9cd3a7d9a60d9db59a71d6463eac4d24c1990a98df097a7628ec98`), `wind-hills-eagle-view-v1.png` (`bea64ca857ebddb1d6a7ebc1cea277e9ac98bb649e6ea83ba2f63497a6060c28`).
- 사용 범위: 한 방향으로 눕는 풀과 낮은 석회암 돌출부 뒤로 수레길이 굽는다. 강풍의 흔적이 길의 높낮이를 설명한다. 그림은 제작용 콘셉트이며 확정 게임 배치·판정이 아니다.

## 현행 파일과 제작 이력

- `wind-hills-v1.png` — 기록 SHA-256 `5a5bed1bfc9cd3a7d9a60d9db59a71d6463eac4d24c1990a98df097a7628ec98`. 현행 베이스라인에 파일이 없다.
- `wind-hills-road-v1.png` — 기록 SHA-256 `5a111fcfb589545dc19d2dfa6b84ddad8bbf482fb778024bf3607201dec30288`. 현행 베이스라인에 파일이 없다.
