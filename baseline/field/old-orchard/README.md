# 묵은 과수원 필드 참조 이미지

| 이미지 | 용도 | 관리 ID | 등록 버전 | SHA-256 |
|---|---|---|---|---|
| [old-orchard-eagle-eye-main.png](old-orchard-eagle-eye-main.png) | 이글아이뷰 원경 참고 · r6 채택 | `baseline.field.old-orchard.eagle-eye` | main | `5e0940e63ab485f6782f156aab78fba6569e41937ce6bdbcff39082c01046311` |
| [old-orchard-world-scene-v1.png](old-orchard-world-scene-v1.png) | 세계관 장면: 낙과와 다시 돌보는 과수 · r5 채택 | `baseline.field.old-orchard.world-scene` | v1 | `845f8e057b1d8dc6002c78cdc3b7a16bde18e740d092b358798ed7b5aadd6fd8` |
| [old-orchard-battleaction-main.png](old-orchard-battleaction-main.png) | 전투 액션 카드 배경 · r27.1 채택 | `baseline.field.old-orchard.battleaction` | main | `62e723fb9d42fca9cd5f51085cdb63c3efc85375cd092524d31c7f7a7dd7969f` |

ImageGen · 검수 리포트 `field-action-texture-11-15-r27-1`에서 승인한 액션 카드 배경 원화.

2026-12-31 검수 리포트 `field-eagle-texture-06-r1`에서 승인한 ImageGen r6을 조감도 main으로 채택했다. 생성 원본은 `exec-0ceae5e1-c13f-4cd3-a1d9-e8acbb8ce6e0.png`이다.

## 이전 지역 환경 참고 v1 — 제작 이력

- 상태: 2026-12-15 사용자 채택. 제작용 베이스라인이며 게임에 직접 표시하는 에셋은 아니다.
- 출처: OpenAI 내장 이미지 생성 `exec-ba4bfc3d-8994-4c8f-9c33-9f3f59c382a1.png`. `image.ui.world-map.old-orchard` v1 SHA-256 `3394e6e3c514f3aa904916fe09750b170556ff0bc0aa1f31d9460a32b624c923` — 오래된 사과나무와 어린 나무·색감. 참조 2: `image.backend.story.meadow-dewdrop-v1.webp` v1 SHA-256 `8d59a389d2e816c112744598f1bf5ddf0c938f6af4ab082d60d34f6d979a8850` — 가까운 전경과 뒤의 장면을 잇는 구도만 참고한다.
- 근거: `slime-lore/world/cities/REGIONAL-LIFE.md`의 주민이 일부 과수를 다시 돌보는 생활권, 비선공 생물과 낙과·낙엽 순환; 과일 채집은 현재 규칙에 없다. `slime-system-docs/world/battlefields/old-orchard-region-data.md`의 낙엽·이끼·길과 떨어진 사과 장식; `slime-assets/assets/maps/field_tiles/old-orchard.yaml`의 낙과·풀·덩굴. 실제 배치·이동은 맵 원본을 따른다.
- 생성 지시: Use case: stylized-concept. Create a landscape environmental reference for Old Orchard, a fantasy game field. Image 1 is its field thumbnail: retain the old gnarled apple tree, young fruit tree, green grass and warm natural palette. Image 2 is another field's scene: use only its close foreground detail with the landscape visible behind. In the foreground show a few fallen apples among leaves and moss at the old tree's roots; behind them a modest dirt path continues through the orchard past a young tree. This is a quiet living landscape, not a harvest scene. Refined 2D fantasy game illustration with fine warm brown outlines and soft cel shading. Simplify small details into clear grouped shapes while preserving subtle painted texture. Use gently softened shadow transitions, restrained highlights and material-appropriate texture. Keep silhouettes clear and readable. No people, animals, tools, buildings, text, grid or UI. Atmospheric reference, not a precise map or a collectible item prompt.
- 검토: 오래된 사과나무 뿌리의 낙과와 낙엽·이끼, 어린 나무와 길이 보이며 인물·도구·건물·문자는 없다. 먼 배경의 수면처럼 보이는 부분과 시간대는 참조의 영향으로 보이는 해석으로 실제 지형 근거가 없다.
- 사용 범위: 지역 분위기와 재질의 시각 참고. 세부 배치·실제 조망·통행 판정 및 게임 기능은 맵 원본과 설정을 따른다.

## 이글아이뷰 원경 참고 v1

- 상태: 2026-12-16 사용자 채택. 기존 낙과 근경과 별도로 사용하는 제작용 베이스라인이다.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-16_18-03-57-81e90d22`, 1536×1024 PNG. 직접 입력은 앞선 묵은 과수원 이글아이뷰(`2026-12-16_18-01-34-b7ae92fe`, SHA-256 `81e90d220f7add1c8fd71f59cdc013fc6c7c76f95bfd2b72d1f91ec418d7a8ba`)다. 최초 콘셉트는 사용자가 제공한 전체 맵 렌더와 위 지역 환경 참고 v1을 사용했다.
- 사용 범위: 높은 사선 원경에서 오래된 과수 군락·주변 초지·숲 가장자리와 굽은 길의 관계를 표현하는 데 참고한다. 정확한 배치·이동은 맵 원본을 따르며 게임 런타임 에셋으로 사용하지 않는다.

## 세계관 참고 삽화 v1 — 낙과와 다시 돌보는 과수

- 상태: 2026-12-17 사용자 채택. 관리 ID `baseline.field.old-orchard.world-scene`, 버전 `v1`, 1536×1024 PNG.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-17_04-43-42-ea9a892e`.
- 직접 참조 순서: `old-orchard-fallen-fruit-v1.png` (`aff2d2d9fa5c4f2bdc349cb4a9c58fc0942e1aac35c03c4036a5555b97041f0a`), `old-orchard-v1.png` (`3394e6e3c514f3aa904916fe09750b170556ff0bc0aa1f31d9460a32b624c923`), `old-orchard-eagle-eye-v1.png` (`3229bad4a2acb8ddf238b3ce2c69f1dba85a3fb09c5824e08356f83de109be5a`).
- 사용 범위: 오래된 사과나무와 어린 나무 사이 낙엽·이끼 위에 낙과가 남고, 굽은 길이 뒤로 이어진다. 수확 장면은 없다. 그림은 제작용 콘셉트이며 확정 게임 배치·판정이 아니다.

## 현행 파일과 제작 이력

- `old-orchard-v1.png` — 기록 SHA-256 `3394e6e3c514f3aa904916fe09750b170556ff0bc0aa1f31d9460a32b624c923`. 현행 베이스라인에 파일이 없다.
- `old-orchard-fallen-fruit-v1.png` — 기록 SHA-256 `aff2d2d9fa5c4f2bdc349cb4a9c58fc0942e1aac35c03c4036a5555b97041f0a`. 현행 베이스라인에 파일이 없다.
