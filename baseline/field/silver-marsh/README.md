# 은빛 습지 필드 참조 이미지

| 이미지 | 용도 | 관리 ID | 등록 버전 | SHA-256 |
|---|---|---|---|---|
| [silver-marsh-eagle-eye-main.png](silver-marsh-eagle-eye-main.png) | 이글아이뷰 원경 참고 · r7 채택 | `baseline.field.silver-marsh.eagle-eye` | main | `ac5eb03d1eb1a1520f735fc581656cd9fdb74bb0ca00e233db83f0899eb630b7` |
| [silver-marsh-world-scene-v1.png](silver-marsh-world-scene-v1.png) | 세계관 장면: 갈대 사이 작은 수면과 마른 길 | `baseline.field.silver-marsh.world-scene` | v1 | `6350d625503d751f3be6ba81a141a9a4ec7ff2358ca256cc8d3a808cb25e64db` |
| [silver-marsh-battleaction-main.png](silver-marsh-battleaction-main.png) | 전투 액션 카드 배경 · r27.1 채택 | `baseline.field.silver-marsh.battleaction` | main | `1e39b5d8fe2b7768b825cb51822d05fc1795301c77da28e7605465c39b8832f6` |

ImageGen · 검수 리포트 `field-action-texture-21-25-r27-1`에서 승인한 액션 카드 배경 원화.

2026-12-31 검수 리포트 `field-eagle-texture-07-r1`에서 승인한 ImageGen r7을 조감도 main으로 채택했다. 생성 원본은 `exec-5bccadc8-b722-428d-9696-dd406dc0132a.png`이다.

### 필드 화풍 2차 검수 채택본

- OpenAI API · [silver-marsh-world-scene-v1.png](silver-marsh-world-scene-v1.png)

## 이전 지역 환경 참고 v1 — 제작 이력

- 상태: 2026-12-15 사용자 채택. 제작용 베이스라인이며 게임에 직접 표시하는 에셋은 아니다.
- 출처: OpenAI 내장 이미지 생성 `exec-cdfeb2df-9c29-4e20-abec-df3adef0779b.png`. `image.ui.world-map.silver-marsh` v1 SHA-256 `73bd020c8dc22bcae30c62231d08519dabe7ada5b81503220cea6f908fd2164a` — 은빛 갈대·작은 물가·밝은 색감. 참조 2: `image.backend.story.meadow-dewdrop-v1.webp` v1 SHA-256 `8d59a389d2e816c112744598f1bf5ddf0c938f6af4ab082d60d34f6d979a8850` — 가까운 전경과 뒤의 지역 맥락을 잇는 구도만 참고한다.
- 근거: `slime-lore/world/cities/REGIONAL-LIFE.md`의 갈대와 작은 수면이 생업과 서식지를 나누는 설정; 과다 채취 시스템은 없다. `slime-system-docs/world/battlefields/silver-marsh-region-data.md`의 은빛 갈대·진흙·습지길과 물을 제외한 육지 전투영역. `slime-assets/assets/maps/field_tiles/silver-marsh.yaml`에 은빛 갈대·물·진흙 풀이 있다. 실제 배치·통행은 맵 원본을 따른다.
- 생성 지시: Use case: stylized-concept. Create a landscape environmental reference for Silver Marsh, a fantasy game field. Image 1 is its field thumbnail: retain the silvery reed plumes, soft green banks and small reflective water surfaces. Image 2 is another field's scene: use only its close foreground detail with the environment visible behind, not its meadow flowers, road or buildings. Show a close cluster of silver-tipped reeds rooted on a muddy grassy bank; beyond it small calm pools and more reeds spread through a bright wetland. Refined 2D fantasy game illustration with fine warm brown outlines and soft cel shading. Simplify small details into clear grouped shapes while preserving subtle painted texture. Use gently softened shadow transitions, restrained highlights and material-appropriate texture. Keep silhouettes clear and readable. No people, animals, boats, bridges, buildings, text, grid or UI. Atmospheric reference, not a precise map or a harvesting mechanic.
- 검토: 은빛 갈대와 진흙 둑·잔잔한 물이 보이고 사람·동물·배·다리·문자는 없다. 그림 속 수면은 연결되어 넓게 보이므로 실제 작은 수면의 개수·경계나 통행의 근거로 사용하지 않는다.
- 사용 범위: 지역 분위기와 재질의 시각 참고. 세부 배치·실제 조망·통행 판정 및 게임 기능은 맵 원본과 설정을 따른다.

## 이글아이뷰 원경 참고 v1

- 상태: 2026-12-16 사용자 채택. 기존 은빛 갈대 근경을 대체하지 않는 제작용 베이스라인이다.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-16_18-27-02-c51b212b`, 1536×1024 PNG. 직접 참조는 앞선 은빛 습지 이글아이뷰(`2026-12-16_18-24-29-1727621d`, SHA-256 `c51b212b1b6a583e24d37637b96e4f9e1dbbefd42446b01f166ba466ea05c820`)와 위 지역 환경 참고 v1이다.
- 사용 범위: 높은 사선 원경에서 분리된 작은 수면, 불규칙한 은빛 갈대 군락, 열린 진흙 둑과 이어진 마른 길의 관계를 표현하는 데 참고한다. 정확한 배치·통행은 맵 원본을 따르며 게임 런타임에는 등록하지 않는다.

## 세계관 참고 삽화 v1 — 갈대 사이 작은 수면과 마른 길

- 상태: 2026-12-17 사용자 채택. 관리 ID `baseline.field.silver-marsh.world-scene`, 버전 `v1`, 1536×1024 PNG.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-17_04-43-42-a5890beb`.
- 직접 참조 순서: `silver-marsh-reeds-v1.png` (`816d80d2375c0aba679f5adeb4c67d36f4039a5c788804b5f53d5ec9b4821d82`), `silver-marsh-v1.png` (`73bd020c8dc22bcae30c62231d08519dabe7ada5b81503220cea6f908fd2164a`), `silver-marsh-eagle-eye-v1.png` (`451c1b18efb10434ccf2e8ea264825312de2b0465db6265e4dec93c76359dbd8`).
- 사용 범위: 은빛 갈대와 진흙, 서로 떨어진 작은 수면이 보이고 마른 습지길이 가운데를 지난다. 넓은 호수로 바꾸지 않는다. 그림은 제작용 콘셉트이며 확정 게임 배치·판정이 아니다.

## 현행 파일과 제작 이력

- `silver-marsh-v1.png` — 기록 SHA-256 `73bd020c8dc22bcae30c62231d08519dabe7ada5b81503220cea6f908fd2164a`. 현행 베이스라인에 파일이 없다.
- `silver-marsh-reeds-v1.png` — 기록 SHA-256 `816d80d2375c0aba679f5adeb4c67d36f4039a5c788804b5f53d5ec9b4821d82`. 현행 베이스라인에 파일이 없다.
