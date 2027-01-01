# 옛 경계문터 필드 참조 이미지

| 이미지 | 용도 | 관리 ID | 등록 버전 | SHA-256 |
|---|---|---|---|---|
| [old-boundary-gate-eagle-eye-main.png](old-boundary-gate-eagle-eye-main.png) | 필드 전체 조감도 · r6 채택 | `baseline.field.old-boundary-gate.eagle-eye` | main | `5c75757f4ff3d8485908b1af808dca33e54b32c89400d6592d659ba51ca1af35` |
| [old-boundary-gate-gate-stones-main.png](old-boundary-gate-gate-stones-main.png) | 문기둥과 석판길 · 국소 참고 | `baseline.field.old-boundary-gate.gate-stones` | main | `d03c5a526bfa161411335649fa4171f645a36f294d086bd367d2de1d144decec` |
| [old-boundary-gate-battleaction-main.png](old-boundary-gate-battleaction-main.png) | 전투 액션 카드 배경 · r27.1 채택 | `baseline.field.old-boundary-gate.battleaction` | main | `7e23db82c24fdd3ec91756af64063725e7c1dc5dd50df957d848e003aa23da88` |

ImageGen · 검수 리포트 `field-action-texture-11-15-r27-1`에서 승인한 액션 카드 배경 원화.

검수 리포트 `field-eagle-wide-03-r1`에서 승인한 r6 후보를 전체 조감도로 채택했다. 기존 조감도는 「문기둥과 석판길」 국소 참고 원화로 보존했다.

2026-12-31 검수 리포트 `field-eagle-texture-06-r1`에서 승인한 ImageGen r2을 조감도 main으로 채택했다. 생성 원본은 `exec-c97bfd36-8893-46d4-95ac-dbb63d3990f8.png`이다.

### 필드 화풍 2차 검수 이력

- OpenAI API로 제작한 세계관 삽화 「오래된 문기둥과 계속 이어지는 길」은 채택 후 폐기했다. 폐기 당시 SHA-256 `5ad3c58150aa840334c78215b4183a168c87016855850569033e03368c8f1616`.

2026-12-21 화풍 재검수 후 OpenAI Images API로 새로 제작했다. `old-boundary-gate-eagle-eye-v1.png` — v1 채택. 아래의 이전 제작 기록은 당시 원본 기준이다.

## 이전 지역 환경 참고 v1 — 제작 이력

- 상태: 2026-12-15 사용자 채택. 제작용 베이스라인이며 게임에 직접 표시하는 에셋은 아니다.
- 출처: OpenAI 내장 이미지 생성 `exec-21a7bf49-1513-406e-9be0-f6b433cfd37c.png`. `image.ui.world-map.old-boundary-gate` v1 SHA-256 `f11aba973eacc3260571a7e4f59b492b08603d10a386e96c3184bf7490d44b5b` — 무너진 문과 돌길의 형태. 참조 2: `image.backend.story.meadow-cart-tracks-v1.webp` v1 SHA-256 `6e2685a44e29ae84d558ecbef0ca184464a43313e0ecd1f378a82051bd92185f` — 가까운 길 장면의 구도와 2D 표현 방식만 참고한다.
- 근거: `https://github.com/devchan64/slime-server-private/blob/main/docs/design/world-expansion/README.md`의 역사적 경계 유적과 무너진 문기둥·성벽 기단·마모된 포장길·경계 표석. `slime-system-docs/world/battlefields/old-boundary-gate-region-data.md`의 좌우 문기둥·경계석과 실제 배율·가림 검수 미완료 기록. `slime-assets/assets/maps/field_tiles/old-boundary-gate.yaml`의 문기둥·표석·깨진 석판. 실제 배치·통행은 맵 원본을 따른다.
- 생성 지시: Use case: stylized-concept. Create a landscape environmental reference for Old Boundary Gate, a fantasy game field. Image 1 is its field thumbnail: use the broken stone gate pillars, ruined wall foundations and worn stone road. Image 2 is another field's illustration: use only its close traveler-height framing and 2D rendering approach, not its meadow, flowers, water or buildings. Show a weathered paved road passing between two uneven ruined gate pillars, with a plain worn boundary stone and scattered broken slabs at the roadside; sparse grass grows between stones. Refined 2D fantasy game illustration with fine warm brown outlines and soft cel shading. Simplify small details into clear grouped shapes while preserving subtle painted texture. Use gently softened shadow transitions, restrained highlights and material-appropriate texture. Keep silhouettes clear and readable. No intact gate, people, animals, inscriptions, text, grid or UI. Atmospheric reference, not a precise map.
- 검토: 무너진 양쪽 문기둥과 포장길·민무늬 표석·깨진 석판이 보이며 사람·문자는 없다. 먼 산의 실루엣과 정확한 조망은 생성된 해석이다.
- 사용 범위: 지역 분위기와 재질의 시각 참고. 세부 배치·실제 조망·통행 판정 및 게임 기능은 맵 원본과 설정을 따른다.

## 이글아이뷰 원경 참고 v1

- 상태: 2026-12-16 사용자 채택. 기존 폐허 근경과 별도로 사용하는 제작용 베이스라인이다.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-16_19-32-16-e0d0b6d4`, 1536×1024 PNG. 전체 맵 렌더(SHA-256 `e0d0b6d43417b1d6058024a6326813c835f3d25950a980d0d592e752dbd5b249`)와 위 지역 환경 참고 v1을 직접 참조했다.
- 사용 범위: 높은 사선 원경에서 높이가 다른 문기둥과 열린 문틈, 이어지는 석판길, 무너진 성벽 기단과 주변 풀밭의 관계를 표현하는 데 참고한다. 정확한 배치·통행은 맵 원본을 따르며 게임 런타임에는 등록하지 않는다.

## 폐기한 세계관 참고 삽화 v1 — 오래된 문기둥과 계속 이어지는 길

- 상태: 2026-12-17 사용자 채택. 관리 ID `baseline.field.old-boundary-gate.world-scene`, 버전 `v1`, 1536×1024 PNG.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-17_04-43-42-c1754217`.
- 직접 참조 순서: `old-boundary-gate-ruins-v1.png` (`6d7a6eae12ff074b24e774e1d2c4dfcf6f3ab5b24142c782cbee42253244a984`), `old-boundary-gate-v1.png` (`f11aba973eacc3260571a7e4f59b492b08603d10a386e96c3184bf7490d44b5b`), `old-boundary-gate-eagle-eye-v1.png` (`48a7436e92133deb18b9e2d56250a6487e799f456c94c2a4d6c702e930e5a4c1`).
- 사용 범위: 낮게 남은 문기둥·성벽 기단과 마모된 포장길을 같은 화면에 담는다. 현대 검문이나 활성 결계는 없다. 그림은 제작용 콘셉트이며 확정 게임 배치·판정이 아니다.

## 현행 파일과 제작 이력

- `old-boundary-gate-v1.png` — 기록 SHA-256 `f11aba973eacc3260571a7e4f59b492b08603d10a386e96c3184bf7490d44b5b`. 현행 베이스라인에 파일이 없다.
- `old-boundary-gate-ruins-v1.png` — 기록 SHA-256 `6d7a6eae12ff074b24e774e1d2c4dfcf6f3ab5b24142c782cbee42253244a984`. 현행 베이스라인에 파일이 없다.
