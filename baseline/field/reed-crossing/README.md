# 갈대 여울 필드 참조 이미지

| 이미지 | 용도 | 관리 ID | 등록 버전 | SHA-256 |
|---|---|---|---|---|
| [empty-yard-v1.webp](empty-yard-v1.webp) | 적재장 스토리 장면 MS-SC0024 | `image.backend.story.ms-s01-ep01-art-041` | v3 | `37f7cf17a00cca5192d5b111eab4de76fba1d4cbfba92465c7fae587b09b61a4` |
| [reed-crossing-eagle-eye-v1.png](reed-crossing-eagle-eye-v1.png) | 이글아이뷰 원경 참고 | `baseline.field.reed-crossing.eagle-eye` | v1 | `e1de405c64a7a53aa6c6596c04561b74c03db119116c56fdfb96d0df517fa257` |
| [reed-crossing-world-scene-v1.png](reed-crossing-world-scene-v1.png) | 세계관 장면: 갈대 물가를 지나는 마른 둑길 | `baseline.field.reed-crossing.world-scene` | v1 | `9400c04147a0a4b2d45490f3fe305eeea63604dc44179796e4021ecd1573c479` |
| [reed-crossing-escort-v1.png](reed-crossing-escort-v1.png) | 운송대 후미와 호위 지점 | `baseline.field.reed-crossing.escort` | v1 | `7556dd5e0e9868308c9b559dd93455ad2720b43527b425aba0f2c2d265d04a21` |
| [reed-crossing-landing-overview-v1.png](reed-crossing-landing-overview-v1.png) | 인계터 01 · 운송대 둑길과 인계터 조감도 | `baseline.field.reed-crossing.landing.overview` | v1 | `b693feea3e3925cbda0e9f2c943c641703428227fe932caa18b0093375a9d1c9` |
| [reed-crossing-landing-junction-v1.png](reed-crossing-landing-junction-v1.png) | 인계터 02 · 옛 인계터와 새 인계터 | `baseline.field.reed-crossing.landing.junction` | v1 | `8f93c2dcc76a7c7647aec8fd08b2735bb1cad37e3b89ff6b1645d32d8b03acb7` |
| [reed-crossing-landing-post-v1.png](reed-crossing-landing-post-v1.png) | 인계터 03 · 쇠고리 말뚝과 바퀴 자국 | `baseline.field.reed-crossing.landing.post` | v1 | `18156930d411a41b42ce163a6655075abb5b0b03af041ff01da0377b7cda7a6c` |
| [reed-crossing-landing-map-v1.png](reed-crossing-landing-map-v1.png) | 인계터 04 · 지도와 발자국 조사 지점 | `baseline.field.reed-crossing.landing.map` | v1 | `cc7965e6f3ea00a13ccbdac39ea6e9eef2e5fd389fe2c5b05ead80a57a037029` |
| [reed-crossing-landing-return-v1.png](reed-crossing-landing-return-v1.png) | 인계터 05 · 물이 차오른 귀로 | `baseline.field.reed-crossing.landing.return` | v1 | `eab2277cf3095d9965b52f8fccd5b1d180f7b2ba4029a7c7228607b8af9f1136` |
| [reed-crossing-landing-blocking-v1.png](reed-crossing-landing-blocking-v1.png) | 인계터 06 · 다온·가온·라온의 위치와 비례 | `baseline.field.reed-crossing.landing.blocking` | v1 | `c485b218da0441a0f4b0aaf0e4f8c0a21bbfb01aa056f2d8770651a8a0b5b7a2` |

스토리 삽화는 에셋 저장소의 등록 원본에 연결한다. 장면의 시각적 참고이며 그림 속 시설·소품의 위치나 통행을 실제 맵의 배치로 확정하지 않는다. [현장 검수 기록](../../../../slime-server-private/docs/design/world/main-story/scene-trigger-review.md)에 따르면 중계소·적재장과 말뚝 등의 현장 표현은 미확정이다. 실제 위치와 이동은 등록 맵 원본을 따른다.

## 이전 지역 환경 참고 v1 — 제작 이력

- 상태: 2026-12-15 사용자 채택. 제작용 베이스라인이며 게임에 직접 표시하는 에셋은 아니다.
- 출처: OpenAI 내장 이미지 생성 `exec-43d8ba56-4e26-4808-894b-4ed2e77f5765.png`. 월드맵 썸네일 `image.ui.world-map.reed-crossing` v1, SHA-256 `892b489ae576c8874d3236f21533ad7ded339b03caba7cdf961e5d80f2a06b5b`. 색감·갈대·둑·물의 시각 참조. 전투 배경은 성·폭포 등 설정 확인이 안 된 부분이 있어 입력하지 않는다.
- 근거: `slime-server-private/docs/design/world/cities/REGIONAL-LIFE.md`의 상인이 물이 아닌 마른 둑으로 건넌다는 지역 생활 설정; `slime-assets/assets/maps/field_waypoints/reed-crossing.yaml`의 안개 호수·갈대나루 연결; `slime-assets/assets/maps/field_tiles/reed-crossing.yaml`의 물·진흙 풀·풀 지형. 배치와 이동 판정은 맵 원본을 따른다.
- 생성 지시: Use case: stylized-concept. Create a landscape environmental baseline illustration for the fantasy game field Reed Crossing. Reference image 1 is the existing field thumbnail: use its palette, quiet water, tall reeds and earthen bank as visual anchors. Show a continuous dry earth causeway winding through shallow wetland, with water and reeds on both sides, viewed from a traveler-height oblique perspective. Soft painterly miniature fantasy, simplified natural forms, diffuse daylight, calm atmosphere. The path remains dry and traversable. No people, creatures, boats, bridges, distant city landmarks, text, grid or UI. This is an atmospheric reference, not a map layout.
- 검토: 물과 갈대 사이로 끊기지 않은 마른 흙 둑이 보이며 썸네일의 색과 형태를 따른다. 인물·배·다리·도시·문자 없음.  둑의 형태는 실제 맵 좌표가 아니다.
- 사용 범위: 지역 분위기와 재질의 시각 참고. 세부 배치·실제 조망·통행 판정 및 게임 기능은 맵 원본과 설정을 따른다.

