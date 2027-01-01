# 토끼풀 언덕 필드 참조 이미지

| 이미지 | 용도 | 관리 ID | 등록 버전 | SHA-256 |
|---|---|---|---|---|
| [clover-bank-eagle-eye-main.png](clover-bank-eagle-eye-main.png) | 필드 전체 조감도 · r3 채택 | `baseline.field.clover-bank.eagle-eye` | main | `c5e84cc21663344fb835d636f7af5a87b85e8e0b23c3473607b3f3c4b8c80da9` |
| [clover-bank-slope-fields-main.png](clover-bank-slope-fields-main.png) | 언덕 사면과 밭 · 국소 참고 | `baseline.field.clover-bank.slope-fields` | main | `9719026b6021bebaa2c16ba052d9c16efa42b8cea0682057171b1c2cb2f68912` |
| [clover-bank-world-scene-v1.png](clover-bank-world-scene-v1.png) | 세계관 장면: 밭 가장자리의 토끼굴 | `baseline.field.clover-bank.world-scene` | v1 | `05c8ce907160b8a4932712492398b27e53242d5a30f411b2a7b9e09ccea6237f` |
| [clover-bank-battleaction-main.png](clover-bank-battleaction-main.png) | 전투 액션 카드 배경 · r27.3 채택 | `baseline.field.clover-bank.battleaction` | main | `701b1761da260546128116f4fd5e270da781c222f5c4f8e3467442cdfbc83488` |

ImageGen · 검수 리포트 `field-action-texture-top5-r27-1`에서 승인한 액션 카드 배경 원화.

검수 리포트 `field-eagle-wide-03-r1`에서 승인한 r3 후보를 전체 조감도로 채택했다. 기존 조감도는 「언덕 사면과 밭」 국소 참고 원화로 보존했다.

## 이전 지역 환경 참고 v1 — 제작 이력

- 상태: 2026-12-15 사용자 채택. 제작용 베이스라인이며 게임에 직접 표시하는 에셋은 아니다.
- 출처: OpenAI 내장 이미지 생성 `exec-be376986-16f2-4863-8a4a-904a13390142.png`. `image.ui.world-map.clover-bank` v1 SHA-256 `3fb42273c077250bbc9f2e9f6077b807c8069356b8afcc879b1f79261e4a342a` — 토끼굴과 토끼풀·녹색 둔덕. 참조 2: `image.backend.story.meadow-dewdrop-v1.webp` v1 SHA-256 `8d59a389d2e816c112744598f1bf5ddf0c938f6af4ab082d60d34f6d979a8850` — 가까운 전경과 뒤의 환경을 잇는 구도만 참고한다.
- 근거: `slime-lore/world/cities/REGIONAL-LIFE.md`의 밭과 둔덕 사이 사람과 토끼의 생활 범위가 겹치는 설정; 토끼 전멸을 농업의 정답으로 삼지 않는다. `slime-system-docs/world/battlefields/clover-bank-region-data.md`의 토끼굴·토끼풀·꽃길·밭 가장자리와 실제 가림 검수 필요. `slime-assets/assets/maps/field_tiles/clover-bank.yaml`의 토끼굴·토끼풀·낮은 울타리. 실제 배치·통행은 맵 원본을 따른다.
- 생성 지시: Use case: stylized-concept. Create a landscape environmental reference for Clover Bank, a fantasy game field. Image 1 is its field thumbnail: retain the low green clover-covered mound and rabbit burrow entrance. Image 2 is another field's scene: use only its close foreground detail with the environment visible behind, not its meadow flowers, lake or buildings. Show a close patch of clover leaves and small white clover blossoms beside a modest rabbit burrow entrance in a grassy bank; beyond it a low simple field fence and cultivated field edge are visible. A quiet shared landscape, with no active farming. Refined 2D fantasy game illustration with fine warm brown outlines and soft cel shading. Simplify small details into clear grouped shapes while preserving subtle painted texture. Use gently softened shadow transitions, restrained highlights and material-appropriate texture. Keep silhouettes clear and readable. No people, animals, tools, buildings, text, grid or UI. Atmospheric reference, not a precise map or a creature interaction mechanic.
- 검토: 토끼풀과 굴 입구, 울타리와 밭 가장자리가 보이고 인물·동물·도구·문자는 없다. 굴의 크기와 울타리·밭의 정확한 관계는 생성된 해석이며 실제 점유·차단 판정은 맵을 따른다.
- 사용 범위: 지역 분위기와 재질의 시각 참고. 세부 배치·실제 조망·통행 판정 및 게임 기능은 맵 원본과 설정을 따른다.

## 이글아이뷰 환경 참고 v1

- 상태: 2026-12-16 사용자 채택. 기존 토끼굴 근경과 별도로 사용하는 제작용 베이스라인이다.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-16_17-59-41-1b726c39`, 1536×1024 PNG. 전체 맵 렌더(SHA-256 `1b726c39faabec0c6004eed35e8c8f666f05b83bd949bfd34186218d5e8971d3`)와 위 지역 환경 참고 v1을 참조했다.
- 사용 범위: 사선 원경에서 둔덕·굽은 흙길·밭 가장자리의 관계와 초록 사면의 높이 차를 표현하는 데 참고한다. 정확한 배치와 통행은 맵 원본을 따르며 게임 런타임 에셋으로 사용하지 않는다.

## 세계관 참고 삽화 v1 — 밭 가장자리의 토끼굴

- 상태: 2026-12-17 사용자 채택. 관리 ID `baseline.field.clover-bank.world-scene`, 버전 `v1`, 1536×1024 PNG.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-17_04-43-42-3e930fe4`.
- 직접 참조 순서: `clover-bank-burrow-v1.png` (`992514a57154601510b83e0076bc15f61d65cd9a4050fde1bc6d070efaee7452`), `clover-bank-v1.png` (`3fb42273c077250bbc9f2e9f6077b807c8069356b8afcc879b1f79261e4a342a`), `clover-bank-eagle-eye-v1.png` (`9719026b6021bebaa2c16ba052d9c16efa42b8cea0682057171b1c2cb2f68912`).
- 사용 범위: 낮은 울타리와 토끼풀 둔덕 사이에 굴 입구를 두고, 밭길과 굴 앞 식생이 겹치지 않게 담는다. 그림은 제작용 콘셉트이며 확정 게임 배치·판정이 아니다.

## 현행 파일과 제작 이력

- `clover-bank-v1.png` — 기록 SHA-256 `3fb42273c077250bbc9f2e9f6077b807c8069356b8afcc879b1f79261e4a342a`. 현행 베이스라인에 파일이 없다.
- `clover-bank-burrow-v1.png` — 기록 SHA-256 `992514a57154601510b83e0076bc15f61d65cd9a4050fde1bc6d070efaee7452`. 현행 베이스라인에 파일이 없다.
