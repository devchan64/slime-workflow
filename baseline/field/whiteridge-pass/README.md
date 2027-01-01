# 흰마루 고갯길 필드 참조 이미지

| 이미지 | 용도 | 관리 ID | 등록 버전 | SHA-256 |
|---|---|---|---|---|
| [whiteridge-pass-eagle-eye-main.png](whiteridge-pass-eagle-eye-main.png) | 필드 전체 조감도 | `baseline.field.whiteridge-pass.eagle-eye` | main | `faf2a265489ffa7917c320f25b31c10dbc8be17c3dda4e5056ed4f4a8d25e495` |
| [whiteridge-pass-battlefloor-main.png](whiteridge-pass-battlefloor-main.png) | 전투 바닥 원화 | `baseline.field.whiteridge-pass.battlefloor` | main | `9d6cf84fdf03374ba5328fe8725d679d7027ec9770176ec3e34114180aab4a94` |
| [whiteridge-pass-battleaction-main.png](whiteridge-pass-battleaction-main.png) | 전투 액션 카드 배경 | `baseline.field.whiteridge-pass.battleaction` | main | `a8f32d31c32b64f98c77ffe94a4350e45a9cc685a3884bd696382681b5383986` |

2026-12-31 검수 리포트 `field-eagle-texture-04-r1`에서 승인한 ImageGen r2를 조감도 main으로 채택했다. 생성 원본은 `exec-3d5670b5-73cd-4264-aa6d-f1cf8f835039.png`이다.

ImageGen r27.1 · 검수 리포트 `field-battlefloor-r27-1` · 해당 지역 이글아이뷰와 맷돌등성이 전투 바닥 구도를 참조한 전투 바닥 원화 채택.

ImageGen r27.1 · 검수 리포트 `field-battleaction-r27-1`에서 승인한 전투 액션 카드 배경 원화. 해당 지역의 조감도와 전투 바닥 원화를 참조했다.

## 이글아이뷰 제작 기준

검수 리포트 `field-city-eagle-r1`의 `whiteridge-pass`에서 승인된 ImageGen r1을 채택했다. 생성 원본은 `exec-fee61805-d5e9-4df1-885e-ecd00c04ed77.png`이다.

남쪽 상공에서 내려다보며 화면 위가 북쪽이다. 검수 당시 slime-assets의 `assets/maps/` 아래 `field_tiles/whiteridge-pass.yaml`과 `field_waypoints/whiteridge-pass.yaml`을 기준으로 삼았다. 탑 아래 삼거리에서 좌우 고갯길과 남쪽 내리막이 보입니다. 북쪽 석회암 능선, 동쪽 짐터와 붉은 지붕의 위치를 확인한다.

중앙 결계탑은 (16, 16)에 있다. 건물 외형과 실제 배치는 기존 원장을 유지한다.

| 출발 접점 | 방향·목적지 | 출발 좌표 | 경계까지의 길 | 상대 귀환 접점과 도착 좌표 | 원본 확대 |
|---|---|---|---|---|---|
| `whiteridge-pass-to-salt-flat` | 남 흰소금벌 | (16, 31) | 탑 → 삼거리 → 아래 | `salt-flat-to-whiteridge-pass` (16, 0) | 통과 |
| `whiteridge-pass-to-whiteridge` | 동 흰마루 | (31, 16) | 탑 → 짐터 아래 → 오른쪽 | `whiteridge-to-whiteridge-pass` (0, 20) | 통과 |
| `whiteridge-pass-to-windknot-road` | 서 바람매듭 갈림길 | (0, 16) | 탑 → 삼거리 → 왼쪽 | `windknot-road-to-whiteridge-pass` (31, 16) | 통과 |
