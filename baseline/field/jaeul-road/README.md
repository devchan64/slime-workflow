# 옛 중계로 필드 참조 이미지

| 이미지 | 용도 | 관리 ID | 등록 버전 | SHA-256 |
|---|---|---|---|---|
| [jaeul-road-eagle-eye-main.png](jaeul-road-eagle-eye-main.png) | 필드 전체 조감도 | `baseline.field.jaeul-road.eagle-eye` | main | `8b7c55cb4a73caa10307747c545e615e69571a0695084114f31efd650da8ab47` |
| [jaeul-road-battlefloor-main.png](jaeul-road-battlefloor-main.png) | 전투 바닥 원화 | `baseline.field.jaeul-road.battlefloor` | main | `077ffe01b0cdbbf860fabba7478f9b238c0afbc98f93d223b5473b81c62772fd` |
| [jaeul-road-battleaction-main.png](jaeul-road-battleaction-main.png) | 전투 액션 카드 배경 | `baseline.field.jaeul-road.battleaction` | main | `006f3fdd7a9476582b759cb7146e5e7d8be2722129a9e3a455aea93583ed7e4d` |

ImageGen r27.1 · 검수 리포트 `field-battlefloor-r27-1` · 해당 지역 이글아이뷰와 맷돌등성이 전투 바닥 구도를 참조한 전투 바닥 원화 채택.

ImageGen r27.2 · 검수 리포트 `field-battleaction-r27-1`에서 승인한 전투 액션 카드 배경 원화. 해당 지역의 조감도와 전투 바닥 원화를 참조했다.

## 이글아이뷰 제작 기준

2026-12-31 검수 리포트 `field-eagle-texture-02-r1`에서 승인한 OpenAI 이미지 편집본 r2을 조감도 main으로 채택했다. 제작 원본은 `exec-8f355453-4c9f-4fca-9ff4-8227740def25.png`이다.

이전 검수 리포트 `field-city-eagle-r1`의 `jaeul-road`에서 승인된 ImageGen r1을 채택했다. 생성 원본은 `exec-24467e86-4783-4e0e-83d2-d5b92b3514ec.png`이다.

남쪽 상공에서 내려다보며 화면 위가 북쪽이다. 검수 당시 slime-assets의 `assets/maps/` 아래 `field_tiles/jaeul-road.yaml`과 `field_waypoints/jaeul-road.yaml`을 기준으로 삼았다. 탑 서쪽 수레와 짐터에서 동서로 큰길이 이어집니다. 동쪽 붉은 지붕 옆으로 길이 열리고, 남쪽 수로행 갈래는 밧줄 말뚝 사이로 내려갑니다.

중앙 결계탑은 (16, 16)에 있다. 건물 외형과 실제 배치는 기존 원장을 유지한다.

| 출발 접점 | 방향·목적지 | 출발 좌표 | 경계까지의 길 | 상대 귀환 접점과 도착 좌표 | 원본 확대 |
|---|---|---|---|---|---|
| `jaeul-road-to-salt-flat` | 서 흰소금벌 | (0, 16) | 탑 → 짐터 앞 → 왼쪽 | `salt-flat-to-jaeul-road` (31, 4) | 통과 |
| `jaeul-road-to-jaeul` | 동 재울 | (31, 16) | 탑 → 경비센터 앞 → 오른쪽 | `jaeul-to-jaeul-road` (0, 10) | 통과 |
| `jaeul-road-to-jaeul-sluice` | 남 재울 지하 수로 | (24, 31) | 탑 → 동쪽 갈림길 → 밧줄 사이 → 아래 | `jaeul-sluice-to-jaeul-road` (24, 0) | 통과 |
