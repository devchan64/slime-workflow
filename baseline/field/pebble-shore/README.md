# 조약돌 물가 필드 참조 이미지

| 이미지 | 용도 | 관리 ID | 등록 버전 | SHA-256 |
|---|---|---|---|---|
| [pebble-shore-eagle-eye-main.png](pebble-shore-eagle-eye-main.png) | 필드 전체 조감도 · r4 채택 | `baseline.field.pebble-shore.eagle-eye` | main | `efcb0888262d84579e2fa73f147ff5173a18ebda7ff52b01212b0287c6e2459b` |
| [pebble-shore-world-scene-v1.png](pebble-shore-world-scene-v1.png) | 세계관 장면: 둥근 돌과 호숫가 마른 길 | `baseline.field.pebble-shore.world-scene` | v1 | `035d50dbb0a90395b9b2ab0ac577d69d57a39e16337cc20cb298262380b8707c` |
| [pebble-shore-battleaction-main.png](pebble-shore-battleaction-main.png) | 전투 액션 카드 배경 · r27.4 채택 | `baseline.field.pebble-shore.battleaction` | main | `9f8854df5b1bbb1f634ce577fd623d21dda4572b083a28205a8dae7e6f5be593` |

ImageGen · 검수 리포트 `field-action-texture-top5-r27-1`에서 승인한 액션 카드 배경 원화.

2026-12-31 검수 리포트 `field-eagle-texture-05-r1`에서 승인한 ImageGen r4을 조감도 main으로 채택했다. 생성 원본은 `exec-5caf508a-671a-422c-8cf2-fd6a1b7c32e2.png`이다.

## 이글아이뷰 구도 설계표

2026-12-29 검수 리포트 `field-eagle-gaps-r2`에서 승인한 ImageGen r3을 제작 기준으로 채택했다. 반려된 r2의 호수 횡단로를 없애고 길과 물 사이에 풀과 조약돌이 이어지도록 했다. 중앙 결계탑은 위치만 참고한다.

남동쪽 상공에서 내려다본 구도다. 화면 아래에 호수가 있고 북쪽은 오른쪽 위다. 접점과 탑 위치는 slime-assets의 `assets/maps/field_waypoints/pebble-shore.yaml`과 `assets/maps/field_tiles/pebble-shore.yaml`을 따른다.

| 출발 접점 | 방향·오프셋 | 화면 경계까지의 길 | 목적지·귀환 접점 |
|---|---|---|---|
| pebble-shore-to-silver-marsh | 북 16 | 중앙 탑 옆 → 오른쪽 위 초지 | silver-marsh · silver-marsh-to-pebble-shore |
| pebble-shore-to-dry-creek | 남 16 | 중앙 갈림길 → 왼쪽 호숫길 | dry-creek · dry-creek-to-pebble-shore |
| pebble-shore-to-brine-bank | 동 16 | 중앙 갈림길 → 오른쪽 호숫길 | brine-bank · brine-bank-to-pebble-shore |

## 이전 제작 기록

2026-12-21 화풍 재검수 후 OpenAI Images API로 재제작한 조감도는 폐기했다. 관리 ID `baseline.field.pebble-shore.eagle-eye`, 버전 `v1`, SHA-256 `61fed3c209c7cbf9d3ef73b0a30be779f5cb7ac133b1db345f725207ddffff55`. 아래의 이전 제작 기록은 당시 원본 기준이다.

## 이전 지역 환경 참고 v1 — 제작 이력