## 이글아이뷰 원경 참고 v1

- 상태: 2026-12-16 사용자 채택. 기존 흙 둑 근경과 스토리 삽화를 대체하지 않는 제작용 베이스라인이다.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-16_18-38-35-a35d10a0`, 1536×1024 PNG. 직접 참조는 앞선 갈대 여울 이글아이뷰(`2026-12-16_18-31-31-083a7e99`, SHA-256 `a35d10a0df67e2575c5940da0f581a11ccb5f6e608f31651ffd429c64e94f4a0`)와 위 지역 환경 참고 v1이다.
- 사용 범위: 안개 호수 방향과 갈대나루 방향을 잇는 마른 흙 둑, 양쪽의 얕은 물과 갈대 군락을 넓은 사선 원경에서 표현하는 데 참고한다. 정확한 배치·통행은 맵 원본을 따르며 게임 런타임에는 등록하지 않는다.

## 세계관 참고 삽화 v1 — 갈대 물가를 지나는 마른 둑길

- 상태: 2026-12-17 사용자 채택. 관리 ID `baseline.field.reed-crossing.world-scene`, 버전 `v1`, 1536×1024 PNG.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-17_04-43-42-70e10070`.
- 직접 참조 순서: `reed-crossing-causeway-v1.png` (`726e8ae8a180936c310af68f54b68f299a0a3149f1b8a4fc13fe975715246f4a`), `reed-crossing-v1.png` (`892b489ae576c8874d3236f21533ad7ded339b03caba7cdf961e5d80f2a06b5b`), `reed-crossing-eagle-eye-v1.png` (`e1de405c64a7a53aa6c6596c04561b74c03db119116c56fdfb96d0df517fa257`).
- 사용 범위: 앞뒤 육지에 붙은 흙 둑의 양옆으로 얕은 물과 갈대를 배치한다. 배나 별도 교량이 이동을 대신하지 않는다. 그림은 제작용 콘셉트이며 확정 게임 배치·판정이 아니다.

## 현행 파일과 제작 이력

- `reed-crossing-v1.png` — 기록 SHA-256 `892b489ae576c8874d3236f21533ad7ded339b03caba7cdf961e5d80f2a06b5b`. 현행 베이스라인에 파일이 없다.
- `reed-landing-v1.webp` — 기록 SHA-256 `6e8c4845cafa4e0c39523d39294de9dffb766349378ba0273e7a355e0ec518a1`. 현행 베이스라인에 파일이 없다.
- `relay-side-door-v1.webp` — 기록 SHA-256 `7a110be346740160b99d33cd05af67537f105de2549817161199de707aabbee0`. 현행 베이스라인에 파일이 없다.
- `reed-crossing-causeway-v1.png` — 기록 SHA-256 `726e8ae8a180936c310af68f54b68f299a0a3149f1b8a4fc13fe975715246f4a`. 현행 베이스라인에 파일이 없다.

## 운송대 호위 지점

2026-12-19 사용자 채택. OpenAI Images API `gpt-image-2` high, 1536×864 PNG. 갈대 여울의 조감도와 세계관 삽화, [운송대와 짐수레](../../main-story/season-1/vehicles/freight-wagon/README.md), 06 초안을 참조했다. 마지막 수레의 뒷바퀴 옆에서 호위자가 걸을 수 있는 마른 둑의 폭을 참고한다.

## 갈대 여울 인계터

2026-12-19 사용자 채택. OpenAI Images API `gpt-image-2` high, 1536×864 PNG 6장. 갈대 여울 조감도·세계관 삽화와 [운송대 및 짐수레](../../main-story/season-1/vehicles/freight-wagon/README.md)를 참조했다. 원본은 `sc0018-landing/01.png`부터 `06.png`까지다. 06은 API 편집 결과에서 오른손 영역만 적용했다.

- 01·02에서 진입 방향 왼쪽은 물에 잠긴 옛 인계터, 오른쪽은 상자와 자루를 쌓은 새 적재장이다. 맞은편 나무와 짧은 울타리 아래로 바퀴 자국이 이어진다.
- 03은 말뚝의 쇠고리와 수면 높이, 04는 지도 바위와 발자국 실험 전 마른 흙의 위치를 정한다. 지도에는 푸른 물길과 갈색 길을 표시한다.
- 05는 수위가 오른 뒤 진입로의 왼쪽 바퀴 자국이 잠긴 상태다. 06은 다온·가온·라온의 비례와 위치를 정한다. 다온은 물속 말뚝에서 떨어진 뭍에 선다. 가온은 오른손이 맨손이고 왼손에 장갑을 낀다.
