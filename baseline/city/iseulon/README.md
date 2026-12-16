# 이슬온 도시 배경 원화

현행 목록은 이 폴더에서 열 수 있는 제작용 원화만 포함한다. 도시의 실제 배치·통행은 게임 맵 원본을 따른다.

| 원화 | 참조 용도 | SHA-256 |
|---|---|---|
| [iseulon-approach-v1.webp](iseulon-approach-v1.webp) | 마을 진입로 | `b865e275f806d89a9701030af34072c92b1c19de81233c566c22d4d23368d820` |
| [iseulon-courtyard-v1.webp](iseulon-courtyard-v1.webp) | 마을 안뜰 | `756612d0563b353f1507c928b361b6ca136ed0cfefe2469bef124ff98bf72366` |
| [iseulon-market-awning-v1.webp](iseulon-market-awning-v1.webp) | 장터 차양과 적재장으로 이어지는 오프닝 배경 | `e4422137b013d8e1356c0e8d9d56ce0bbeb2db91b50ba55bcd3571690155be5f` |
| [iseulon-eagle-eye-v1.png](iseulon-eagle-eye-v1.png) | 이글아이뷰 원경 | `fd18b1d0b08e17c91625ac7905884edda477ede4005897987bcf86c30ad6bac9` |
| [iseulon-world-scene-v1.png](iseulon-world-scene-v1.png) | 세계관 장면: 길드 앞 첫 인계 | `82f17c4e1e205a19198bf192be90c532efb621ec9e54af80bf3016fac291900b` |

## 이글아이뷰 v1

- 상태: 2026-12-16 사용자 채택. 관리 ID `baseline.city.iseulon.eagle-eye`, 버전 `v1`, 1536×1024 PNG.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-16_22-13-44-fc02ee99`. 직접 참조: 직전 조감 SHA-256 `fc02ee99272815e7843efe5608c49954ff556e43ea9be7785510dcb5836aa5f9`, 전체 맵 렌더 SHA-256 `f0ebaabc8c6d8ab237633268568ec3e6c05c2fc3a376a98aca65d18e76d001d8`, `iseulon-market-awning-v1.webp` SHA-256 `e4422137b013d8e1356c0e8d9d56ce0bbeb2db91b50ba55bcd3571690155be5f` (전송용 PNG SHA-256 `3d0fd280c71ae5bbcef10764d72fdc59a286bbc9e67ec69da2e424efe5ac173d`).
- 사용 범위: 초원 진입로·공동 마당·길드와 장터의 관계를 높은 사선 원경에서 표현하는 제작용 참고다. 세계관에 맞춘 콘셉트이며 런타임 배치·통행의 근거가 아니다.

## 세계관 참고 삽화 v1 — 길드 앞 첫 인계

- 상태: 2026-12-17 제작용 베이스라인 반영. 관리 ID `baseline.city.iseulon.world-scene`, 버전 `v1`, 1536×1024 PNG.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-17_04-25-35-a0efe813`.
- 직접 참조 순서: `iseulon-market-awning-v1.webp` (`e4422137b013d8e1356c0e8d9d56ce0bbeb2db91b50ba55bcd3571690155be5f`, 전송 PNG `3d0fd280c71ae5bbcef10764d72fdc59a286bbc9e67ec69da2e424efe5ac173d`), `iseulon-v1.png` (`5864dfa75ffc417fce4d6e8b96aad2b4461a5008a445eaaa811916f336cc7d99`), `iseulon-eagle-eye-v1.png` (`fd18b1d0b08e17c91625ac7905884edda477ede4005897987bcf86c30ad6bac9`).
- 사용 범위: 눈높이에서 길드 문턱·공동 마당·장터의 관계를 보여준다. 바구니 인계는 지역 생활의 시각적 해석이며 확정 NPC나 게임 이벤트가 아니다.

## 이전 원화 — 제작 이력

아래 파일은 현행 베이스라인 폴더에 없다. 제작 당시의 용도와 해시만 보존하며, 위 삽화의 직접 참조 기록은 그대로 둔다.

- `iseulon-v1.png` — 도시 전경과 건물 색감. 기록 SHA-256 `5864dfa75ffc417fce4d6e8b96aad2b4461a5008a445eaaa811916f336cc7d99`.
