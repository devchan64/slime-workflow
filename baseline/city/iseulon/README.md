# 이슬온 도시 배경 원화

도시 전경은 월드맵 썸네일을 기준으로 삼고, 가까운 시점의 장면은 진입로·안뜰·장터 삽화를 함께 참조한다. 기존 전경과 장면 삽화는 같은 작업공간의 `slime-assets` 원본에 대한 상대 심볼릭 링크다. 해시는 정리 시점의 원본을 식별한다.

| 원화 | 참조 용도 | SHA-256 |
|---|---|---|
| [iseulon-v1.png](iseulon-v1.png) | 도시 전경과 건물 색감 | `5864dfa75ffc417fce4d6e8b96aad2b4461a5008a445eaaa811916f336cc7d99` |
| [iseulon-approach-v1.webp](iseulon-approach-v1.webp) | 마을 진입로 | `b865e275f806d89a9701030af34072c92b1c19de81233c566c22d4d23368d820` |
| [iseulon-courtyard-v1.webp](iseulon-courtyard-v1.webp) | 마을 안뜰 | `756612d0563b353f1507c928b361b6ca136ed0cfefe2469bef124ff98bf72366` |
| [iseulon-market-awning-v1.webp](iseulon-market-awning-v1.webp) | 장터 차양과 적재장으로 이어지는 오프닝 배경 | `e4422137b013d8e1356c0e8d9d56ce0bbeb2db91b50ba55bcd3571690155be5f` |
| [iseulon-eagle-eye-v1.png](iseulon-eagle-eye-v1.png) | 이글아이뷰 원경 | `fd18b1d0b08e17c91625ac7905884edda477ede4005897987bcf86c30ad6bac9` |

## 이글아이뷰 v1

- 상태: 2026-12-16 사용자 채택. 관리 ID `baseline.city.iseulon.eagle-eye`, 버전 `v1`, 1536×1024 PNG.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-16_22-13-44-fc02ee99`. 직접 참조: 직전 조감 SHA-256 `fc02ee99272815e7843efe5608c49954ff556e43ea9be7785510dcb5836aa5f9`, 전체 맵 렌더 SHA-256 `f0ebaabc8c6d8ab237633268568ec3e6c05c2fc3a376a98aca65d18e76d001d8`, `iseulon-market-awning-v1.webp` SHA-256 `e4422137b013d8e1356c0e8d9d56ce0bbeb2db91b50ba55bcd3571690155be5f` (전송용 PNG SHA-256 `3d0fd280c71ae5bbcef10764d72fdc59a286bbc9e67ec69da2e424efe5ac173d`).
- 사용 범위: 초원 진입로·공동 마당·길드와 장터의 관계를 높은 사선 원경에서 표현하는 제작용 참고다. 세계관에 맞춘 콘셉트이며 런타임 배치·통행의 근거가 아니다.
