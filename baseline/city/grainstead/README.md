# 곡온벌 도시 배경 원화

현행 목록은 이 폴더에서 열 수 있는 제작용 원화만 포함한다. 도시의 실제 배치·통행은 게임 맵 원본을 따른다. 건물 배치의 기준은 [현행 도시 배치도](../../../../slime-assets/assets/maps/city_layouts/grainstead.yaml)다.

| 이미지 | 참조 용도 | SHA-256 |
|---|---|---|
| [grainstead-eagle-eye-v1.png](grainstead-eagle-eye-v1.png) | 이글아이뷰 원경 · r8 채택 | `3b2dfd6cd369ec12eb010d061897f71a9e41d7abbd53e334602263f05988499d` |

## 이글아이뷰 v1

- 현행 채택본은 r8이다. 최초 조감도에서 인물을 제외한 r6를 구도 참조로 사용해 이글아이뷰를 유지하고 밀밭·수목·초가지붕의 질감을 보완했다. 마을 전체와 공동 창고, 건조 마당, 풍차, 외곽 도로망을 함께 확인할 수 있다.
- 관리 ID `baseline.city.grainstead.eagle-eye`와 기존 v1 경로를 유지한다. 이미지젠으로 제작한 1536×1024 PNG다.
- 직전 채택본은 Git `b642147d`에 보존되어 있다. SHA-256 `49dcbcb4e883bdf917a4396ace5bd6548ead936a359209144d60092c9409b156`.

### 최초 채택본 제작 이력

- 상태: 2026-12-16 사용자 채택. 관리 ID `baseline.city.grainstead.eagle-eye`, 버전 `v1`, 1536×1024 PNG.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-16_22-13-44-a9894dab`. 직접 참조: 직전 조감 SHA-256 `a9894dab22023dbfcfce0d8eb768999f277089a1043aae3cff87a01d96d8e6f7`, 전체 맵 렌더 SHA-256 `412a9d2c0202d6a9075c8890bcc6ddfdf0a16aa867537ad25f476cc03b0a55c6`, `town-grainstead-communal-granary-v2.png` SHA-256 `27e88ca76171435866896604a6d9b460ce1969395b84edbd2ced862d78e42a06`.
- 사용 범위: 공동 곡물창고와 건조·적재 마당, 외곽 제분 시설의 관계를 높은 사선 원경에서 표현하는 제작용 참고다. 세계관에 맞춘 콘셉트이며 런타임 배치·통행의 근거가 아니다.

## 폐기한 세계관 참고 삽화 v1 — 건조 마당에서 공동 창고로

- 상태: 2026-12-17 사용자 채택 후 폐기. SHA-256 `f43da3e1781e2d19abae440073b9294b5e42ba2fb9d884de056d27c5e5704369`. 관리 ID `baseline.city.grainstead.world-scene`, 버전 `v1`, 1536×1024 PNG.
- 출처: OpenAI Images API `gpt-image-2.6-flare`, 편집 작업 `2026-12-17_04-43-42-64416dc1`.
- 직접 참조 순서: `town-grainstead-communal-granary-v2.png` (`27e88ca76171435866896604a6d9b460ce1969395b84edbd2ced862d78e42a06`), `grainstead-v2.png` (`b8d8ef10985b7bb1ecb2bc307270ea7d19dde39959b5cbbf31a333f4fd1a7e84`), `grainstead-eagle-eye-v1.png` (`b867a0a714048a120482a07932695fae051aacee9d433a2766ffd67e82295d44`).
- 사용 범위: 널찍한 마당의 건조대에서 환기되는 창고 입구와 출고 쪽 수레까지 한 흐름으로 보인다. 그림은 제작용 콘셉트이며 확정 게임 배치·판정이 아니다.

## 이전 원화 — 제작 이력

아래 파일은 현행 베이스라인 폴더에 없다. 제작 당시의 용도와 해시만 보존하며, 위 삽화의 직접 참조 기록은 그대로 둔다.

- `grainstead-v2.png` — 도시 전경. 기록 SHA-256 `b8d8ef10985b7bb1ecb2bc307270ea7d19dde39959b5cbbf31a333f4fd1a7e84`.
- `town-grainstead-guild-guide-v2.png` — 길드 회관. 기록 SHA-256 `0d19cbd10168383705fdef42079987b42af7a80f588fa503dd5366df0ad3bf49`.
- `town-grainstead-bookshop-guide-v2.png` — 서점. 기록 SHA-256 `8d97d791fb3e0a47729c636746b258941212729e3e93d3c51324b5624fe6db3c`.
- `town-grainstead-inn-guide-v2.png` — 여관. 기록 SHA-256 `1814b6a81701add09d7f464f894f99bd5584abced4f0ef8bf86acf7523c9ee6c`.
- `town-grainstead-workshop-guide-v2.png` — 대장간·공방. 기록 SHA-256 `5b3c437704909b99eacf520eef24181f6f35f174378041e0565656dec1f082de`.
- `town-grainstead-market-guide-v2.png` — 시장. 기록 SHA-256 `a806ad8cba50f2a64ae7bb45b2b4ac6d31b6324783ffb352b079c81e9ef8eb97`.
- `town-grainstead-cottage-thatch-guide-v2.png` — 일반 주택 가. 기록 SHA-256 `6fea888390f59ba7257994bdc7ada9d3f865396c820040ae4ed65ad8cd432f80`.
- `town-grainstead-cottage-shingle-guide-v2.png` — 일반 주택 나. 기록 SHA-256 `91249341bf6f56ee0f705843f0d5496d893e6d52caf09a1454058c0060dd1f83`.
- `town-grainstead-communal-granary-v2.png` — 공동 곡물창고. 기록 SHA-256 `27e88ca76171435866896604a6d9b460ce1969395b84edbd2ced862d78e42a06`.
