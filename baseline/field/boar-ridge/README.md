# 강모 능선 필드 참조 이미지

| 이미지 | 용도 | 관리 ID | 등록 버전 | SHA-256 |
|---|---|---|---|---|
| [boar-ridge-v1.png](boar-ridge-v1.png) | 필드 전경 | `image.ui.world-map.boar-ridge` | v1 | `135480ba9d5aaee3170a6136348d76aaf17f6cbcb642bd2f838fcefed02ae6f0` |
| [boar-ridge-tracks-v1.png](boar-ridge-tracks-v1.png) | 지역 환경 참고 | `baseline.field.boar-ridge.tracks` | v1 | `5a94e64864024fc13708ae4ac93cb215a918535a99daa70f4ab02ed80dda447c` |
| [boar-ridge-eagle-view-v1.png](boar-ridge-eagle-view-v1.png) | 필드 조감 참고 | `baseline.field.boar-ridge.eagle-view` | v1 | `c09e193e09cdc71b10049dda1b1c94b84fe313876d09ccb743c32ed19f3f8f71` |
| [boar-ridge-eagle-view-v2.png](boar-ridge-eagle-view-v2.png) | 필드 조감 보완 | `baseline.field.boar-ridge.eagle-view` | v2 | `a2092bcdfe3c0da5028a3683973fa006d70f957606b1d9e1233a8c0116e7d194` |

## 필드 조감 참고 v2

- 상태: 2026-12-16 사용자 채택. 기존 조감 v1을 보존한다.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-16_21-19-20-35d12da9`, 1536×1024 PNG. 직접 참조는 직전 조감 보완본(`2026-12-16_21-09-49-c09e193e`, SHA-256 `35d12da92f9cf4315dd4bd2a2d46d2c74e081ca639cdf5eec26f05473055c461`)과 위 목록의 지역 환경 참고 v1이다.
- 사용 범위: 높은 사선 원경에서 자연 암반, 나무뿌리를 돌아가는 흙길과 길가의 작은 짐승 흔적을 표현하는 데 참고한다. 발자국은 종이나 위험도 표식이 아니며, 실제 배치·연결·통행은 맵 원본을 따른다. 게임 런타임에는 등록하지 않는다.

## 필드 조감 참고 v1

- 상태: 2026-12-15 사용자 채택. 제작용 베이스라인이며 게임에 직접 표시하는 등록 에셋은 아니다.
- 출처: OpenAI 이미지 편집 작업 `2026-12-15_22-22-32-de1024e6`. 강모 능선 전체 맵 PNG SHA-256 `c18b8373061b1bb6b0b26e92f3eb55487effcece1dba10a887c12f148d478aea`를 직접 참조했다.
- 근거: `REGIONAL-LIFE.md`의 드러난 뿌리와 짐승 흔적, `boar-ridge-region-data.md`의 흙길·바위·관목·그루터기, 등록된 `field_waypoints/boar-ridge.yaml`의 바람 구릉·깨진 채석장·잿빛 숲가 연결과 기존 지역 베이스라인을 참고했다.
- 검토 및 사용 범위: 나무·관목 사이의 흙길과 바위 지대가 보인다. 그림의 높은 절벽과 석재가공처럼 보이는 암반은 시각적 해석이며 실제 시설이나 지형의 근거가 아니다. 지역 분위기와 구성 참고로 사용하고 실제 배치·이동 연결·통행 판정은 등록 맵 원본을 따른다.

## 지역 환경 참고 v1

- 상태: 2026-12-15 사용자 채택. 제작용 베이스라인이며 게임에 직접 표시하는 에셋은 아니다.
- 출처: OpenAI 내장 이미지 생성 `exec-d6e578ae-26c2-4f7d-8594-d9bdadf7e5cc.png`. `image.ui.world-map.boar-ridge` v1 SHA-256 `135480ba9d5aaee3170a6136348d76aaf17f6cbcb642bd2f838fcefed02ae6f0` — 지역의 바위·흙길·뿌리·흔적과 색감. 참조 2: `image.backend.story.meadow-cart-tracks-v1.webp` v1 SHA-256 `6e2685a44e29ae84d558ecbef0ca184464a43313e0ecd1f378a82051bd92185f` — 가까운 시점의 장면 구성과 처리; 이슬 초원의 꽃·지형은 가져오지 않는다.
- 근거: `slime-server-private/docs/design/world/cities/REGIONAL-LIFE.md`의 드러난 뿌리와 짐승 발자국, 운반 일정에 여유를 둔다는 설명. `slime-server-private/docs/design/world/battlefields/boar-ridge-region-data.md`의 흙길·바위·관목·그루터기. `slime-assets/assets/maps/field_waypoints/boar-ridge.yaml`의 바람 구릉·깨진 채석장·잿빛 숲가 연결. 장면은 지형 좌표나 위험도를 확정하지 않는다.
- 생성 지시: Use case: stylized-concept. Create a landscape environment reference for the fantasy game field Boar Ridge. Image 1 is the field thumbnail: use its earthy colors, rocky ridge path, exposed roots and animal tracks as visual anchors. Image 2 is a different field's scene illustration: use only its close traveler-height framing and rendering approach, not its meadow setting. Show an uneven dirt route winding across a rocky ridge, with exposed tree roots and a few animal footprints near the foreground; rocks, shrubs and a stump border the route. Keep the path legible and continuous. Refined 2D fantasy game illustration with fine warm brown outlines and soft cel shading. Simplify small details into clear grouped shapes while preserving subtle painted texture. Use gently softened shadow transitions, restrained highlights and material-appropriate texture. Keep silhouettes clear and readable. No people, animals, buildings, signs, text, grid or UI. The illustration is atmospheric, not an exact map.
- 검토: 길과 발자국, 바위, 뿌리, 관목과 그루터기가 보인다. 사람·동물·시설·문자는 보이지 않는다. 먼 산은 썸네일에서 따온 배경 표현으로, 특정 지명·거리·실제 조망을 뜻하지 않는다. 이미지의 발자국은 위험도 판단 근거가 아니다.
- 사용 범위: 지역 분위기와 재질의 시각 참고. 세부 배치·실제 조망·통행 판정 및 게임 기능은 맵 원본과 설정을 따른다.