- 상태: 2026-12-15 사용자 채택. 제작용 베이스라인이며 게임에 직접 표시하는 에셋은 아니다.
- 출처: OpenAI 내장 이미지 생성 `exec-0c6032f0-8e6b-486d-a892-ac3b0f0dac36.png`. `image.ui.world-map.pebble-shore` v1 SHA-256 `a6025a97124069357ac35c5805a9896cfcef94f2b4e5f3be9c80ec5f8a6ee9a2` — 밝은 둥근 돌·맑은 호수와 색감. 참조 2: `image.backend.story.meadow-dewdrop-v1.webp` v1 SHA-256 `8d59a389d2e816c112744598f1bf5ddf0c938f6af4ab082d60d34f6d979a8850` — 가까운 전경과 뒤의 지역 맥락을 잇는 구도만 참고한다.
- 근거: `slime-lore/world/cities/REGIONAL-LIFE.md`의 돌을 고르는 게와 주민의 호숫가 길; 돌 수집은 게 껍질을 대체하지 않는다. `https://github.com/devchan64/slime-server-private/blob/main/docs/design/world-expansion/README.md`의 이동 불가 수면과 둑. `slime-assets/assets/maps/field_tiles/pebble-shore.yaml`의 둥근 조약돌·잠긴 돌·물과 둥근 바위. 실제 배치·통행은 맵 원본을 따른다.
- 생성 지시: Use case: stylized-concept. Create a landscape environmental reference for Pebble Shore, a fantasy game field. Image 1 is its field thumbnail: retain the pale rounded stones, clear blue lake and green distant shore. Image 2 is another field's scene: use only its close foreground detail with the environment visible behind, not its meadow flowers, road or buildings. Show a close group of smooth pale pebbles and a rounded boulder on a narrow lakeside bank; a few submerged stones are visible through clear water and the quiet lake extends behind. Refined 2D fantasy game illustration with fine warm brown outlines and soft cel shading. Simplify small details into clear grouped shapes while preserving subtle painted texture. Use gently softened shadow transitions, restrained highlights and material-appropriate texture. Keep silhouettes clear and readable. No people, animals, boats, bridges, buildings, text, grid or UI. Atmospheric reference, not a precise map or an item collection mechanic.
- 검토: 둥근 돌과 물속 돌·호수가 보이고 인물·동물·배·문자는 없다. 정확한 돌 수와 호수 경계는 생성된 해석이며 맵의 통행을 뜻하지 않는다.
- 사용 범위: 지역 분위기와 재질의 시각 참고. 세부 배치·실제 조망·통행 판정 및 게임 기능은 맵 원본과 설정을 따른다.

## 폐기한 이글아이뷰 원경 참고 v1

- 상태: 2026-12-16 사용자 채택. 기존 조약돌 근경을 대체하지 않는 제작용 베이스라인이다.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-16_18-30-08-575a1bf9`, 1536×1024 PNG. 직접 참조는 앞선 조약돌 물가 이글아이뷰(`2026-12-16_18-28-06-a1dc851f`, SHA-256 `575a1bf91a29a9165c5329ed12fb9a2c0dbc2bcdcd4e75d958568209569851b7`)와 위 지역 환경 참고 v1이다.
- 사용 범위: 높은 사선 원경에서 연속된 호숫가, 자갈 둑 뒤의 육상 길, 얕은 물과 깊은 물의 색·조약돌 대비를 표현하는 데 참고한다. 정확한 배치·통행은 맵 원본을 따르며 게임 런타임에는 등록하지 않는다.

## 세계관 참고 삽화 v1 — 둥근 돌과 호숫가 마른 길

- 상태: 2026-12-17 사용자 채택. 관리 ID `baseline.field.pebble-shore.world-scene`, 버전 `v1`, 1536×1024 PNG.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-17_04-43-42-6e6da04c`.
- 직접 참조 순서: `pebble-shore-stones-v1.png` (`41c25a8135fb4c327a4732d8afe3574fcd5e9ff6da1158c544133cfe2ef0f8fd`), `pebble-shore-v1.png` (`a6025a97124069357ac35c5805a9896cfcef94f2b4e5f3be9c80ec5f8a6ee9a2`), `pebble-shore-eagle-eye-v1.png` (`c2adead9fd9d29a1718d23f5d54fe6abc1b2b0407515c62d4e8bef63f022cb73`).
- 사용 범위: 잠긴 돌, 물 가장자리 조약돌, 풀이 붙은 둑길을 가까이 보여준다. 사람의 길은 수면과 구분한다. 그림은 제작용 콘셉트이며 확정 게임 배치·판정이 아니다.

## 현행 파일과 제작 이력

- `pebble-shore-v1.png` — 기록 SHA-256 `a6025a97124069357ac35c5805a9896cfcef94f2b4e5f3be9c80ec5f8a6ee9a2`. 현행 베이스라인에 파일이 없다.
- `pebble-shore-stones-v1.png` — 기록 SHA-256 `41c25a8135fb4c327a4732d8afe3574fcd5e9ff6da1158c544133cfe2ef0f8fd`. 현행 베이스라인에 파일이 없다.
