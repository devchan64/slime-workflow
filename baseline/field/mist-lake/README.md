# 안개 호수 필드 참조 이미지

| 이미지 | 용도 | 관리 ID | 등록 버전 | SHA-256 |
|---|---|---|---|---|
| [mist-lake-eagle-view-v1.png](mist-lake-eagle-view-v1.png) | 필드 조감 참고 | `baseline.field.mist-lake.eagle-view` | v1 | `6ceb9db99f1bba616a625f6b2f9503d8c027cdd16418dc9724016b10140f19da` |
| [mist-lake-world-scene-v1.png](mist-lake-world-scene-v1.png) | 세계관 장면: 안개 속 육상 길과 물 경계 | `baseline.field.mist-lake.world-scene` | v1 | `9c9e640d7a2be979e80c42253711a288f0a1a25bc0aaa3e75ad37dc0d928bd1c` |

### 필드 화풍 2차 검수 채택본

- OpenAI API · [mist-lake-world-scene-v1.png](mist-lake-world-scene-v1.png)

2026-12-21 화풍 재검수 후 OpenAI Images API로 새로 제작했다. [mist-lake-eagle-view-v1.png](mist-lake-eagle-view-v1.png) — v1 채택. 아래의 이전 제작 기록은 당시 원본 기준이다.

## 필드 조감 참고 v1

- 상태: 2026-12-15 사용자 채택. 제작용 베이스라인이며 게임에 직접 표시하는 등록 에셋은 아니다.
- 출처: OpenAI 이미지 편집 작업 `2026-12-15_21-55-15-9c7f6543`. 안개 호수 전체 맵 PNG SHA-256 `f0f8af38d994705071f4fa3472ff79ade47d9afe8e40215749b54f0240251f8e`를 직접 참조했다.
- 근거: 등록된 `field_waypoints/mist-lake.yaml`의 이슬 초원·갈대 여울·은빛 습지 연결과 월드맵 전경 및 육지 전투필드 참고의 풀·갈대·바위·안개 분위기를 활용했다. 육지 전투필드의 물 제외 조건은 이 전체 필드 조감도에 적용하지 않는다.
- 검토 및 사용 범위: 호수·갈대·침엽수·흙길과 옅은 안개가 보인다. 전체 화면을 채우도록 호수와 주변을 확장한 해석이므로 세부 배치·조망과 길의 형상은 실제 맵과 다를 수 있다. 실제 연결·통행 판정은 등록 맵 원본을 따른다.

## 전투필드 환경 참고 v1

- 상태: 2026-12-15 사용자 채택. 제작용 베이스라인이며 게임에 직접 표시하는 에셋은 아니다.
- 출처: OpenAI 이미지 생성, `exec-bb98f06e-c8c4-472b-8d98-9175ca6f7aa1.png`. 참조 원본은 위 월드맵 전경 썸네일 v1이다.
- 생성 지시: 썸네일의 색감과 안개를 바탕으로 물·물길·다리 없이 풀 공터, 갈대 가장자리, 바위와 숲 가장자리가 이어지는 2D 판타지 전투 공간을 표현한다. 사람·몬스터·격자·문자·UI는 제외한다.
- 사용 범위: 풀·갈대·바위와 안개의 색감 및 분위기 참고. 그림의 배치나 세부 물체를 맵 좌표·통행 판정·타일 도안으로 사용하지 않는다. 작은 돌이나 식생만으로 차단 여부를 판단하지 않는다.

## 세계관 참고 삽화 v1 — 안개 속 육상 길과 물 경계

- 상태: 2026-12-17 사용자 채택. 관리 ID `baseline.field.mist-lake.world-scene`, 버전 `v1`, 1536×1024 PNG.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-17_04-43-42-e5c34211`.
- 직접 참조 순서: `mist-lake-battle-land-v1.png` (`d80420eb5880682d0afecef88e06713c836b7bff9337404e3825d145227c7cec`), `mist-lake-v1.png` (`49f415828c3a200d2e85903a1a13e48c428e5d55725f5fdb7d23632d77e4be6f`), `mist-lake-eagle-view-v1.png` (`8e679378d2937faa15fd0fd67d4c73543a29b4f405ab9050d2f870c01b198c37`).
- 사용 범위: 옅은 안개 속 갈대 기슭을 따라 마른 길이 굽는다. 길이 물을 건너지 않아도 이어지는 구도다. 그림은 제작용 콘셉트이며 확정 게임 배치·판정이 아니다.

## 현행 파일과 제작 이력

- `mist-lake-v1.png` — 기록 SHA-256 `49f415828c3a200d2e85903a1a13e48c428e5d55725f5fdb7d23632d77e4be6f`. 현행 베이스라인에 파일이 없다.
- `mist-lake-battle-land-v1.png` — 기록 SHA-256 `d80420eb5880682d0afecef88e06713c836b7bff9337404e3825d145227c7cec`. 현행 베이스라인에 파일이 없다.
