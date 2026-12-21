# 결정 절개지 필드 참조 이미지

| 이미지 | 용도 | 관리 ID | 등록 버전 | SHA-256 |
|---|---|---|---|---|
| [crystal-cut-eagle-eye-v1.png](crystal-cut-eagle-eye-v1.png) | 이글아이뷰 원경 참고 | `baseline.field.crystal-cut.eagle-eye` | v1 | `764fefaa421bdfe7825e4d8f680389e1a1006a35d8768bee5e25d9c2fdbe153a` |
| [crystal-cut-world-scene-v1.png](crystal-cut-world-scene-v1.png) | 세계관 장면: 석영 줄기와 통과로 | `baseline.field.crystal-cut.world-scene` | v1 | `584a74179e1da68f0377ca016fd574efbda152663aab485ee9efe387e205f6e3` |

2026-12-21 화풍 재검수 후 OpenAI Images API로 새로 제작했다. [crystal-cut-eagle-eye-v1.png](crystal-cut-eagle-eye-v1.png) — v1 채택. 아래의 이전 제작 기록은 당시 원본 기준이다.

## 이전 지역 환경 참고 v1 — 제작 이력

- 상태: 2026-12-15 사용자 채택. 제작용 베이스라인이며 게임에 직접 표시하는 에셋은 아니다.
- 출처: OpenAI 내장 이미지 생성 `exec-85fc1528-0694-4111-96ae-059fb84a6c98.png`. `image.ui.world-map.crystal-cut` v1 SHA-256 `74cfbf5029e79747957a4aff2b8a3d5649e240cdc8de652c7ff1fccfbfd89805`, 암벽과 석영 띠·지형 및 색감. 참조 2: `image.backend.story.meadow-dewdrop-v1.webp` v1 SHA-256 `8d59a389d2e816c112744598f1bf5ddf0c938f6af4ab082d60d34f6d979a8850`, 전경 디테일과 뒤의 지역 맥락을 잇는 구도만 참고.
- 근거: `slime-server-private/docs/design/world/cities/REGIONAL-LIFE.md`의 절개지·암반 및 공방 재료 출처; `slime-server-private/docs/design/world/battlefields/crystal-cut-region-data.md`의 절개 암반·통로와 석영 띠, 틈새 식생은 지역 참고이며 야외 배치로 확인된 것은 아님; `slime-assets/assets/maps/field_tiles/crystal-cut.yaml`의 석영 가루 길. 길·차단 판정은 실제 맵 원본을 따른다. 결정 채굴이나 획득을 가정하지 않는다.
- 생성 지시: Use case: stylized-concept. Create a landscape environmental reference for Crystal Cut, a fantasy game field. Image 1 is its field thumbnail: retain the pale quartz seam embedded in angular gray cut rock, dusty path, and muted natural colors. Image 2 is another field's story illustration: use its close foreground detail with the surrounding environment visible behind, not its flowers or meadow. Show a close view of a light quartz seam in a rough rock face, with a dry stone passage continuing between cut rock walls behind it. No mining activity is implied. Refined 2D fantasy game illustration with fine warm brown outlines and soft cel shading. Simplify small details into clear grouped shapes while preserving subtle painted texture. Use gently softened shadow transitions, restrained highlights and material-appropriate texture. Keep silhouettes clear and readable. No people, creatures, tools, buildings, text, grid or UI. Atmospheric reference, not a map layout.
- 검토: 회색 암벽과 옅은 결정 띠, 그 사이의 마른 길이 보이며 인물·도구·건물·문자는 없다. 결정이 썸네일의 띠보다 크고 돌출된 형태로 표현되어 크기와 세부 형상은 미확정인 시각적 해석이다. 실제 석영의 규모나 채집 가능성으로 해석하지 않는다.
- 사용 범위: 지역 분위기와 재질의 시각 참고. 세부 배치·실제 조망·통행 판정 및 게임 기능은 맵 원본과 설정을 따른다.

## 이글아이뷰 원경 참고 v1

- 상태: 2026-12-16 사용자 채택. 기존 석영 근경을 대체하지 않는 제작용 베이스라인이다.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-16_17-53-57-83842d87`, 1536×1024 PNG. 직접 편집 입력은 앞선 결정 절개지 이글아이뷰(`2026-12-16_17-50-19-fc3c9b2c`, SHA-256 `83842d874cf8ab8e2bf0366ef1b838546b6d88e6548aafcbb1a969faac87f5a7`)다. 최초 콘셉트는 사용자가 제공한 전체 맵 렌더와 위 지역 환경 참고 v1을 사용했다.
- 사용 범위: 높은 사선 시점에서 절개면과 굽은 마른길, 주변 암반 능선의 관계를 읽고, 옅은 석영 띠를 원경의 작은 표식으로 표현하는 데 참고한다. 정확한 배치와 통행은 맵 원본을 따르며 게임 런타임 에셋으로 사용하지 않는다.

## 세계관 참고 삽화 v1 — 석영 줄기와 통과로

- 상태: 2026-12-17 사용자 채택. 관리 ID `baseline.field.crystal-cut.world-scene`, 버전 `v1`, 1536×1024 PNG.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-17_04-43-42-a85864d0`.
- 직접 참조 순서: `crystal-cut-quartz-v1.png` (`d4b98253a3cd889ab79085b14937167059cff6e9523ee9ca8d191a44941ac7bf`), `crystal-cut-v1.png` (`74cfbf5029e79747957a4aff2b8a3d5649e240cdc8de652c7ff1fccfbfd89805`), `crystal-cut-eagle-eye-v1.png` (`f9edc78ebc0b5b5fe08fefeffffbd9188e081bd1dcd64fb3a37da19cfcae81ea`).
- 사용 범위: 절개 암반에 드러난 석영 띠와 옆의 마른 길을 사선에서 함께 본다. 채굴이나 광석 획득 장면은 제외한다. 그림은 제작용 콘셉트이며 확정 게임 배치·판정이 아니다.

## 현행 파일과 제작 이력

- `crystal-cut-v1.png` — 기록 SHA-256 `74cfbf5029e79747957a4aff2b8a3d5649e240cdc8de652c7ff1fccfbfd89805`. 현행 베이스라인에 파일이 없다.
- `crystal-cut-quartz-v1.png` — 기록 SHA-256 `d4b98253a3cd889ab79085b14937167059cff6e9523ee9ca8d191a44941ac7bf`. 현행 베이스라인에 파일이 없다.
