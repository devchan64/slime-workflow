# 돌온재 도시 배경 원화

현행 목록은 이 폴더에서 열 수 있는 제작용 원화만 포함한다. 도시의 실제 배치·통행은 게임 맵 원본을 따른다. 건물 배치의 기준은 [현행 도시 배치도](../../../../slime-assets/assets/maps/city_layouts/stonewarm.yaml)다.

| 이미지 | 참조 용도 | SHA-256 |
|---|---|---|
| [stonewarm-v1.png](stonewarm-v1.png) | 도시 전경 | `602f3b91883870ef8105845f240087fe68063f4f994fb03121129b269f535375` |
| [stonewarm-eagle-eye-v1.png](stonewarm-eagle-eye-v1.png) | 이글아이뷰 원경 | `ce5ae61c241d33779b36e8d0fcebb0331211c14100cb21ae940adc6677cd9db3` |
| [stonewarm-world-scene-v1.png](stonewarm-world-scene-v1.png) | 세계관 장면: 돌을 분류하고 작업을 인계하는 공방 | `6b04850a246c5091b6f348617aafee8045efdef1eefb2f0bf5325c6604d56d79` |

## 이글아이뷰 v1

- 상태: 2026-12-16 사용자 채택. 관리 ID `baseline.city.stonewarm.eagle-eye`, 버전 `v1`, 1536×1024 PNG.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-16_22-13-44-37fd99ce`. 직접 참조: 직전 조감 SHA-256 `37fd99ce1ecf99900119b5d6baff74e01c3e5dbfbe7c7627910417575fea44af`, 전체 맵 렌더 SHA-256 `5c3a89ef79c40aeb97c5c48ca2ba7bde31bf75f21d868ba7259e9df3b4109b2a`, `town-stonewarm-workshop-guide-v1.png` SHA-256 `8b13281835cfd88c472f1e54ed7f523d83e01ff4b7e1d445d6f7887ddcb3e314`.
- 사용 범위: 석조 공방과 자재 작업 마당, 보행로의 관계를 높은 사선 원경에서 표현하는 제작용 참고다. 세계관에 맞춘 콘셉트이며 런타임 배치·통행의 근거가 아니다.

## 세계관 참고 삽화 v1 — 돌을 분류하고 작업을 인계하는 공방

- 상태: 2026-12-17 사용자 채택. 관리 ID `baseline.city.stonewarm.world-scene`, 버전 `v1`, 1536×1024 PNG.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-17_04-43-42-9e9c0aca`.
- 직접 참조 순서: `town-stonewarm-workshop-guide-v1.png` (`8b13281835cfd88c472f1e54ed7f523d83e01ff4b7e1d445d6f7887ddcb3e314`), `stonewarm-v1.png` (`602f3b91883870ef8105845f240087fe68063f4f994fb03121129b269f535375`), `stonewarm-eagle-eye-v1.png` (`ce5ae61c241d33779b36e8d0fcebb0331211c14100cb21ae940adc6677cd9db3`).
- 사용 범위: 낮은 석조 공방 앞 마른 길에서 반입 자재와 검수대, 사람 통로가 서로 가리지 않게 배치한다. 그림은 제작용 콘셉트이며 확정 게임 배치·판정이 아니다.

## 이전 원화 — 제작 이력

아래 파일은 현행 베이스라인 폴더에 없다. 제작 당시의 용도와 해시만 보존하며, 위 삽화의 직접 참조 기록은 그대로 둔다.

- `town-stonewarm-guild-guide-v1.png` — 길드 회관. 기록 SHA-256 `602db916ba2b2df4ba01de85788426cd51930447aeb4282a1a049b56434ba335`.
- `town-stonewarm-bookshop-guide-v1.png` — 서점. 기록 SHA-256 `aaae38bac7cb578faaf8c1bde3487748b53030f5d6188fa1c3700436a8b6fc5c`.
- `town-stonewarm-inn-guide-v1.png` — 여관. 기록 SHA-256 `9cdacb8b2548736db56d4208a00fb42c0e545674b93a2f0170b227ab2b8af2d4`.
- `town-stonewarm-workshop-guide-v1.png` — 대장간·공방. 기록 SHA-256 `8b13281835cfd88c472f1e54ed7f523d83e01ff4b7e1d445d6f7887ddcb3e314`.
- `town-stonewarm-market-guide-v1.png` — 시장. 기록 SHA-256 `758de068077ac0a5965b3b7ce0f578bc91b70fdecf643c2f6d64f5869dd73439`.
- `town-stonewarm-residence-small-guide-v1.png` — 일반 주택 가. 기록 SHA-256 `09cfde27bb0bcddd805987f614165b902295449d9139aa3508810fcf391e7c8a`.
- `town-stonewarm-residence-artisan-guide-v1.png` — 일반 주택 나. 기록 SHA-256 `f156db9541ac308ad68bbec45cc12fb9e4a64366d89ef778455d3f9abdcdb3e3`.
