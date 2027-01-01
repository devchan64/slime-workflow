# 새벽 전망대 필드 참조 이미지

| 이미지 | 용도 | 관리 ID | 등록 버전 | SHA-256 |
|---|---|---|---|---|
| [dawn-overlook-eagle-eye-main.png](dawn-overlook-eagle-eye-main.png) | 필드 전체 조감도 | `baseline.field.dawn-overlook.eagle-eye` | main | `70159137bd4e9387578ef9029f61d5be134bae1a0ac76dddfd72dbe51f4c6837` |
| [dawn-overlook-panorama-main.png](dawn-overlook-panorama-main.png) | 새벽 계곡 조망과 광원 참고 | `baseline.field.dawn-overlook.panorama` | main | `3c53bd0e637063f0d4eff1a03f012fa84916d3aecd8a52c9080f0bc569439d4e` |
| [dawn-overlook-battleaction-main.png](dawn-overlook-battleaction-main.png) | 전투 액션 카드 배경 · r27.1 채택 | `baseline.field.dawn-overlook.battleaction` | main | `ae58e7110ff75e01ade2d533b400d1bbf2fc836de2710e6769fcd892287a1ba3` |

ImageGen · 검수 리포트 `field-action-texture-next5-r27-1`에서 승인한 액션 카드 배경 원화.

2026-12-31 검수 리포트 `field-eagle-texture-04-r1`에서 승인한 ImageGen r2를 조감도 main으로 채택했다. 생성 원본은 `exec-4ea2fdd8-6bf6-4260-9b6a-b6966c5bbb87.png`이다.

2026-12-29 ImageGen으로 생성한 1536×1024 PNG r1을 사용자 승인으로 조감도 main에 채택했다. 생성 원본은 `exec-553e9b5f-198d-4593-9adb-46369e3279b8.png`다.

2026-12-21 화풍 재검수 후 OpenAI Images API로 새로 제작했다. [dawn-overlook-panorama-main.png](dawn-overlook-panorama-main.png) — 기존 v1의 이미지 바이트를 유지하고 조망 원경 main으로 재분류했다. 아래의 이전 제작 기록은 당시 원본 기준이다.

## 이글아이뷰 구도 설계표

북쪽을 화면 위로 두고 남쪽 상공에서 높은 사선으로 32×32 필드를 한 화면에 담는다. 기존 조망 원경은 색과 광원만 참고한다. 고정 시설은 (16,13)의 결계탑 한 곳이며 탑 세부 외형과 관리 도시는 미확인이다. 북쪽 침엽수 사이에서 고도 16의 암반으로 들어온다. 남쪽으로 갈수록 좁아지는 돌출부 아래로 초지와 굽은 물길이 이어진다. 남쪽에는 출구가 없다.

근거는 slime-assets의 `assets/maps/field_tiles/dawn-overlook.yaml`, `assets/maps/terrain/maps/dawn-overlook.yaml`, `assets/maps/field_waypoints/{dawn-overlook,old-boundary-gate}.yaml`과 내장 브라우저의 지역 검수 화면이다. 이웃 지역 시설과 장면 한정 연출은 넣지 않는다.

| 출발 접점 ID | 방향·오프셋 | 기준점 → 갈림길 → 화면 경계 | 목적지 ID·도착 접점 | 개방 조건·귀환로 | 확대 확인 위치·판정 |
|---|---|---|---|---|---|
| dawn-overlook-to-old-boundary-gate | 북쪽 16 | 탑 앞 암반 → 갈림길 없는 흙길 → 위쪽 중앙 | old-boundary-gate · old-boundary-gate-to-dawn-overlook | 별도 개방 조건 미기재, 같은 길로 귀환 | 상단 중앙의 숲 사이 길이 화면 끝까지 이어짐 · 통과 |

원본 크기에서 북쪽 길 한 곳과 중앙 결계탑, 남쪽 절벽 끝, 하단 물길의 양쪽 둑을 확인했다. 다른 출구나 인물, 문자는 보이지 않는다. 그림은 실제 화면보다 침엽수가 빽빽하고 탑이 높다. 식생 밀도와 일출 조명은 미술 참고이며 좌표와 통행은 맵 원장을 따른다.

## 이전 지역 환경 참고 v1 — 제작 이력

