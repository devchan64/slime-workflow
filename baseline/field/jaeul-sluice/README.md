# 재울 지하 수로 필드 참조 이미지

| 이미지 | 용도 | 관리 ID | 등록 버전 | SHA-256 |
|---|---|---|---|---|
| [jaeul-sluice-eagle-eye-main.png](jaeul-sluice-eagle-eye-main.png) | 필드 전체 조감도 · r3 채택 | `baseline.field.jaeul-sluice.eagle-eye` | main | `d8d39f687adebafdf27493eedfa186d29ae9ad8bb6f195c04b4c257388e92261` |
| [jaeul-sluice-battlefloor-main.png](jaeul-sluice-battlefloor-main.png) | 전투 바닥 원화 | `baseline.field.jaeul-sluice.battlefloor` | main | `c98ea52cc96a258f30d9e2700c88233a60b5342eeabd6c142f3ec7045ccbe313` |
| [jaeul-sluice-battleaction-main.png](jaeul-sluice-battleaction-main.png) | 전투 액션 카드 배경 | `baseline.field.jaeul-sluice.battleaction` | main | `cee79ab5b2ce074bdec4d2aa3186bdd751f47eed98b19625f3bbc56b843eedef` |

2026-12-31 검수 리포트 `field-eagle-texture-07-r1`에서 승인한 ImageGen r3을 조감도 main으로 채택했다. 생성 원본은 `exec-823b8c58-083f-4b4b-98f3-df8bdd738243.png`이다.

ImageGen r27.1 · 검수 리포트 `field-battlefloor-r27-1` · 해당 지역 이글아이뷰와 맷돌등성이 전투 바닥 구도를 참조한 전투 바닥 원화 채택.

ImageGen r27.2 · 검수 리포트 `field-battleaction-r27-1`에서 승인한 전투 액션 카드 배경 원화. 해당 지역의 조감도와 전투 바닥 원화를 참조했다.

## 이글아이뷰 제작 기준

검수 리포트 `field-city-eagle-r1`의 `jaeul-sluice`에서 승인된 ImageGen r2를 채택했다. 생성 원본은 `exec-1dcb9f0b-84d1-463c-a882-0e5dd976a34b.png`이다.

남쪽 상공에서 내려다보며 화면 위가 북쪽이다. 검수 당시 slime-assets의 `assets/maps/` 아래 `field_tiles/jaeul-sluice.yaml`과 `field_waypoints/jaeul-sluice.yaml`을 기준으로 삼았다. 노천 협곡으로 보였던 r1을 지하 석실로 바꿨습니다. 중앙 탑에서 수문 오른쪽을 지나 북동쪽 터널로 이어집니다. 양쪽 물길이 만나는 남쪽은 배수로입니다.

중앙 결계탑은 (16, 16)에 있다. 건물 외형과 실제 배치는 기존 원장을 유지한다.

| 출발 접점 | 방향·목적지 | 출발 좌표 | 경계까지의 길 | 상대 귀환 접점과 도착 좌표 | 원본 확대 |
|---|---|---|---|---|---|
| `jaeul-sluice-to-jaeul-road` | 북 옛 중계로 | (24, 0) | 탑 → 수문 오른쪽 → 상단 터널 | `jaeul-road-to-jaeul-sluice` (24, 31) | 통과 |
