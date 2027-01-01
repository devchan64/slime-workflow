# 푸른 숲 필드 참조 이미지

| 이미지 | 용도 | 관리 ID | 등록 버전 | SHA-256 |
|---|---|---|---|---|
| [grove-eagle-view-v1.png](grove-eagle-view-v1.png) | 필드 조감 참고 · 이미지젠 r5 채택 | `baseline.field.grove.eagle-view` | v1 | `68d976345ab6aa289a233e3bbf3bd9b09ca9b298e94c8376fe64d49e39f7de52` |
| [grove-world-scene-v1.png](grove-world-scene-v1.png) | 세계관 장면: 운반길과 짐승의 영역 | `baseline.field.grove.world-scene` | v1 | `566e44f6cf693d6f08ebdc9d918994e803dbc0c9759d327600f2924f9013b696` |
| [grove-battleaction-main.png](grove-battleaction-main.png) | 전투 액션 카드 배경 · r27.1 채택 | `baseline.field.grove.battleaction` | main | `39804975aba61c388a36ac7fe7f689fe8c1d620caddc13a31c9a92e0b0954ae2` |

ImageGen · 검수 리포트 `field-action-texture-21-25-r27-1`에서 승인한 액션 카드 배경 원화.

2026-12-21 화풍 재검수 후 OpenAI Images API로 새로 제작했다. [grove-world-scene-v1.png](grove-world-scene-v1.png) — v1 채택. 아래의 이전 제작 기록은 당시 원본 기준이다.

## 필드 조감 참고 v1

- 상태: 2026-12-15 사용자 채택. 제작용 베이스라인이며 게임에 직접 표시하는 등록 에셋은 아니다.
- 출처: OpenAI 이미지 편집 작업 `2026-12-15_21-00-45-241cf568`. 기존 푸른 숲 조감 원화 `2026-12-15_20-54-40-a31c4617` SHA-256 `ee6782c16f6d6f777481aab6352245b7a56c1412f10410e8ca58c305a7d25e8c`를 직접 참조했다. 원화는 푸른 숲 전체 맵 PNG SHA-256 `80d9babab1c8915b30afe915f8ce458e6dbbbe1dc339b8f40ddb9d5d71892308`를 참조해 생성했다.
- 근거: `REGIONAL-LIFE.md`의 오래된 목재 운반길과 짐승의 영역, `slime-assets/assets/maps/field_waypoints/grove.yaml`의 묵은 과수원·뿌리 오솔길·이슬 초원 연결, 기존 전경과 운반길 베이스라인의 수목·고사리·흙길·옅은 수레 자국을 참고했다.
- 검토 및 사용 범위: 두 숲 지대와 그 사이의 길·공터, 푸른 수목과 흙길이 보인다. 길의 세부 형상과 숲의 밀도는 맵과 다를 수 있으므로 분위기와 구성의 시각 참고로 사용한다. 실제 배치·이동 연결·통행 판정은 등록 맵 원본을 따른다.

## 이전 지역 환경 참고 v1 — 제작 이력

- 상태: 2026-12-15 사용자 채택. 제작용 베이스라인이며 게임에 직접 표시하는 에셋은 아니다.
- 출처: OpenAI 내장 이미지 생성 `exec-8200a1de-bb13-4df0-b076-9f3f3b04c955.png`. `image.ui.world-map.grove` v1 SHA-256 `9eebec1d8efa379a10f701a98ab48dd7a9f202bf9fd85d4ea053a7a074fe1dc5` — 푸른 수목·흙길·수레 자국. 참조 2: `image.backend.story.meadow-cart-tracks-v1.webp` v1 SHA-256 `6e2685a44e29ae84d558ecbef0ca184464a43313e0ecd1f378a82051bd92185f` — 가까운 수레길 장면의 구도와 표현만 참고한다.
- 근거: `slime-lore/world/cities/REGIONAL-LIFE.md`의 오래된 목재 운반길과 짐승의 영역이 겹치는 설정; NPC가 적 위험도를 대신 판정하지 않는다. `https://github.com/devchan64/slime-server-private/blob/main/docs/design/world-expansion/README.md`의 숲과 나무 장애물·우회. `slime-assets/assets/maps/field_tiles/grove.yaml`에 고사리·오래된 나무·관목이 있다. 실제 배치·통행은 맵 원본을 따른다.
- 생성 지시: Use case: stylized-concept. Create a landscape environmental reference for Grove, a fantasy game field. Image 1 is its field thumbnail: retain the old green broadleaf trees, ferns, mossy rocks and winding dirt road with old wheel tracks. Image 2 is another field's illustration: use only its close traveler-height path composition and rendering approach, not its meadow, lake or buildings. Show an old woodland transport route between mature trees and ferns, with faint cart ruts and dappled daylight. The forest is quiet and living, with no active logging. Refined 2D fantasy game illustration with fine warm brown outlines and soft cel shading. Simplify small details into clear grouped shapes while preserving subtle painted texture. Use gently softened shadow transitions, restrained highlights and material-appropriate texture. Keep silhouettes clear and readable. No people, animals, carts, tools, buildings, text, grid or UI. Atmospheric reference, not a precise map or a danger indicator.
- 검토: 나무·고사리 사이 흙길과 수레 자국이 보이며 인물·동물·수레·문자는 없다. 자국이 요청보다 깊고 선명하게 표현되었으며 실제 운반 빈도나 위험도의 증거는 아니다.
- 사용 범위: 지역 분위기와 재질의 시각 참고. 세부 배치·실제 조망·통행 판정 및 게임 기능은 맵 원본과 설정을 따른다.

## 세계관 참고 삽화 v1 — 운반길과 짐승의 영역

- 상태: 2026-12-17 사용자 채택. 관리 ID `baseline.field.grove.world-scene`, 버전 `v1`, 1536×1024 PNG.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-17_04-43-42-8a0e7f92`.
- 직접 참조 순서: `grove-transport-path-v1.png` (`35cb2df4d388590bd5e8aa92dd168d6bf44b3c4148cd21e8c961f8f562a8a0fb`), `grove-v1.png` (`9eebec1d8efa379a10f701a98ab48dd7a9f202bf9fd85d4ea053a7a074fe1dc5`), `grove-eagle-view-v1.png` (`2d2a08074783122972972393ec9b5e369477b826d1edb7ae85b6412b879eb5fe`).
- 사용 범위: 오래된 수레 흔적이 고사리와 수목 사이의 마른 길로 이어지고, 숲 가장자리의 흔적만으로 짐승의 영역이 가까움을 암시한다. 그림은 제작용 콘셉트이며 확정 게임 배치·판정이 아니다.

## 현행 파일과 제작 이력

- `grove-v1.png` — 기록 SHA-256 `9eebec1d8efa379a10f701a98ab48dd7a9f202bf9fd85d4ea053a7a074fe1dc5`. 현행 베이스라인에 파일이 없다.
- `grove-transport-path-v1.png` — 기록 SHA-256 `35cb2df4d388590bd5e8aa92dd168d6bf44b3c4148cd21e8c961f8f562a8a0fb`. 현행 베이스라인에 파일이 없다.
