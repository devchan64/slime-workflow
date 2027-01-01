# 맷돌등성이 필드 참조 이미지

| 이미지 | 용도 | 관리 ID | 등록 버전 | SHA-256 |
|---|---|---|---|---|
| [mill-ridge-eagle-view-v1.png](mill-ridge-eagle-view-v1.png) | 필드 조감 참고 · r5 채택 | `baseline.field.mill-ridge.eagle-view` | v1 | `98b04fd47ec17cecfe803eea8dca69386762667e41099ec0bd228fbd5a226471` |
| [mill-ridge-world-scene-v1.png](mill-ridge-world-scene-v1.png) | 세계관 장면: 맷돌을 살피는 돌턱 길 | `baseline.field.mill-ridge.world-scene` | v1 | `785c3d9c357f5bcabd24fe3beb1367ebb906b955894f187a389cd1ddacea4ec9` |
| [mill-ridge-battleaction-main.png](mill-ridge-battleaction-main.png) | 전투 액션 카드 배경 · r27.3 채택 | `baseline.field.mill-ridge.battleaction` | main | `72db9262e15d6d90b319f8e932c5f54e525370cb5ad17d630ce885f4c9fb6f53` |

ImageGen · 검수 리포트 `field-action-texture-top5-r27-1`에서 승인한 액션 카드 배경 원화.

### 필드 화풍 2차 검수 채택본

- OpenAI API · [mill-ridge-world-scene-v1.png](mill-ridge-world-scene-v1.png)

## 필드 조감 참고 v1

- 상태: 2026-12-15 사용자 채택. 제작용 베이스라인이며 게임에 직접 표시하는 등록 에셋은 아니다.
- 출처: OpenAI 이미지 편집 작업 `2026-12-15_22-43-13-d6c3ed12`. 맷돌등성이 전체 맵 PNG SHA-256 `5b41f15ce50d67e0152de96718f4388e91af2513b01a9b450ca2c7d293bdda26`를 직접 참조했다.
- 근거: `regional-expansion.yaml`의 돌턱과 마른 풀길, `REGIONAL-LIFE.md`의 맷돌 마모와 납품 품질 점검, 등록된 `field_waypoints/mill-ridge.yaml`의 곡온벌 연결과 기존 전경·맷돌 참고를 활용했다.
- 검토 및 사용 범위: 밝은 돌턱과 마른 풀, 길, 맷돌·작업대·손수레가 보인다. 돌턱의 석축처럼 보이는 표현과 주변 식생은 생성된 해석이다. 지역 분위기와 구성 참고로 사용하며 실제 배치·이동은 등록 맵 원본을 따른다.

## 이전 지역 환경 참고 v1 — 제작 이력

- 상태: 2026-12-15 사용자 채택. 제작용 베이스라인이며 게임에 직접 표시하는 에셋은 아니다.
- 출처: OpenAI 내장 이미지 생성 `exec-f8a124e1-196f-45f5-a79c-91448233ab30.png`. `image.ui.world-map.mill-ridge` v1 SHA-256 `541f8a40461919f74d8e1c16cda8f8884ecd0d826811f26784aaf35fdadfe6af` — 돌턱과 마른 풀길·색감. 참조 2: `image.backend.story.meadow-dewdrop-v1.webp` v1 SHA-256 `8d59a389d2e816c112744598f1bf5ddf0c938f6af4ab082d60d34f6d979a8850` — 전경 세부와 뒤의 지역 맥락을 잇는 구도만 참고한다.
- 근거: `https://github.com/devchan64/slime-server-private/blob/main/data/design/world/regional-expansion.yaml`의 돌턱·바람에 마른 풀길과 분쇄석·도구 점검 역할; `slime-lore/world/cities/REGIONAL-LIFE.md`의 마모와 납품 품질 비교, 채광·정제 재료 지급은 별도라는 제한; `slime-system-docs/world/battlefields/mill-ridge-region-data.md`의 야외 맵에서 사용한 맷돌·석회암·마른 풀. 웨이포인트는 곡온벌을 연결한다. 실제 배치·이동은 맵 원본을 따른다.
- 생성 지시: Use case: stylized-concept. Create a landscape environmental reference for Mill Ridge, a fantasy game field. Image 1 is its field thumbnail: retain the low limestone ledge, pale path and wind-dried golden grasses. Image 2 is another field's scene: use only its close foreground detail and landscape behind, not its meadow flowers or colors. In the foreground show a single weathered circular millstone resting beside the path, its worn stone surface clearly visible; beyond it a dry grass path bends along the rocky ridge. No active machinery or mining. Refined 2D fantasy game illustration with fine warm brown outlines and soft cel shading. Simplify small details into clear grouped shapes while preserving subtle painted texture. Use gently softened shadow transitions, restrained highlights and material-appropriate texture. Keep silhouettes clear and readable. No people, animals, buildings, text, grid or UI. Atmospheric reference, not a precise map.
- 검토: 마모된 원형 맷돌과 마른 풀길·돌턱이 보이며 인물·작동 기계·건물·문자는 없다. 먼 배경의 수면처럼 보이는 부분과 시간대는 참조 이미지의 영향으로 보이는 시각적 해석이며 실제 지형 근거가 없다.
- 사용 범위: 지역 분위기와 재질의 시각 참고. 세부 배치·실제 조망·통행 판정 및 게임 기능은 맵 원본과 설정을 따른다.

## 세계관 참고 삽화 v1 — 맷돌을 살피는 돌턱 길

- 상태: 2026-12-17 사용자 채택. 관리 ID `baseline.field.mill-ridge.world-scene`, 버전 `v1`, 1536×1024 PNG.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-17_04-43-42-bcb69646`.
- 직접 참조 순서: `mill-ridge-millstone-v1.png` (`e17e5107203478da37c17499aca3d04c09d08d164e657a669175abf1880c0a06`), `mill-ridge-v1.png` (`541f8a40461919f74d8e1c16cda8f8884ecd0d826811f26784aaf35fdadfe6af`), `mill-ridge-eagle-view-v1.png` (`9d95ff9e82922fe0643ae0c53d8daddc13b5589eb11aa10ca9958eb7988df167`).
- 사용 범위: 마른 풀길 옆 낮은 작업대에서 맷돌 표면의 닳은 결이 보이고 손수레는 통행을 막지 않는다. 그림은 제작용 콘셉트이며 확정 게임 배치·판정이 아니다.

## 현행 파일과 제작 이력

- `mill-ridge-v1.png` — 기록 SHA-256 `541f8a40461919f74d8e1c16cda8f8884ecd0d826811f26784aaf35fdadfe6af`. 현행 베이스라인에 파일이 없다.
- `mill-ridge-millstone-v1.png` — 기록 SHA-256 `e17e5107203478da37c17499aca3d04c09d08d164e657a669175abf1880c0a06`. 현행 베이스라인에 파일이 없다.