- 상태: 2026-12-15 사용자 채택. 제작용 베이스라인이며 게임에 직접 표시하는 에셋은 아니다.
- 출처: OpenAI 내장 이미지 생성 `exec-7df5d038-8bec-493d-b5a5-8ff77f0b29fb.png`. `image.ui.world-map.dawn-overlook` v1 SHA-256 `2e5a7c77b7fa85794715b38f0ed1688976d79dcb5ed75cdf7a9fd98cbc2c5d15` — 새벽빛·암반·먼 산의 분위기. 참조 2: `image.backend.story.meadow-first-light-v1.webp` v1 SHA-256 `3b467fe195e78061169d0ad446ba4ad4f1e1b7a8d0607d4688cd066652df73fc` — 가까운 전경과 넓은 장면의 구도·표현 방식만 참고한다.
- 근거: `slime-lore/world/cities/REGIONAL-LIFE.md`의 세 생활권을 교역망으로 이해하는 전망대; 도착만으로 모든 맵·위험도를 공개하지 않는다. `slime-system-docs/world/battlefields/dawn-overlook-region-data.md`의 풀밭·암반·길과 돌·관목·침엽수. 이 문서는 썸네일의 높은 절벽과 조망이 실제 화면에 나타나는지 검수 전이라고 명시한다. `slime-assets/assets/maps/field_tiles/dawn-overlook.yaml`에 침엽수·석재·관목이 있다. 실제 배치·이동은 맵 원본을 따른다.
- 생성 지시: Use case: stylized-concept. Create a landscape environmental reference for Dawn Overlook, a fantasy game field. Image 1 is its field thumbnail: use its warm dawn sky, cool distant mountain layers and rocky overlook mood. Image 2 is another field's scene: use only its foreground-to-distance composition and rendering approach, not its meadow, flowers or buildings. Show an uneven rocky viewpoint with a few small conifers and dry grasses in the foreground, looking across distant unlabelled mountain ridges in warm early light. Refined 2D fantasy game illustration with fine warm brown outlines and soft cel shading. Simplify small details into clear grouped shapes while preserving subtle painted texture. Use gently softened shadow transitions, restrained highlights and material-appropriate texture. Keep silhouettes clear and readable. No people, animals, settlements, signs, text, grid or UI. Atmospheric reference, not a precise map, identifiable city view or visibility mechanic.
- 검토: 암반과 침엽수, 새벽 산 경관이 보이고 인물·도시·문자는 없다. 썸네일을 따른 먼 수면과 절벽은 실제 필드에서의 조망·높이가 검증되지 않았다. 특정 도시나 맵 공개의 근거가 아니며
- 사용 범위: 지역 분위기와 재질의 시각 참고. 세부 배치·실제 조망·통행 판정 및 게임 기능은 맵 원본과 설정을 따른다.

## 이전 원경 참고 v1

- 상태: 2026-12-16 사용자 채택. 기존 전망대 근경과 별도로 사용하는 제작용 베이스라인이다.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-16_20-53-22-19c13edb`, 1536×1024 PNG. 직접 참조는 직전 전망대 보완본(SHA-256 `19c13edbe5998ffb0688e93a520e1b8bb43ac58b6b23878641911faae2aa4752`)과 세 표식 배치 설명도 `bearing-markers-layout.png`(SHA-256 `5fedcf7a2be7b466064f87b95fb297e18903b09a84b35f229ebc7b1614c70c67`)다.
- 사용 범위: 원경의 단일 진입로, 석재 방향 표식 세 개, 새벽빛과 먼 탑 불빛을 표현하는 데 참고한다. 표식의 재질·배치와 실제 조망은 콘셉트 해석이며, 게임 런타임에는 등록하지 않는다.

## 폐기한 세계관 참고 삽화 v1 — 새벽 접근로 끝에서 보는 탑빛

- 상태: 2026-12-17 사용자 채택 후 폐기. SHA-256 `6712711654caec641c72551f4c4cded746811244234267533c6195e86e43e140`. 관리 ID `baseline.field.dawn-overlook.world-scene`, 버전 `v1`, 1536×1024 PNG.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-17_04-43-42-769b5a25`.
- 직접 참조 순서: `dawn-overlook-view-v1.png` (`23e2768b12f41dc2f044ca365d1e9567cca2aa41fd27ad13814a6d9044a23af3`), `dawn-overlook-v1.png` (`2e5a7c77b7fa85794715b38f0ed1688976d79dcb5ed75cdf7a9fd98cbc2c5d15`), `dawn-overlook-eagle-eye-v1.png` (`71a93b93066e2e6b61f009708c41e87fed44485fcd8e33624667121f4ad7b499`).
- 사용 범위: 단일 마른 진입로 끝에서 먼 탑빛과 길의 방향을 가늠한다. 생활권 방향 표식은 길의 갈래로 그리지 않는다. 그림은 제작용 콘셉트이며 확정 게임 배치·판정이 아니다.
- 검수 참고: 먼 탑빛은 일출 대비가 약하므로 길잡이 불빛의 가시성 기준으로 쓰지 않는다.

## 현행 파일과 제작 이력

- `dawn-overlook-v1.png` — 기록 SHA-256 `2e5a7c77b7fa85794715b38f0ed1688976d79dcb5ed75cdf7a9fd98cbc2c5d15`. 현행 베이스라인에 파일이 없다.
- `dawn-overlook-view-v1.png` — 기록 SHA-256 `23e2768b12f41dc2f044ca365d1e9567cca2aa41fd27ad13814a6d9044a23af3`. 현행 베이스라인에 파일이 없다.
