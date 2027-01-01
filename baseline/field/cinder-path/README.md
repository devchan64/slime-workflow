# 식은 잿길 필드 참조 이미지

| 이미지 | 용도 | 관리 ID | 등록 버전 | SHA-256 |
|---|---|---|---|---|
| [cinder-path-eagle-eye-main.png](cinder-path-eagle-eye-main.png) | 이글아이뷰 원경 참고 · r6 채택 | `baseline.field.cinder-path.eagle-eye` | main | `1040dc8fa1743580f4b3906bfa28f12092b27cdbbd618fb4adaf0bee9de2e0cb` |
| [cinder-path-battleaction-main.png](cinder-path-battleaction-main.png) | 전투 액션 카드 배경 · r27.1 채택 | `baseline.field.cinder-path.battleaction` | main | `c71fc9bb0466ef27e9995412020765d99fe24ed4db30107ad0acc44f18eb3fde` |

ImageGen · 검수 리포트 `field-action-texture-next5-r27-1`에서 승인한 액션 카드 배경 원화.

2026-12-31 검수 리포트 `field-eagle-texture-06-r1`에서 승인한 ImageGen r6을 조감도 main으로 채택했다. 생성 원본은 `exec-fcc6291e-260e-4d1c-acd7-47dd25035e89.png`이다.

### 필드 화풍 3차 검수 이력

- 이미지젠으로 제작한 세계관 삽화 「식은 재가 묻은 화물」은 채택 후 폐기했다. 폐기 당시 SHA-256 `18ce1da40663a7626137b0ef1ee967878c8b44b05e14e035c4f11f0f14233e5f`.

## 이전 지역 환경 참고 v1 — 제작 이력

- 상태: 2026-12-15 사용자 채택. 제작용 베이스라인이며 게임에 직접 표시하는 에셋은 아니다.
- 출처: OpenAI 내장 이미지 생성 `exec-b5ca5588-95d7-4dc2-934b-8a635bf1e1b9.png`. `image.ui.world-map.cinder-path` v1 SHA-256 `9f65b0962440b4db22c4ab1332e4835bccceb8c001ff04d88bb1b05265fa0877` — 어두운 식은 암석·잿길·새싹과 색감. 참조 2: `image.backend.story.meadow-dewdrop-v1.webp` v1 SHA-256 `8d59a389d2e816c112744598f1bf5ddf0c938f6af4ab082d60d34f6d979a8850` — 가까운 전경과 뒤의 지역 맥락을 잇는 구도만 참고한다.
- 근거: `slime-lore/world/cities/REGIONAL-LIFE.md`의 이미 식은 돌과 재가 운반 물품 표면에 남는 흔적; 불길·용암 피해나 뜨거운 지형은 추가하지 않는다. `slime-system-docs/world/battlefields/cinder-path-region-data.md`의 잿길·식은 바위·그을린 밑동·운반 짐·새싹. `slime-assets/assets/maps/field_tiles/cinder-path.yaml`에 재 지면·운반 짐·새싹이 있다. 실제 배치·이동은 맵 원본을 따른다.
- 생성 지시: Use case: stylized-concept. Create a landscape environmental reference for Cinder Path, a fantasy game field. Image 1 is its field thumbnail: retain the cool dark rocks, gray ash path and tiny green shoot. Image 2 is another field's scene: use only its close foreground detail with the landscape visible behind, not its meadow, flowers or bright palette. In the foreground show a simple rope-bound transport bundle lightly dusted with gray ash beside a small green shoot and cooled dark stones; behind it a pale ash trail winds between dark rock outcrops. Everything is cold and still. Refined 2D fantasy game illustration with fine warm brown outlines and soft cel shading. Simplify small details into clear grouped shapes while preserving subtle painted texture. Use gently softened shadow transitions, restrained highlights and material-appropriate texture. Keep silhouettes clear and readable. No people, animals, fire, lava, smoke, glow, buildings, text, grid or UI. Atmospheric reference, not a precise map or a heat-damage mechanic.
- 검토: 식은 돌과 재가 묻은 묶음, 작은 새싹, 이어지는 잿길이 보이며 불·용암·연기·인물·문자는 없다. 짐의 내용과 정확한 위치는 생성된 해석이다.
- 사용 범위: 지역 분위기와 재질의 시각 참고. 세부 배치·실제 조망·통행 판정 및 게임 기능은 맵 원본과 설정을 따른다.

## 이글아이뷰 원경 참고 v1

- 상태: 2026-12-16 사용자 채택. 기존 운반 짐 근경과 별도로 사용하는 제작용 베이스라인이다.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-16_20-57-07-706eebe9`, 1536×1024 PNG. 직접 참조는 첫 식은 잿길 이글아이뷰(`2026-12-16_20-54-46-9f65b096`, SHA-256 `706eebe93cbba81495727780b21f43336a30f08b5a9b333685334af69dc10d66`)와 위 지역 환경 참고 v1이다.
- 사용 범위: 식은 암반과 옅은 잿길, 재 묻은 운반 짐, 그을린 밑동 곁 어린 식생의 원경 표현을 참고한다. 그림은 전체 맵 렌더와 대조하지 않은 콘셉트이며, 정확한 배치·통행은 맵 원본을 따른다. 게임 런타임에는 등록하지 않는다.

## 폐기한 세계관 참고 삽화 v1 — 식은 재가 묻은 화물

- 상태: 2026-12-17 사용자 채택. 관리 ID `baseline.field.cinder-path.world-scene`, 버전 `v1`, 1536×1024 PNG.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-17_04-43-42-c2a40237`.
- 직접 참조 순서: `cinder-path-cargo-v1.png` (`607e25bf6bc4897eebdb1790181032b85f82dd7892805a01380267c0ff7c7ba3`), `cinder-path-v1.png` (`9f65b0962440b4db22c4ab1332e4835bccceb8c001ff04d88bb1b05265fa0877`), `cinder-path-eagle-eye-v1.png` (`878797c440b5d4691e85e805917204e28f54220d6e97bb27669be366c6c63ba3`).
- 사용 범위: 마른 잿길에서 운반 짐에 묻은 고운 재와 식은 돌, 새싹을 나란히 보여준다. 열기나 불길은 없다. 그림은 제작용 콘셉트이며 확정 게임 배치·판정이 아니다.
- 검수 참고: 구도에서 암반이 강하게 읽히며, 화물의 재 흔적은 보조 표현이다.

## 현행 파일과 제작 이력

- `cinder-path-v1.png` — 기록 SHA-256 `9f65b0962440b4db22c4ab1332e4835bccceb8c001ff04d88bb1b05265fa0877`. 현행 베이스라인에 파일이 없다.
- `cinder-path-cargo-v1.png` — 기록 SHA-256 `607e25bf6bc4897eebdb1790181032b85f82dd7892805a01380267c0ff7c7ba3`. 현행 베이스라인에 파일이 없다.
