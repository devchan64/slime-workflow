# 흰마루 도시 참조 이미지

| 이미지 | 용도 | 관리 ID | 등록 버전 | SHA-256 |
|---|---|---|---|---|
| [whiteridge-eagle-eye-main.png](whiteridge-eagle-eye-main.png) | 도시 전체 조감도 | `baseline.city.whiteridge.eagle-eye` | main | `186e73fb85b76c508391638b4595dadf6666ae237d6d7b5bf3fa7955cd3223da` |

## 이글아이뷰 제작 기준

검수 리포트 `field-city-eagle-r1`의 `whiteridge`에서 승인된 ImageGen r1을 채택했다. 생성 원본은 `exec-d45b6f86-c405-4ab6-b4e3-f902c19d1f44.png`이다.

남쪽 상공에서 내려다보며 화면 위가 북쪽이다. 검수 당시 slime-assets의 `assets/maps/` 아래 `city_layouts/whiteridge.yaml`을 기준으로 삼았다. 서쪽 신호등에서 노점을 지나 원형 광장으로 이어진다. 흰 암벽과 동쪽 천 수선대가 특징이다. 독립 시장 건물을 노점으로 표현했다.

원장 9동을 바탕으로 배경 주택을 추가했다. 북부·중부·남부 목표는 6·5·5동이다. 원장 9동 · 원화 북·중·남 6 + 4 + 5 = 15동이다. 축소본에서 구역을 구분하고 전체 화면에서 진입로를 따라갔다. 확대해 독립 건물만 세고 노점과 붙은 차양은 제외했다.

| 출발 접점 | 방향·목적지 | 출발 좌표 | 경계까지의 길 | 상대 귀환 접점과 도착 좌표 | 원본 확대 |
|---|---|---|---|---|---|
| `whiteridge-to-whiteridge-pass` | 서 흰마루 고갯길 | (0, 20) | 광장 → 신호등 → 왼쪽 | `whiteridge-pass-to-whiteridge` (31, 16) | 통과 |
