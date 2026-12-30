# 소금여울 도시 배경 원화

문서 버전: main

[도시 전경](saltford-v1.png)은 게임용 썸네일 v1을 직접 참조한다. 제작 당시 입력명은 `saltford-v2.png`였다.

현행 목록은 이 폴더에서 열 수 있는 제작용 원화만 포함한다. 도시의 실제 배치·통행은 게임 맵 원본을 따른다. 건물 배치의 기준은 [현행 도시 배치도](../../../../slime-assets/assets/maps/city_layouts/saltford.yaml)다.

| 이미지 | 참조 용도 | SHA-256 |
|---|---|---|
| [saltford-v1.png](saltford-v1.png) | 도시 전경 | `79571dae31bd6194c9369813c7a1e8127cb71c08e42e95afeff3c50d89eacd88` |
| [saltford-eagle-eye-main.png](saltford-eagle-eye-main.png) | 이글아이뷰 원경 main · r7 채택 | `6fe33b1964312d56164cfb50ff8bf2596ac29b96ddcd95eb9c21e704e5bd30f6` |

## 배경에서 제외한 원화

아래 번호와 장면 설명은 제작 당시의 기록이다. 폐기한 인물 원화는 배경 참조에서 제외한다.

- 인물 포함으로 폐기 · 세계관 장면: 마른 소금과 젖은 화물의 검수 · `saltford-world-scene-v1` · SHA-256 `0d60f9d7dd4d125846e58559565f6bf718d7d08055b2efd37eb5a530c96fb15f` · 이전 문서 기록 `015d4f0f39469794c5eb6164b694a3468da5c2318e04209d8c43294737147017`

## 이글아이뷰 main

위가 북쪽이다. 서쪽 짠물둔덕과 북쪽 흰소금벌에서 오는 길이 계량 마당 위에서 만난다. 소금 창고와 시장 아래로 건조장 여섯 곳이 세 곳씩 나뉜다. 주요 시설 6동과 주택 9동으로 총 15동이다. 도시 배치보다 주택 1동이 많다.

관리 ID `baseline.city.saltford.eagle-eye` · 1536×1024 PNG · ImageGen `04380d58-f3ad-4486-918a-507fc0393e66`. 현행 도시 건물 빌보드를 참조한 r7을 채택했다. 실제 배치와 통행은 도시 배치 원장을 따른다.

### 이전 이글아이뷰 v1 제작 이력

[직전 원화 r5](saltford-eagle-eye-v1.png) · SHA-256 `04b32fc89be058535baea5eb6e87475d5dc845ad62373448092d39f4e9a0a542`

- 상태: 2026-12-16 사용자 채택. 관리 ID `baseline.city.saltford.eagle-eye`, 버전 `v1`, 1536×1024 PNG.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-16_22-13-44-e0ec9519`. 직접 참조: 직전 조감 SHA-256 `e0ec9519beab1b33b8462930b8c69519843169c4a3be46ca8dec9759dfea05d4`, 전체 맵 렌더 SHA-256 `4d3f1e39b782aed3897566d2888e0f16db64a8350ea15f1549c5ba64566f75af`, `town-saltford-warehouse-guide-v1.png` SHA-256 `5b86335407b2b96f2314f6483d596f727371d11fc3d9e5ee31f4ce7409cbc0b8`.
- 사용 범위: 상단 창고와 하단 소금 작업장을 잇는 돌둑·계단의 관계를 높은 사선 원경에서 표현하는 제작용 참고다. 세계관에 맞춘 콘셉트이며 런타임 배치·통행의 근거가 아니다.

## 폐기한 세계관 참고 삽화 v1 — 마른 소금과 젖은 화물의 검수

- 상태: 2026-12-17 사용자 채택 후 폐기. 관리 ID `baseline.city.saltford.world-scene`, 버전 `v1`, 1536×1024 PNG.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-17_04-43-42-7ceb1d3e`.
- 직접 참조 순서: `town-saltford-warehouse-guide-v1.png` (`5b86335407b2b96f2314f6483d596f727371d11fc3d9e5ee31f4ce7409cbc0b8`), `saltford-v1.png` (`79571dae31bd6194c9369813c7a1e8127cb71c08e42e95afeff3c50d89eacd88`), `saltford-eagle-eye-v1.png` (`7f735ab687798671db133b3ac27f3bb4aef2f20671eaf409fe7cce43a0510d43`).
- 사용 범위: 돌둑 위 창고 처마 아래 저울과 마른 소금 자루를 두고, 젖은 포대는 따로 말린다. 뒤쪽 마른 계단으로 아래 작업장이 보인다. 그림은 제작용 콘셉트이며 확정 게임 배치·판정이 아니다.

## 이전 원화 — 제작 이력

아래 파일은 현행 베이스라인 폴더에 없다. 제작 당시의 용도와 해시만 보존하며, 위 삽화의 직접 참조 기록은 그대로 둔다.

- `town-saltford-guild-guide-v1.png` — 길드 회관. 기록 SHA-256 `8fb1981c9dbb0a4704f783b3b0b0c082f1c763e459d32b6a008f6f0e1149abb1`.
- `town-saltford-bookshop-guide-v1.png` — 서점. 기록 SHA-256 `9f2ac0aa6c10d8561aaa499abdf4fb6421d864eaf74e16c25e7cebffa3b26c93`.
- `town-saltford-inn-guide-v1.png` — 여관. 기록 SHA-256 `79e052ba5cf4cf741bbd9b02dd5afc5ae2724fcaccb893316916c4c20b10efee`.
- `town-saltford-workshop-guide-v1.png` — 대장간·공방. 기록 SHA-256 `426af194f795e384ba93da0e060868ff6fed2e570fb623d94a0a228b451c5e99`.
- `town-saltford-market-guide-v1.png` — 시장. 기록 SHA-256 `1db1349c1d62625c3c47be022eae4d74dc9be9095a27c42f00bbdb268ad3f93a`.
- `town-saltford-cottage-thatch-guide-v1.png` — 일반 주택 가. 기록 SHA-256 `363df826e64f453d8461cb72237bc02b5b8a6d5cf374b2bf2a12bba24f3a1801`.
- `town-saltford-cottage-shingle-guide-v1.png` — 일반 주택 나. 기록 SHA-256 `db293231db39c277d66741796be789bfc8605f9c187e5fcb0643f880da4f49f0`.
- `town-saltford-warehouse-guide-v1.png` — 소금 창고. 기록 SHA-256 `5b86335407b2b96f2314f6483d596f727371d11fc3d9e5ee31f4ce7409cbc0b8`.
