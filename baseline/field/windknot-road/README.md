# 바람매듭 갈림길 필드 참조 이미지

| 이미지 | 용도 | 관리 ID | 등록 버전 | SHA-256 |
|---|---|---|---|---|
| [windknot-road-eagle-eye-main.png](windknot-road-eagle-eye-main.png) | 필드 전체 조감도 · r3 채택 | `baseline.field.windknot-road.eagle-eye` | main | `f16a9ec478c4822eacce946de51670de233bafcf05079896b2d4e810d83f98ea` |
| [windknot-road-cart-workshop-main.png](windknot-road-cart-workshop-main.png) | 수레 작업장과 결계탑 · 국소 참고 | `baseline.field.windknot-road.cart-workshop` | main | `30be7e359a095c87bbff332c92cccc1a5b159ae641c43e66afb0a9f0b6b5faf4` |
| [windknot-road-battlefloor-main.png](windknot-road-battlefloor-main.png) | 전투 바닥 원화 | `baseline.field.windknot-road.battlefloor` | main | `0963391acc44ea343e6401408ba876c82b90b0e3475cf4311c9d706bd76a6899` |
| [windknot-road-battleaction-main.png](windknot-road-battleaction-main.png) | 전투 액션 카드 배경 | `baseline.field.windknot-road.battleaction` | main | `4c53891c718ee23932131e433815b6215a9a2f7b2e988e9f17c139f970b3421e` |

검수 리포트 `field-eagle-wide-02-r1`에서 승인한 ImageGen r3를 전체 조감도로 채택했다. 생성 원본은 `exec-61140a5e-c47a-4517-943d-1345396d12f0.png`이다. 이전 r2는 수레 작업장과 결계탑의 국소 참고 원화로 재분류했다.

2026-12-31 검수 리포트 `field-eagle-texture-04-r1`에서 승인한 ImageGen r2를 이전 조감도로 채택했다. 생성 원본은 `exec-970cb897-fdfe-4051-985d-42aa15a9878a.png`이다.

ImageGen r27.1 · 검수 리포트 `field-battlefloor-r27-1` · 해당 지역 이글아이뷰와 맷돌등성이 전투 바닥 구도를 참조한 전투 바닥 원화 채택.

ImageGen r27.1 · 검수 리포트 `field-battleaction-r27-1`에서 승인한 전투 액션 카드 배경 원화. 해당 지역의 조감도와 전투 바닥 원화를 참조했다.

## 이글아이뷰 제작 기준

검수 리포트 `field-city-eagle-r1`의 `windknot-road`에서 승인된 ImageGen r1을 채택했다. 생성 원본은 `exec-0baf109d-4776-4eaa-b71d-b1293703da52.png`이다.

남쪽 상공에서 내려다보며 화면 위가 북쪽이다. 검수 당시 slime-assets의 `assets/maps/` 아래 `field_tiles/windknot-road.yaml`과 `field_waypoints/windknot-road.yaml`을 기준으로 삼았다. 동쪽 길이 탑 앞에서 남쪽으로 꺾입니다. 서쪽의 수레 정비터는 막힌 마당이며 남쪽 길 왼편에 청록 지붕이 있습니다.

중앙 결계탑은 (16, 16)에 있다. 건물 외형과 실제 배치는 기존 원장을 유지한다.

| 출발 접점 | 방향·목적지 | 출발 좌표 | 경계까지의 길 | 상대 귀환 접점과 도착 좌표 | 원본 확대 |
|---|---|---|---|---|---|
| `windknot-road-to-whiteridge-pass` | 동 흰마루 고갯길 | (31, 16) | 탑 → 굽은 길 → 오른쪽 | `whiteridge-pass-to-windknot-road` (0, 16) | 통과 |
| `windknot-road-to-windknot` | 남 바람매듭 | (16, 31) | 탑 → 경비센터 오른쪽 → 아래 | `windknot-to-windknot-road` (16, 0) | 통과 |
