# 바람매듭 도시 참조 이미지

| 이미지 | 용도 | 관리 ID | 등록 버전 | SHA-256 |
|---|---|---|---|---|
| [windknot-eagle-eye-main.png](windknot-eagle-eye-main.png) | 도시 전체 조감도 | `baseline.city.windknot.eagle-eye` | main | `ad348ffd47461de8e331c8560a5aaa4310b6d3619dfa8c5e5af7af1063902f8a` |

## 이글아이뷰 제작 기준

검수 리포트 `field-city-eagle-r1`의 `windknot`에서 승인된 ImageGen r2를 채택했다. 생성 원본은 `exec-3ed3cde2-403d-4cc4-a664-524ae6445b79.png`이다.

남쪽 상공에서 내려다보며 화면 위가 북쪽이다. 검수 당시 slime-assets의 `assets/maps/` 아래 `city_layouts/windknot.yaml`을 기준으로 삼았다. 북쪽 두 깃대에서 안내판으로 이어진다. 동쪽 수레 정비터를 유지하고 r1의 남서쪽 노점을 시장 건물로 통합했다.

원장 9동을 바탕으로 배경 주택을 추가했다. 북부·중부·남부 목표는 6·5·5동이다. 원장 9동 · 원화 북·중·남 6 + 4 + 5 = 15동이다. 축소본에서 구역을 구분하고 전체 화면에서 진입로를 따라갔다. 확대해 독립 건물만 세고 노점과 붙은 차양은 제외했다.

| 출발 접점 | 방향·목적지 | 출발 좌표 | 경계까지의 길 | 상대 귀환 접점과 도착 좌표 | 원본 확대 |
|---|---|---|---|---|---|
| `windknot-to-windknot-road` | 북 바람매듭 갈림길 | (16, 0) | 안내판 → 깃대 → 위 | `windknot-road-to-windknot` (16, 31) | 통과 |
