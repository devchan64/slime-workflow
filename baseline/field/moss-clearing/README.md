# 이끼 공터 필드 참조 이미지

| 이미지 | 용도 | 관리 ID | 등록 버전 | SHA-256 |
|---|---|---|---|---|
| [moss-clearing-eagle-eye-main.png](moss-clearing-eagle-eye-main.png) | 필드 전체 조감도 · r5 채택 | `baseline.field.moss-clearing.eagle-eye` | main | `197d2554319da0b015369e9f8f641f4c34e8409df084fb1550bcacf6eba3a2ba` |
| [moss-clearing-stump-moss-main.png](moss-clearing-stump-moss-main.png) | 그루터기와 이끼 식생 · 국소 참고 | `baseline.field.moss-clearing.stump-moss` | main | `63ed8c5c44a8bbaee253eab07a48a971b95087fb96a0d609c0ebddbc237eb9eb` |
| [moss-clearing-world-scene-v1.png](moss-clearing-world-scene-v1.png) | 세계관 장면: 벌목이 멈춘 뒤의 큰 그루터기 · r6 채택 | `baseline.field.moss-clearing.world-scene` | v1 | `75fdedb7cb76b1c18687cabf915faace16a3a5f0f53a93645349f0b42e8b58a3` |
| [moss-clearing-battleaction-main.png](moss-clearing-battleaction-main.png) | 전투 액션 카드 배경 · r27.1 채택 | `baseline.field.moss-clearing.battleaction` | main | `eb2c6e51f386c5cdb51c4ea37f9498363ae5f0f8744312a1e65cd7a5f703fc16` |

ImageGen · 검수 리포트 `field-action-texture-16-20-r27-1`에서 승인한 액션 카드 배경 원화.

검수 리포트 `field-eagle-wide-03-r1`에서 승인한 r5 후보를 전체 조감도로 채택했다. 기존 조감도는 「그루터기와 이끼 식생」 국소 참고 원화로 보존했다.

2026-12-31 검수 리포트 `field-eagle-texture-06-r1`에서 승인한 ImageGen r2을 조감도 main으로 채택했다. 생성 원본은 `exec-5757410e-5c66-4968-96c2-8148f0a2ee66.png`이다.

2026-12-21 화풍 재검수 후 OpenAI Images API로 새로 제작했다. `moss-clearing-eagle-eye-v1.png` — v1 채택. 아래의 이전 제작 기록은 당시 원본 기준이다.

## 이전 지역 환경 참고 v1 — 제작 이력

- 상태: 2026-12-15 사용자 채택. 제작용 베이스라인이며 게임에 직접 표시하는 에셋은 아니다.
- 출처: OpenAI 내장 이미지 생성 `exec-6bb07af9-1b52-45e2-a8e8-e922009f656d.png`. `image.ui.world-map.moss-clearing` v1 SHA-256 `06f1b69c8e9f006c56c949b11663e8f2887c94be446c005120ca09657df035cc` — 큰 이끼 그루터기와 햇빛 드는 공터. 참조 2: `image.backend.story.meadow-dewdrop-v1.webp` v1 SHA-256 `8d59a389d2e816c112744598f1bf5ddf0c938f6af4ab082d60d34f6d979a8850` — 가까운 전경과 뒤의 지역 맥락을 잇는 구도만 참고한다.
- 근거: `slime-lore/world/cities/REGIONAL-LIFE.md`의 벌목이 멈춘 공터를 이끼와 거인이 되찾는 설정; 거인을 악의적인 산림 파괴자로 단정하지 않는다. `slime-system-docs/world/battlefields/moss-clearing-region-data.md`의 야외 등록 큰 이끼 그루터기·고사리·버섯·덩굴, 실제 가림과 차단 범위는 후속 검수가 필요하다. `slime-assets/assets/maps/field_tiles/moss-clearing.yaml`에 고사리·어린 나무 등이 있다. 실제 배치·통행은 맵 원본을 따른다.
- 생성 지시: Use case: stylized-concept. Create a landscape environmental reference for Moss Clearing, a fantasy game field. Image 1 is its field thumbnail: retain the great old moss-covered stump, green clearing and surrounding woodland. Image 2 is another field's illustration: use only its close foreground detail with the environment visible behind, not its meadow flowers, road or buildings. Show the weathered side of an old broad stump close in the foreground, covered in moss with small ferns and young plants at its roots; a quiet sunlit clearing and trees continue behind it. Logging stopped long ago. Refined 2D fantasy game illustration with fine warm brown outlines and soft cel shading. Simplify small details into clear grouped shapes while preserving subtle painted texture. Use gently softened shadow transitions, restrained highlights and material-appropriate texture. Keep silhouettes clear and readable. No people, animals, tools, buildings, text, grid or UI. Atmospheric reference, not a precise map or a tree-cutting mechanic.
- 검토: 이끼 낀 그루터기와 고사리·어린 식생, 밝은 공터가 보이며 인물·도구·문자는 없다. 전경과 배경에 큰 그루터기 둘이 표현되었으므로 실제 맵의 개수·위치나 차단 범위를 뜻하지 않는다.
- 사용 범위: 지역 분위기와 재질의 시각 참고. 세부 배치·실제 조망·통행 판정 및 게임 기능은 맵 원본과 설정을 따른다.

## 이글아이뷰 원경 참고 v1

- 상태: 2026-12-16 사용자 채택. 기존 그루터기 근경을 대체하지 않는 제작용 베이스라인이다.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-16_18-53-22-cc84fe91`, 1536×1024 PNG. 직접 참조는 앞선 이끼 공터 이글아이뷰(`2026-12-16_18-39-49-c47fcab4`, SHA-256 `cc84fe91eb7d20d21978a6483e09def89e9043ab305cd199d20329793df11c88`)와 위 지역 환경 참고 v1이다.
- 사용 범위: 높은 사선 원경에서 숲에 둘러싸인 공터, 오래된 큰 이끼 그루터기, 마른 길과 어린 식생으로 숲이 다시 자라는 모습을 표현하는 데 참고한다. 정확한 배치·통행은 맵 원본을 따르며 게임 런타임에는 등록하지 않는다.

## 세계관 참고 삽화 v1 — 벌목이 멈춘 뒤의 큰 그루터기

- 상태: 2026-12-17 사용자 채택. 관리 ID `baseline.field.moss-clearing.world-scene`, 버전 `v1`, 1536×1024 PNG.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-17_04-43-42-b797e2e9`.
- 직접 참조 순서: `moss-clearing-stump-v1.png` (`616efaf4334c186171609d0bb7faa113d73248d9436974892a2d561875f3ba4e`), `moss-clearing-v1.png` (`06f1b69c8e9f006c56c949b11663e8f2887c94be446c005120ca09657df035cc`), `moss-clearing-eagle-eye-v1.png` (`0f8a7758c0402cfe858b36afa1e883b59ad353619255f15a019acbbfee137a04`).
- 사용 범위: 평평한 공터 한쪽의 큰 이끼 그루터기와 고사리가 보이고 숲 쪽에서 마른 길이 조용히 들어온다. 그림은 제작용 콘셉트이며 확정 게임 배치·판정이 아니다.

## 현행 파일과 제작 이력

- `moss-clearing-v1.png` — 기록 SHA-256 `06f1b69c8e9f006c56c949b11663e8f2887c94be446c005120ca09657df035cc`. 현행 베이스라인에 파일이 없다.
- `moss-clearing-stump-v1.png` — 기록 SHA-256 `616efaf4334c186171609d0bb7faa113d73248d9436974892a2d561875f3ba4e`. 현행 베이스라인에 파일이 없다.
