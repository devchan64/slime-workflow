# 재울 도시 참조 이미지

| 이미지 | 용도 | 관리 ID | 등록 버전 | SHA-256 |
|---|---|---|---|---|
| [jaeul-eagle-eye-main.png](jaeul-eagle-eye-main.png) | 도시 전체 조감도 | `baseline.city.jaeul.eagle-eye` | main | `99a3afdb7cf3e7ae4f0baef3edf5de1f5cf50d97268237d9ec1b40c1118a9faa` |

## 이글아이뷰 제작 기준

검수 리포트 `field-city-eagle-r1`의 `jaeul`에서 승인된 ImageGen r1을 채택했다. 생성 원본은 `exec-2d07649f-3093-461b-9e3a-36b4c10beda0.png`이다.

남쪽 상공에서 내려다보며 화면 위가 북쪽이다. 검수 당시 slime-assets의 `assets/maps/` 아래 `city_layouts/jaeul.yaml`을 기준으로 삼았다. 서쪽 길드 앞 진입로가 상단 광장과 연결됩니다. 여관 계단 아래 남서쪽 시장, 동쪽 수레 공방을 확인한다. 붉은 협곡은 외곽 연출입니다.

원장 9동을 바탕으로 배경 주택을 추가했다. 북부·중부·남부 목표는 6·5·5동이다. 원장 9동 · 원화 북·중·남 6 + 4 + 5 = 15동이다. 축소본에서 구역을 구분하고 전체 화면에서 진입로를 따라갔다. 확대해 독립 건물만 세고 노점과 붙은 차양은 제외했다.

| 출발 접점 | 방향·목적지 | 출발 좌표 | 경계까지의 길 | 상대 귀환 접점과 도착 좌표 | 원본 확대 |
|---|---|---|---|---|---|
| `jaeul-to-jaeul-road` | 서 옛 중계로 | (0, 10) | 광장 → 길드 앞 → 왼쪽 | `jaeul-road-to-jaeul` (31, 16) | 통과 |
