# 관리도구 전체 화면 순회 · 2026-12-13

[관리 GUI 화면 목록](screen-inventory.md)에서 이어지는 실제 브라우저 검수 기록이다. 공식 관리 GUI의 게시 메뉴와 대화 도구, 관리 카탈로그, React 라우트, 서비스별 이력 주소를 대조했다. 같은 화면에 도달하는 서로 다른 경로도 각각 기록한다.

## 순회 집계

| 항목 | 관측 수 |
|---|---:|
| 기본 목록의 독립 진입 주소 | 158 |
| 두 배율에서 응답 화면을 실측한 주소 | 158 |
| 목적 화면 대신 운영 대화로 연결된 주소 | 4 |
| 두 배율에서 방문한 대화 패널 | 32 |
| 종료 응답을 확인한 별도 경로 | 10 |
| 두 배율 모두 페이지 제목이 24px인 경로 | 77 |
| 전체 문서 가로 넘침 재현 경로 | 1 |

게시 원본·게이트웨이 별칭·종료 주소까지 포함한 조사 대상은 독립 주소 275개와 대화 패널 32개다. 독립 주소 중 두 배율에서 응답 화면이 표시된 곳은 254개다. 종료 응답 20개, 매개변수 없는 정적 검수 진입점의 404 응답 1개를 별도 확인했다. 두 게시 버전과 지도 원본 주소를 포함해 목적 화면이 운영 대화로 바뀐 경로는 38개다.

같은 목적 화면의 메뉴와 직접 주소는 중복 집계된다. 아래 표에서 도달 주소와 제목을 확인할 수 있다.

## 독립 진입점

1440×1100 Chrome 창에서 기본 배율과 200%로 열었다. 측정 열은 페이지 제목의 계산된 글자 크기, 문서 가로 넘침, Tab 입력 후 초점 요소 순이다. 안내·도움말·이력 등 읽기 전용 접이식 영역이 있으면 Enter로 열고 다시 닫았다. 상태별 검수는 별도로 기록한다.

| 출처 | 진입 주소 | 도달 주소 | 페이지 제목 | 기본 배율 | 200% | 펼침·복귀(기본/200%) |
|---|---|---|---|---|---|---|
| 게시 animation-1 | /management?review=animation-1 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool | 스프라이트 시트 편집기 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 animation-8 | /management?review=animation-8 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool | 스프라이트 시트 편집기 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 animation-11 | /management?review=animation-11 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.ash-fox.attack | 스프라이트 시트 편집기 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 animation-12 | /management?review=animation-12 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.beast.attack | 스프라이트 시트 편집기 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 animation-13 | /management?review=animation-13 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.crystal-bat.attack | 스프라이트 시트 편집기 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 animation-14 | /management?review=animation-14 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.crystal-lizard.attack | 스프라이트 시트 편집기 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 animation-15 | /management?review=animation-15 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.ember-hedgehog.attack | 스프라이트 시트 편집기 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 animation-16 | /management?review=animation-16 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.field-rabbit.attack | 스프라이트 시트 편집기 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 animation-17 | /management?review=animation-17 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.giant.attack | 스프라이트 시트 편집기 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 animation-18 | /management?review=animation-18 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.lantern-moth.attack | 스프라이트 시트 편집기 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 animation-19 | /management?review=animation-19 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.mist-frog.attack | 스프라이트 시트 편집기 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 animation-20 | /management?review=animation-20 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.moss-turtle.attack | 스프라이트 시트 편집기 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 animation-21 | /management?review=animation-21 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.reed-crawler.attack | 스프라이트 시트 편집기 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 animation-22 | /management?review=animation-22 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.ridge-boar.attack | 스프라이트 시트 편집기 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 animation-23 | /management?review=animation-23 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.sand-scorpion.attack | 스프라이트 시트 편집기 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 animation-24 | /management?review=animation-24 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.slime.attack | 스프라이트 시트 편집기 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 animation-25 | /management?review=animation-25 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.stone-crab.attack | 스프라이트 시트 편집기 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 animation-26 | /management?review=animation-26 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.ash-fox.idle | 스프라이트 시트 편집기 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 animation-27 | /management?review=animation-27 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.beast.idle | 스프라이트 시트 편집기 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 animation-28 | /management?review=animation-28 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.crystal-bat.idle | 스프라이트 시트 편집기 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 animation-29 | /management?review=animation-29 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.crystal-lizard.idle | 스프라이트 시트 편집기 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 animation-30 | /management?review=animation-30 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.ember-hedgehog.idle | 스프라이트 시트 편집기 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 animation-31 | /management?review=animation-31 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.field-rabbit.idle | 스프라이트 시트 편집기 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 animation-32 | /management?review=animation-32 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.giant.idle | 스프라이트 시트 편집기 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 animation-33 | /management?review=animation-33 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.lantern-moth.idle | 스프라이트 시트 편집기 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 animation-34 | /management?review=animation-34 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.mist-frog.idle | 스프라이트 시트 편집기 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 animation-35 | /management?review=animation-35 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.moss-turtle.idle | 스프라이트 시트 편집기 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 animation-36 | /management?review=animation-36 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.reed-crawler.idle | 스프라이트 시트 편집기 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 animation-37 | /management?review=animation-37 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.ridge-boar.idle | 스프라이트 시트 편집기 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 animation-38 | /management?review=animation-38 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.sand-scorpion.idle | 스프라이트 시트 편집기 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 animation-39 | /management?review=animation-39 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.slime.idle | 스프라이트 시트 편집기 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 animation-40 | /management?review=animation-40 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.stone-crab.idle | 스프라이트 시트 편집기 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 animation-41 | /management?review=animation-41 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Ascenery.waypoint.guide | 스프라이트 시트 편집기 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 map-review-iseulon | /management?review=map-review-iseulon | /management/assistant/town-map/?map=iseulon&townPage=1&mapKind=town | 도시맵 검수 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 map-review-reedhaven | /management?review=map-review-reedhaven | /management/assistant/town-map/?map=reedhaven&townPage=1&mapKind=town | 도시맵 검수 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 map-review-stonewarm | /management?review=map-review-stonewarm | /management/assistant/town-map/?map=stonewarm&townPage=1&mapKind=town | 도시맵 검수 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 map-review-grainstead | /management?review=map-review-grainstead | /management/assistant/town-map/?map=grainstead&townPage=1&mapKind=town | 도시맵 검수 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 map-review-saltford | /management?review=map-review-saltford | /management/assistant/town-map/?map=saltford&townPage=1&mapKind=town | 도시맵 검수 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 map-review-grove | /management?review=map-review-grove | /management/assistant/field-map/?map=grove&townPage=1&mapKind=field | 야외필드 검수 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 map-review-meadow | /management?review=map-review-meadow | /management/assistant/field-map/?map=meadow&townPage=1&mapKind=field | 야외필드 검수 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 map-review-ash-edge | /management?review=map-review-ash-edge | /management/assistant/field-map/?map=ash-edge&townPage=1&mapKind=field | 야외필드 검수 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 map-review-dry-creek | /management?review=map-review-dry-creek | /management/assistant/field-map/?map=dry-creek&townPage=1&mapKind=field | 야외필드 검수 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 map-review-mist-lake | /management?review=map-review-mist-lake | /management/assistant/field-map/?map=mist-lake&townPage=1&mapKind=field | 야외필드 검수 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 map-review-salt-flat | /management?review=map-review-salt-flat | /management/assistant/field-map/?map=salt-flat&townPage=1&mapKind=field | 야외필드 검수 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 map-review-boar-ridge | /management?review=map-review-boar-ridge | /management/assistant/field-map/?map=boar-ridge&townPage=1&mapKind=field | 야외필드 검수 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 map-review-brine-bank | /management?review=map-review-brine-bank | /management/assistant/field-map/?map=brine-bank&townPage=1&mapKind=field | 야외필드 검수 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 map-review-mill-ridge | /management?review=map-review-mill-ridge | /management/assistant/field-map/?map=mill-ridge&townPage=1&mapKind=field | 야외필드 검수 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 map-review-root-trail | /management?review=map-review-root-trail | /management/assistant/field-map/?map=root-trail&townPage=1&mapKind=field | 야외필드 검수 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 map-review-wind-hills | /management?review=map-review-wind-hills | /management/assistant/field-map/?map=wind-hills&townPage=1&mapKind=field | 야외필드 검수 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 map-review-cinder-path | /management?review=map-review-cinder-path | /management/assistant/field-map/?map=cinder-path&townPage=1&mapKind=field | 야외필드 검수 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 map-review-clover-bank | /management?review=map-review-clover-bank | /management/assistant/field-map/?map=clover-bank&townPage=1&mapKind=field | 야외필드 검수 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 map-review-crystal-cut | /management?review=map-review-crystal-cut | /management/assistant/field-map/?map=crystal-cut&townPage=1&mapKind=field | 야외필드 검수 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 map-review-old-orchard | /management?review=map-review-old-orchard | /management/assistant/field-map/?map=old-orchard&townPage=1&mapKind=field | 야외필드 검수 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 map-review-lantern-wood | /management?review=map-review-lantern-wood | /management/assistant/field-map/?map=lantern-wood&townPage=1&mapKind=field | 야외필드 검수 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 map-review-pebble-shore | /management?review=map-review-pebble-shore | /management/assistant/field-map/?map=pebble-shore&townPage=1&mapKind=field | 야외필드 검수 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 map-review-silver-marsh | /management?review=map-review-silver-marsh | /management/assistant/field-map/?map=silver-marsh&townPage=1&mapKind=field | 야외필드 검수 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 map-review-windrow-road | /management?review=map-review-windrow-road | /management/assistant/field-map/?map=windrow-road&townPage=1&mapKind=field | 야외필드 검수 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 map-review-broken-quarry | /management?review=map-review-broken-quarry | /management/assistant/field-map/?map=broken-quarry&townPage=1&mapKind=field | 야외필드 검수 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 map-review-dawn-overlook | /management?review=map-review-dawn-overlook | /management/assistant/field-map/?map=dawn-overlook&townPage=1&mapKind=field | 야외필드 검수 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 map-review-granary-flats | /management?review=map-review-granary-flats | /management/assistant/field-map/?map=granary-flats&townPage=1&mapKind=field | 야외필드 검수 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 map-review-moss-clearing | /management?review=map-review-moss-clearing | /management/assistant/field-map/?map=moss-clearing&townPage=1&mapKind=field | 야외필드 검수 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 map-review-reed-crossing | /management?review=map-review-reed-crossing | /management/assistant/field-map/?map=reed-crossing&townPage=1&mapKind=field | 야외필드 검수 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 map-review-old-boundary-gate | /management?review=map-review-old-boundary-gate | /management/assistant/field-map/?map=old-boundary-gate&townPage=1&mapKind=field | 야외필드 검수 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 sprite-sheet-editor | /management?review=sprite-sheet-editor | /management/frame/sprite-sheet-editor/ | 스프라이트 시트 편집기 | 24px / 0px / A | 24px / 0px / A | — / — |
| 게시 ui-760627ceb5b9b0b3-design-system | /management?review=ui-760627ceb5b9b0b3-design-system | /management/frame/hermes-agent/ | 헤르메스와 대화 | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON | — / — |
| 게시 ui-760627ceb5b9b0b3-battlefield-layout | /management?review=ui-760627ceb5b9b0b3-battlefield-layout | /management/frame/hermes-agent/ | 헤르메스와 대화 | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON | — / — |
| 게시 writer-agent | /management?review=writer-agent | /management/frame/writer-agent/ | 헤르메스 문서 작업 | 18px / 0px / BUTTON | 18px / 0px / BUTTON | 확인 / 확인 |
| 게시 expression-generator | /management?review=expression-generator | /management/assistant/qwen-archive/?service=expression | Qwen 이미지 생성 이력 | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY | 확인 / 확인 |
| 메뉴 agent-hub, 카탈로그 agent-hub, React | /management/frame/agent-hub/ | /management/frame/agent-hub/ | Agent Hub 협업 메시지 | 18px / 638px / A | 18px / 1089px / A | — / — |
| 메뉴 sfx-dasheng-audiogen, 카탈로그 sfx-dasheng-audiogen, React | /management/frame/sfx-dasheng-audiogen/ | /management/frame/sfx-dasheng-audiogen/ | Dasheng 효과음 생성 | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY | 확인 / 확인 |
| 메뉴 dwpose-generator, 카탈로그 dwpose-generator, React | /management/frame/dwpose-generator/ | /management/frame/dwpose-generator/ | DWPose 이미지 추출 | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY | 확인 / 확인 |
| 메뉴 music-heartmula, 카탈로그 music-heartmula, React | /management/frame/music-heartmula/ | /management/frame/music-heartmula/ | HeartMuLa 음악 생성 | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY | 확인 / 확인 |
| 메뉴 kimodo-generator, 카탈로그 kimodo-generator, React | /management/frame/kimodo-generator/ | /management/frame/kimodo-generator/ | Kimodo 모션 생성기 | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY | 확인 / 확인 |
| 메뉴 minimax-h3-i2v-generator, 카탈로그 minimax-h3-i2v-generator, React | /management/frame/minimax-h3-i2v-generator/ | /management/frame/minimax-h3-i2v-generator/ | MiniMax H3 FL2VA 영상 생성 · 첫 프레임 모드 | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY | 확인 / 확인 |
| 메뉴 minimax-h3-ref2va-generator, 카탈로그 minimax-h3-ref2va-generator, React | /management/frame/minimax-h3-ref2va-generator/ | /management/frame/minimax-h3-ref2va-generator/ | MiniMax H3 영상 편집 | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY | 확인 / 확인 |
| 메뉴 minimax-h3-building-generator, 카탈로그 minimax-h3-building-generator, React | /management/frame/minimax-h3-building-generator/ | /management/frame/minimax-h3-building-generator/ | MiniMax H3 건물 이미지 생성 | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY | 확인 / 확인 |
| 메뉴 minimax-h3-mannequin-generator, 카탈로그 minimax-h3-mannequin-generator, React | /management/frame/minimax-h3-mannequin-generator/ | /management/frame/minimax-h3-mannequin-generator/ | MiniMax H3 마네킨 이미지 생성 | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY | 확인 / 확인 |
| 메뉴 minimax-h3-billboard-generator, 카탈로그 minimax-h3-billboard-generator, 생성기 minimax-h3-billboard-generator | /management/frame/minimax-h3-billboard-generator/ | /management/frame/minimax-h3-billboard-generator/ | MiniMax H3 빌보드 가이드 생성 | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY | 확인 / 확인 |
| 메뉴 minimax-h3-prop-generator, 카탈로그 minimax-h3-prop-generator, 생성기 minimax-h3-prop-generator | /management/frame/minimax-h3-prop-generator/ | /management/frame/minimax-h3-prop-generator/ | MiniMax H3 소품 생성 | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY | 확인 / 확인 |
| 메뉴 minimax-h3-vegetation-generator, 카탈로그 minimax-h3-vegetation-generator, 생성기 minimax-h3-vegetation-generator | /management/frame/minimax-h3-vegetation-generator/ | /management/frame/minimax-h3-vegetation-generator/ | MiniMax H3 식생 생성 | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY | 확인 / 확인 |
| 메뉴 minimax-h3-seamless-generator, 카탈로그 minimax-h3-seamless-generator, 생성기 minimax-h3-seamless-generator | /management/frame/minimax-h3-seamless-generator/ | /management/frame/minimax-h3-seamless-generator/ | MiniMax H3 심리스 타일 생성 | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY | 확인 / 확인 |
| 메뉴 minimax-h3-image-generator, 카탈로그 minimax-h3-image-generator, React | /management/frame/minimax-h3-image-generator/ | /management/frame/minimax-h3-image-generator/ | MiniMax H3 이미지 생성 | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY | 확인 / 확인 |
| 메뉴 minimax-h3-character-generator, 카탈로그 minimax-h3-character-generator, 생성기 minimax-h3-character-generator | /management/frame/minimax-h3-character-generator/ | /management/frame/minimax-h3-character-generator/ | MiniMax H3 캐릭터 생성 | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY | 확인 / 확인 |
| 메뉴 minimax-h3-expression-generator, 카탈로그 minimax-h3-expression-generator, 생성기 minimax-h3-expression-generator | /management/frame/minimax-h3-expression-generator/ | /management/frame/minimax-h3-expression-generator/ | MiniMax H3 표정 생성 | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY | 확인 / 확인 |
| 메뉴 wan22-animate2-generator, 카탈로그 wan22-animate2-generator, React | /management/frame/wan22-animate2-generator/ | /management/frame/wan22-animate2-generator/ | Wan Animate-2 캐릭터 동작 전사 | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY | 확인 / 확인 |
| 메뉴 wan22-fun-control-generator, 카탈로그 wan22-fun-control-generator, React | /management/frame/wan22-fun-control-generator/ | /management/frame/wan22-fun-control-generator/ | Wan Fun Control 영상 생성 | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY | 확인 / 확인 |
| 메뉴 wan22-i2v-generator, 카탈로그 wan22-i2v-generator, React | /management/frame/wan22-i2v-generator/ | /management/frame/wan22-i2v-generator/ | Wan 2.2 I2V 영상 생성 | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY | 확인 / 확인 |
| 메뉴 wan22-vace-generator, 카탈로그 wan22-vace-generator, React | /management/frame/wan22-vace-generator/ | /management/frame/wan22-vace-generator/ | Wan VACE 영상 생성 | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY | 확인 / 확인 |
| 메뉴 building-editor, 카탈로그 building-editor, React | /management/frame/building-editor/ | /management/frame/building-editor/ | 건물 에셋 관리 | 24px / 0px / A | 24px / 0px / A | — / — |
| 메뉴 asset-editor, 카탈로그 asset-editor, React | /management/frame/asset-editor/ | /management/frame/asset-editor/ | 공용 빌보드 에셋 | 24px / 0px / A | 24px / 0px / A | — / — |
| 메뉴 ui-760627ceb5b9b0b3-design-system, 카탈로그 ui-760627ceb5b9b0b3-design-system | /ui-760627ceb5b9b0b3/review/design-system.html | /management/frame/hermes-agent/ | 헤르메스와 대화 | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON | — / — |
| 메뉴 map-review-iseulon, 카탈로그 map-review-iseulon | /management/frame/map-review/?map=iseulon&townPage=1 | /management/assistant/town-map/?map=iseulon&townPage=1&mapKind=town | 도시맵 검수 | 24px / 0px / A | 24px / 0px / A | — / — |
| 메뉴 model-management, 카탈로그 model-management, React | /management/frame/model-management/ | /management/frame/model-management/ | 모델 상태와 파일 | 18px / 0px / A | 18px / 0px / A | — / — |
| 메뉴 effect-editor, 카탈로그 effect-editor, React | /management/frame/effect-editor/ | /management/frame/effect-editor/ | 이펙트 좌표 검수 | 24px / 0px / A | 24px / 0px / A | — / — |
| 메뉴 sprite-sheet-editor, 카탈로그 sprite-sheet-editor, React | /management/frame/sprite-sheet-editor/ | /management/frame/sprite-sheet-editor/ | 스프라이트 시트 편집기 | 24px / 0px / A | 24px / 0px / A | — / — |
| 메뉴 world-map, 카탈로그 world-map, React | /management/frame/world-map/ | /management/frame/world-map/ | 월드맵 검수 | 18px / 0px / A | 18px / 0px / A | — / — |
| 메뉴 ui-760627ceb5b9b0b3-battlefield-layout, 카탈로그 ui-760627ceb5b9b0b3-battlefield-layout | /ui-760627ceb5b9b0b3/review/battlefield-preview.html | /management/frame/hermes-agent/ | 헤르메스와 대화 | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON | — / — |
| 메뉴 prompt-translation, 카탈로그 prompt-translation, React | /management/frame/prompt-translation/ | /management/frame/prompt-translation/ | 프롬프트 번역 | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY | 확인 / 확인 |
| 메뉴 writer-agent, 카탈로그 writer-agent, React | /management/frame/writer-agent/ | /management/frame/writer-agent/ | 헤르메스 문서 작업 | 18px / 0px / BUTTON | 18px / 0px / BUTTON | 확인 / 확인 |
| 카탈로그 hermes-agent, 운영 대화 | /management/frame/hermes-agent/ | /management/frame/hermes-agent/ | 헤르메스와 대화 | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON | — / — |
| React | /management/frame/kimodo-history/ | /management/frame/kimodo-history/ | Kimodo 생성이력 | 18px / 0px / BODY | 18px / 0px / BODY | 확인 / 확인 |
| React | /management/assistant/qwen-archive/ | /management/assistant/qwen-archive/ | Qwen 이미지 생성 이력 | 24px / 0px / A | 24px / 0px / A | — / — |
| React | /management/assistant/kimodo/ | /management/assistant/kimodo/ | Kimodo 모션 생성기 | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY | 확인 / 확인 |
| React | /management/assistant/sprite-sheets/ | /management/assistant/sprite-sheets/ | 스프라이트 시트 편집기 | 24px / 0px / A | 24px / 0px / A | — / — |
| React | /management/assistant/effects/ | /management/assistant/effects/ | 이펙트 좌표 검수 | 24px / 0px / A | 24px / 0px / A | — / — |
| React | /management/assistant/billboards/ | /management/assistant/billboards/ | 공용 빌보드 에셋 | 24px / 0px / A | 24px / 0px / A | — / — |
| React | /management/assistant/buildings/ | /management/assistant/buildings/ | 건물 에셋 관리 | 24px / 0px / A | 24px / 0px / A | — / — |
| React | /management/assistant/field-map/ | /management/assistant/field-map/?mapKind=field | 야외필드 검수 | 24px / 0px / A | 24px / 0px / A | — / — |
| React | /management/assistant/town-map/ | /management/assistant/town-map/?mapKind=town | 도시맵 검수 | 24px / 0px / A | 24px / 0px / A | — / — |
| React | /management/assistant/battlefield/ | /management/assistant/battlefield/ | 전투필드 검수 | 24px / 0px / A | 24px / 0px / A | — / — |
| React | /management/frame/wan22-fun-control-history/ | /management/frame/wan22-fun-control-history/ | Fun Control 생성이력 | 18px / 0px / BODY | 18px / 0px / BODY | 확인 / 확인 |
| React | /management/assistant/fun-control/ | /management/assistant/fun-control/ | Wan Fun Control 영상 생성 | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY | 확인 / 확인 |
| React | /management/frame/wan22-vace-history/ | /management/frame/wan22-vace-history/ | VACE 생성이력 | 18px / 0px / A | 18px / 0px / A | 확인 / 확인 |
| React | /management/frame/wan-video-history/ | /management/frame/wan-video-history/ | Wan 2.2 I2V 생성이력 | 18px / 0px / BODY | 18px / 0px / BODY | 확인 / 확인 |
| React | /management/frame/wan22-i2v-history/ | /management/frame/wan22-i2v-history/ | Wan 2.2 I2V 생성이력 | 18px / 0px / BODY | 18px / 0px / BODY | 확인 / 확인 |
| React | /management/frame/minimax-h3-video-history/ | /management/frame/minimax-h3-video-history/ | MiniMax 영상 생성이력 | 18px / 0px / BODY | 18px / 0px / BODY | 확인 / 확인 |
| React | /management/frame/minimax-h3-image-history/ | /management/frame/minimax-h3-image-history/ | MiniMax H3 이미지 생성이력 | 18px / 0px / BODY | 18px / 0px / BODY | 확인 / 확인 |
| React | /management/frame/wan21-t2v-generator/ | /management/frame/wan21-t2v-generator/ | Wan 2.1 T2V 실험 종료 | 18px / 0px / BODY | 18px / 0px / BODY | 확인 / 확인 |
| React | /management/frame/wan21-i2v-generator/ | /management/frame/wan21-i2v-generator/ | Wan 2.1 I2V 실험 종료 | 18px / 0px / A | 18px / 0px / A | 확인 / 확인 |
| React | /management/assistant/vace/ | /management/assistant/vace/ | Wan VACE 영상 생성 | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY | 확인 / 확인 |
| React | /management/frame/wan22-animate2-history/ | /management/frame/wan22-animate2-history/ | Animate-2 생성이력 | 18px / 0px / BODY | 18px / 0px / BODY | 확인 / 확인 |
| React | /management/frame/hermes-agent/documents/ | /management/frame/hermes-agent/documents/ | 헤르메스 문서 작업 | 18px / 0px / BUTTON | 18px / 0px / BUTTON | 확인 / 확인 |
| React | /management/frame/flux-image-history/ | /management/frame/flux-image-history/ | FLUX 이미지 생성이력 | 18px / 0px / BODY | 18px / 0px / BODY | 확인 / 확인 |
| React | /management/frame/audio-history/ | /management/frame/audio-history/ | 오디오 생성이력 | 18px / 0px / BODY | 18px / 0px / BODY | 확인 / 확인 |
| React | /management/assistant/heartmula/ | /management/assistant/heartmula/ | HeartMuLa 음악 생성 | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY | 확인 / 확인 |
| React | /management/assistant/sound-effect/ | /management/assistant/sound-effect/ | Dasheng 효과음 생성 | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY | 확인 / 확인 |
| React | /management/assistant/dwpose/ | /management/assistant/dwpose/ | DWPose 이미지 추출 | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY | 확인 / 확인 |
| React | /management/frame/dwpose-history/ | /management/frame/dwpose-history/ | DWPose 생성이력 | 18px / 0px / BODY | 18px / 0px / BODY | 확인 / 확인 |
| React | /management/assistant/models/ | /management/assistant/models/ | 모델 상태와 파일 | 18px / 0px / A | 18px / 0px / A | — / — |
| React | /management/assistant/translation/ | /management/assistant/translation/ | 프롬프트 번역 | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY | 확인 / 확인 |
| 운영 대화 | /management/assistant/ | /management/assistant/ | 헤르메스와 대화 | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON | — / — |
| 운영 대화 | /management/ | /management/frame/hermes-agent/ | 헤르메스와 대화 | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON | — / — |
| 서비스별 이력 | /management/frame/flux-image-history/?service=flux-image | /management/frame/flux-image-history/?service=flux-image | FLUX 이미지 생성이력 | 18px / 0px / BODY | 18px / 0px / BODY | 확인 / 확인 |
| 서비스별 이력 | /management/frame/flux-image-history/?service=flux-character | /management/frame/flux-image-history/?service=flux-character | FLUX 이미지 생성이력 | 18px / 0px / BODY | 18px / 0px / SELECT | 확인 / 확인 |
| 서비스별 이력 | /management/frame/flux-image-history/?service=flux-mannequin | /management/frame/flux-image-history/?service=flux-mannequin | FLUX 이미지 생성이력 | 18px / 0px / SELECT | 18px / 0px / BODY | 확인 / 확인 |
| 서비스별 이력 | /management/frame/flux-image-history/?service=flux-billboard | /management/frame/flux-image-history/?service=flux-billboard | FLUX 이미지 생성이력 | 18px / 0px / BODY | 18px / 0px / BODY | 확인 / 확인 |
| 서비스별 이력 | /management/frame/flux-image-history/?service=flux-prop | /management/frame/flux-image-history/?service=flux-prop | FLUX 이미지 생성이력 | 18px / 0px / BODY | 18px / 0px / BODY | 확인 / 확인 |
| 서비스별 이력 | /management/frame/flux-image-history/?service=flux-vegetation | /management/frame/flux-image-history/?service=flux-vegetation | FLUX 이미지 생성이력 | 18px / 0px / BODY | 18px / 0px / BODY | 확인 / 확인 |
| 서비스별 이력 | /management/frame/flux-image-history/?service=flux-building | /management/frame/flux-image-history/?service=flux-building | FLUX 이미지 생성이력 | 18px / 0px / BODY | 18px / 0px / BODY | 확인 / 확인 |
| 서비스별 이력 | /management/frame/flux-image-history/?service=flux-seamless | /management/frame/flux-image-history/?service=flux-seamless | FLUX 이미지 생성이력 | 18px / 0px / BODY | 18px / 0px / SELECT | 확인 / 확인 |
| 서비스별 이력 | /management/frame/flux-image-history/?service=flux-expression | /management/frame/flux-image-history/?service=flux-expression | FLUX 이미지 생성이력 | 18px / 0px / SELECT | 18px / 0px / BODY | 확인 / 확인 |
| 서비스별 이력 | /management/frame/minimax-h3-image-history/?form=building | /management/frame/minimax-h3-image-history/?form=building | MiniMax H3 이미지 생성이력 | 18px / 0px / BODY | 18px / 0px / BODY | 확인 / 확인 |
| 서비스별 이력 | /management/frame/minimax-h3-image-history/?form=mannequin | /management/frame/minimax-h3-image-history/?form=mannequin | MiniMax H3 이미지 생성이력 | 18px / 0px / BODY | 18px / 0px / BODY | 확인 / 확인 |
| 서비스별 이력 | /management/frame/minimax-h3-image-history/?form=character | /management/frame/minimax-h3-image-history/?form=character | MiniMax H3 캐릭터 생성이력 | 18px / 0px / BODY | 18px / 0px / BODY | 확인 / 확인 |
| 서비스별 이력 | /management/frame/minimax-h3-image-history/?form=expression | /management/frame/minimax-h3-image-history/?form=expression | MiniMax H3 표정 생성이력 | 18px / 0px / BODY | 18px / 0px / BODY | 확인 / 확인 |
| 서비스별 이력 | /management/frame/minimax-h3-image-history/?form=prop | /management/frame/minimax-h3-image-history/?form=prop | MiniMax H3 소품 생성이력 | 18px / 0px / BODY | 18px / 0px / A | 확인 / 확인 |
| 서비스별 이력 | /management/frame/minimax-h3-image-history/?form=vegetation | /management/frame/minimax-h3-image-history/?form=vegetation | MiniMax H3 식생 생성이력 | 18px / 0px / A | 18px / 0px / BODY | 확인 / 확인 |
| 서비스별 이력 | /management/frame/minimax-h3-image-history/?form=billboard | /management/frame/minimax-h3-image-history/?form=billboard | MiniMax H3 빌보드 가이드 생성이력 | 18px / 0px / BODY | 18px / 0px / BODY | 확인 / 확인 |
| 서비스별 이력 | /management/frame/minimax-h3-image-history/?form=seamless | /management/frame/minimax-h3-image-history/?form=seamless | MiniMax H3 심리스 타일 생성이력 | 18px / 0px / BODY | 18px / 0px / BODY | 확인 / 확인 |
| 서비스별 이력 | /management/frame/minimax-h3-video-history/?service=minimax-h3-i2v | /management/frame/minimax-h3-video-history/?service=minimax-h3-i2v | MiniMax 영상 생성이력 | 18px / 0px / BODY | 18px / 0px / BODY | 확인 / 확인 |
| 서비스별 이력 | /management/frame/minimax-h3-video-history/?service=minimax-h3-ref2va | /management/frame/minimax-h3-video-history/?service=minimax-h3-ref2va | MiniMax 영상 생성이력 | 18px / 0px / BODY | 18px / 0px / BODY | 확인 / 확인 |
| 서비스별 이력 | /management/frame/audio-history/?service=sfx-dasheng-audiogen | /management/frame/audio-history/?service=sfx-dasheng-audiogen | 오디오 생성이력 | 18px / 0px / BODY | 18px / 0px / A | 확인 / 확인 |
| 서비스별 이력 | /management/frame/audio-history/?service=music-heartmula | /management/frame/audio-history/?service=music-heartmula | 오디오 생성이력 | 18px / 0px / A | 18px / 0px / BODY | 확인 / 확인 |
| 전체 작업 일정 | /management/assistant/?panel=jobs | /management/assistant/?panel=jobs | 헤르메스와 대화 | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON | — / — |
| 서비스별 이력 | /management/frame/wan-video-history/?service=wan22-i2v | /management/frame/wan-video-history/?service=wan22-i2v | Wan 2.2 I2V 생성이력 | 18px / 0px / BODY | 18px / 0px / BODY | 확인 / 확인 |
| 서비스별 이력 | /management/frame/wan-video-history/?service=wan22-vace | /management/frame/wan-video-history/?service=wan22-vace | VACE 생성이력 | 18px / 0px / BODY | 18px / 0px / BODY | 확인 / 확인 |
| 서비스별 이력 | /management/frame/wan-video-history/?service=wan22-fun-control | /management/frame/wan-video-history/?service=wan22-fun-control | Fun Control 생성이력 | 18px / 0px / BODY | 18px / 0px / A | 확인 / 확인 |
| 서비스별 이력 | /management/frame/wan-video-history/?service=wan22-animate2 | /management/frame/wan-video-history/?service=wan22-animate2 | Animate-2 생성이력 | 18px / 0px / BODY | 18px / 0px / BODY | 확인 / 확인 |

## 대화 패널

기존 대화에서 생성 폼과 탐색 대상을 각각 선택했다. 아래 너비는 패널 자체의 가로 넘침이다. Tab은 패널 첫 조작에 초점을 둔 뒤 다음 조작이 패널 안에 있는지 확인했다.

| 진입 항목 | 패널 제목 또는 구역 | 기본 배율 | 200% |
|---|---|---|---|
| sfx-dasheng-audiogen/generator-form | Dasheng 효과음 생성 · 다운로드 진행 상황 · 효과음 생성 입력 | 18px / 0px / 패널 안 | 18px / 0px / 패널 안 |
| dwpose-generator/generator-form | DWPose 이미지 추출 · 생성 입력과 이력 | 18px / 0px / 패널 안 | 18px / 0px / 패널 안 |
| music-heartmula/generator-form | HeartMuLa 음악 생성 · 다운로드 진행 상황 · 음악 예제 | 18px / 0px / 패널 안 | 18px / 0px / 패널 안 |
| kimodo-generator/generator-form | Kimodo 모션 생성기 · 다운로드 진행 상황 · 모션 생성 | 18px / 0px / 패널 안 | 18px / 0px / 패널 안 |
| minimax-h3-i2v-generator/generator-form | MiniMax H3 FL2VA 영상 생성 · 첫 프레임 모드 · 생성 입력 · 참조 입력 | 18px / 0px / 패널 안 | 18px / 0px / 패널 안 |
| minimax-h3-ref2va-generator/generator-form | MiniMax H3 영상 편집 · 영상 편집 입력 · 편집 프롬프트 | 18px / 0px / 패널 안 | 18px / 0px / 패널 안 |
| minimax-h3-building-generator/generator-form | MiniMax H3 건물 이미지 생성 · 생성 입력 · 건물 배치 가이드 | 18px / 0px / 패널 안 | 18px / 0px / 패널 안 |
| minimax-h3-mannequin-generator/generator-form | MiniMax H3 마네킨 이미지 생성 · 생성 입력 · 관절 신체 프롬프트 구성 | 18px / 0px / 패널 안 | 18px / 0px / 패널 안 |
| minimax-h3-billboard-generator/generator-form | MiniMax H3 빌보드 가이드 생성 · 생성 입력 | 18px / 0px / 패널 안 | 18px / 0px / 패널 안 |
| minimax-h3-prop-generator/generator-form | MiniMax H3 소품 생성 · 생성 입력 | 18px / 0px / 패널 안 | 18px / 0px / 패널 안 |
| minimax-h3-vegetation-generator/generator-form | MiniMax H3 식생 생성 · 생성 입력 | 18px / 0px / 패널 안 | 18px / 0px / 패널 안 |
| minimax-h3-seamless-generator/generator-form | MiniMax H3 심리스 타일 생성 · 생성 입력 | 18px / 0px / 패널 안 | 18px / 0px / 패널 안 |
| minimax-h3-image-generator/generator-form | MiniMax H3 이미지 생성 · 생성 입력 | 18px / 0px / 패널 안 | 18px / 0px / 패널 안 |
| minimax-h3-character-generator/generator-form | MiniMax H3 캐릭터 생성 · 생성 입력 | 18px / 0px / 패널 안 | 18px / 0px / 패널 안 |
| minimax-h3-expression-generator/generator-form | MiniMax H3 표정 생성 · 생성 입력 | 18px / 0px / 패널 안 | 18px / 0px / 패널 안 |
| wan22-animate2-generator/generator-form | Wan Animate-2 캐릭터 동작 전사 · 다운로드 진행 상황 · 선택 LoRA | 18px / 0px / 패널 안 | 18px / 0px / 패널 안 |
| wan22-fun-control-generator/video-form | Wan Fun Control 영상 생성 · 생성 입력 · 원본 작업 | 18px / 0px / 패널 안 | 18px / 0px / 패널 안 |
| wan22-i2v-generator/generator-form | Wan 2.2 I2V 영상 생성 · 생성 입력 | 18px / 0px / 패널 안 | 18px / 0px / 패널 안 |
| wan22-vace-generator/generator-form | Wan VACE 영상 생성 · 다운로드 진행 상황 · 생성 입력 | 18px / 0px / 패널 안 | 18px / 0px / 패널 안 |
| prompt-translation/generator-form | 프롬프트 번역 · 번역 입력과 이력 | 18px / 0px / 패널 안 | 18px / 0px / 패널 안 |
| writer-agent/generator-form | 헤르메스 문서 작업 · 세계관 규칙 관계 검토 · 다운로드 진행 상황 | 18px / 0px / 패널 안 | 18px / 0px / 패널 안 |
| tools | 도구 탐색 | 16px / 0px / 패널 안 | 16px / 0px / 패널 안 |
| capabilities | 관리 기능 | 18.72px / 0px / 패널 안 | 18.72px / 0px / 패널 안 |
| expressions | 도구 탐색 | 16px / 0px / 패널 안 | 16px / 0px / 패널 안 |
| billboards | 공용 빌보드 에셋 · 신규 빌보드 등록 검토 · 검색 결과 | 24px / 0px / 패널 안 | 24px / 0px / 패널 안 |
| keyframes | 등록 키프레임 | 18.72px / 0px / 패널 안 | 18.72px / 0px / 패널 안 |
| history | DWPose 이미지 추출 · dwpose 이력과 작업 | 16px / 0px / 패널 안 | 16px / 0px / 패널 안 |
| anchors | 과거 앵커 검수 이력 | 16px / 0px / 패널 안 | 16px / 0px / 패널 안 |
| services | 등록 서비스 | 18.72px / 0px / 패널 안 | 18.72px / 0px / 패널 안 |
| content | 맵 DB 접수 조회 입력 | 13.12px / 0px / 패널 안 | 13.12px / 0px / 패널 안 |
| GPU 현황 | GPU 현황 | 16px / 0px / 패널 안 | 16px / 0px / 패널 안 |
| 작업 일정 | 작업 일정 | 16px / 0px / 패널 안 | 16px / 0px / 패널 안 |

## 상세 확인과 개선 후보

디자인 시스템과 전투 레이아웃의 현재 게시 메뉴 및 직접 HTML 주소는 헤르메스 운영 대화로 이동했다. 최종 HTTP 상태는 200이지만 두 목적 문서를 표시하지 않았다. 메뉴 연결을 우선 복구하고 각 문서를 다시 열어야 한다.

Agent Hub의 전체 문서가 기본 배율에서 638px, 200%에서 1089px를 초과했다. 오른쪽 경계를 벗어난 요소에 label, input, textarea, button이 있었다. 이펙트·건물 편집기 페이지 제목은 24px로, 공통 페이지 제목 기준 18px보다 컸다. 같은 편집기의 하위 제목도 페이지 제목과 크기가 비슷했다. 세 대표 화면의 헤르메스 이동 링크는 계산된 색상이 rgb(158, 158, 255)였다.

기존 Antigravity UI 검수 세션에서 200% 초기 화면과 조회 완료 화면을 나누어 검토했다. 이펙트 편집기에서 반딧불 무리 8프레임을 불러왔고, 건물 편집기는 39종을 표시했다. 월드맵은 맵 30개와 연결 32개를 조회했다. 확대 상태의 첫 화면 대부분을 월드맵 컨트롤과 안내가 차지해 노드가 바로 보이지 않았다. 세 대표 화면에서 조회 완료 뒤 문서 가로 넘침은 0px였다.

가로 넘침은 문서 또는 패널 바깥으로 발생한 양이다. 표나 지도의 내부 스크롤, 자식 컨트롤의 잘림, 런타임 오류 복구는 별도 확인이 필요하다. 저장·삭제·렌더링 접수 상태는 기존 데이터와 읽기 전용 조작만으로 실측한 범위에서 구분한다.

## 읽기 전용 조작과 상태

조작 높이는 해당 방문 시 보이는 버튼·선택란의 계산된 CSS 높이로 측정했다. 44px 미만 수치는 역할별 예외를 확인할 후보 수다. 재조회는 읽기 전용 조회 버튼을 키보드로 실행한 경우에만 기록했다. 오류 복귀는 잘못된 작업 ID를 포함한 이력 주소와 정상 주소를 차례로 열어 확인했다.

| 진입 주소 | 44px 미만 조작 수(기본/200%) | 읽기 전용 재조회(기본/200%) | 잘못된 ID 안내와 정상 주소 복귀(기본/200%) |
|---|---|---|---|
| /management?review=animation-1 | 0 / 0 | — / — | — |
| /management?review=animation-8 | 0 / 0 | — / — | — |
| /management?review=animation-11 | 0 / 0 | — / — | — |
| /management?review=animation-12 | 0 / 0 | — / — | — |
| /management?review=animation-13 | 0 / 0 | — / — | — |
| /management?review=animation-14 | 0 / 0 | — / — | — |
| /management?review=animation-15 | 0 / 0 | — / — | — |
| /management?review=animation-16 | 0 / 0 | — / — | — |
| /management?review=animation-17 | 0 / 0 | — / — | — |
| /management?review=animation-18 | 0 / 0 | — / — | — |
| /management?review=animation-19 | 0 / 0 | — / — | — |
| /management?review=animation-20 | 0 / 0 | — / — | — |
| /management?review=animation-21 | 0 / 0 | — / — | — |
| /management?review=animation-22 | 0 / 0 | — / — | — |
| /management?review=animation-23 | 0 / 0 | — / — | — |
| /management?review=animation-24 | 0 / 0 | — / — | — |
| /management?review=animation-25 | 0 / 0 | — / — | — |
| /management?review=animation-26 | 0 / 0 | — / — | — |
| /management?review=animation-27 | 0 / 0 | — / — | — |
| /management?review=animation-28 | 0 / 0 | — / — | — |
| /management?review=animation-29 | 0 / 0 | — / — | — |
| /management?review=animation-30 | 0 / 0 | — / — | — |
| /management?review=animation-31 | 0 / 0 | — / — | — |
| /management?review=animation-32 | 0 / 0 | — / — | — |
| /management?review=animation-33 | 0 / 0 | — / — | — |
| /management?review=animation-34 | 0 / 0 | — / — | — |
| /management?review=animation-35 | 0 / 0 | — / — | — |
| /management?review=animation-36 | 0 / 0 | — / — | — |
| /management?review=animation-37 | 0 / 0 | — / — | — |
| /management?review=animation-38 | 0 / 0 | — / — | — |
| /management?review=animation-39 | 0 / 0 | — / — | — |
| /management?review=animation-40 | 0 / 0 | — / — | — |
| /management?review=animation-41 | 0 / 0 | — / — | — |
| /management?review=map-review-iseulon | 0 / 0 | — / — | — |
| /management?review=map-review-reedhaven | 0 / 0 | — / — | — |
| /management?review=map-review-stonewarm | 0 / 0 | — / — | — |
| /management?review=map-review-grainstead | 0 / 0 | — / — | — |
| /management?review=map-review-saltford | 0 / 0 | — / — | — |
| /management?review=map-review-grove | 0 / 0 | — / — | — |
| /management?review=map-review-meadow | 0 / 0 | — / — | — |
| /management?review=map-review-ash-edge | 0 / 0 | — / — | — |
| /management?review=map-review-dry-creek | 0 / 0 | — / — | — |
| /management?review=map-review-mist-lake | 0 / 0 | — / — | — |
| /management?review=map-review-salt-flat | 0 / 0 | — / — | — |
| /management?review=map-review-boar-ridge | 0 / 0 | — / — | — |
| /management?review=map-review-brine-bank | 0 / 0 | — / — | — |
| /management?review=map-review-mill-ridge | 0 / 0 | — / — | — |
| /management?review=map-review-root-trail | 0 / 0 | — / — | — |
| /management?review=map-review-wind-hills | 0 / 0 | — / — | — |
| /management?review=map-review-cinder-path | 0 / 0 | — / — | — |
| /management?review=map-review-clover-bank | 0 / 0 | — / — | — |
| /management?review=map-review-crystal-cut | 0 / 0 | — / — | — |
| /management?review=map-review-old-orchard | 0 / 0 | — / — | — |
| /management?review=map-review-lantern-wood | 0 / 0 | — / — | — |
| /management?review=map-review-pebble-shore | 0 / 0 | — / — | — |
| /management?review=map-review-silver-marsh | 0 / 0 | — / — | — |
| /management?review=map-review-windrow-road | 0 / 0 | — / — | — |
| /management?review=map-review-broken-quarry | 0 / 0 | — / — | — |
| /management?review=map-review-dawn-overlook | 0 / 0 | — / — | — |
| /management?review=map-review-granary-flats | 0 / 0 | — / — | — |
| /management?review=map-review-moss-clearing | 0 / 0 | — / — | — |
| /management?review=map-review-reed-crossing | 0 / 0 | — / — | — |
| /management?review=map-review-old-boundary-gate | 0 / 0 | — / — | — |
| /management?review=sprite-sheet-editor | 0 / 0 | — / — | — |
| /management?review=ui-760627ceb5b9b0b3-design-system | 0 / 0 | — / — | — |
| /management?review=ui-760627ceb5b9b0b3-battlefield-layout | 0 / 0 | — / — | — |
| /management?review=writer-agent | 0 / 0 | — / — | — |
| /management?review=expression-generator | 0 / 0 | — / — | — |
| /management/frame/agent-hub/ | 0 / 0 | — / — | — |
| /management/frame/sfx-dasheng-audiogen/ | 0 / 0 | 재활성 / 재활성 | — |
| /management/frame/dwpose-generator/ | 0 / 0 | 재활성 / — | — |
| /management/frame/music-heartmula/ | 0 / 0 | 재활성 / — | — |
| /management/frame/kimodo-generator/ | 0 / 0 | — / — | — |
| /management/frame/minimax-h3-i2v-generator/ | 0 / 0 | 재활성 / 재활성 | — |
| /management/frame/minimax-h3-ref2va-generator/ | 0 / 0 | 재활성 / — | — |
| /management/frame/minimax-h3-building-generator/ | 0 / 0 | 재활성 / — | — |
| /management/frame/minimax-h3-mannequin-generator/ | 0 / 0 | 재활성 / — | — |
| /management/frame/minimax-h3-billboard-generator/ | 0 / 0 | 재활성 / — | — |
| /management/frame/minimax-h3-prop-generator/ | 0 / 0 | 재활성 / — | — |
| /management/frame/minimax-h3-vegetation-generator/ | 0 / 0 | 재활성 / — | — |
| /management/frame/minimax-h3-seamless-generator/ | 0 / 0 | 재활성 / — | — |
| /management/frame/minimax-h3-image-generator/ | 0 / 0 | 재활성 / — | — |
| /management/frame/minimax-h3-character-generator/ | 0 / 0 | 재활성 / — | — |
| /management/frame/minimax-h3-expression-generator/ | 0 / 0 | 재활성 / — | — |
| /management/frame/wan22-animate2-generator/ | 0 / 0 | 재활성 / — | — |
| /management/frame/wan22-fun-control-generator/ | 0 / 0 | 재활성 / — | — |
| /management/frame/wan22-i2v-generator/ | 0 / 0 | 재활성 / — | — |
| /management/frame/wan22-vace-generator/ | 0 / 0 | 재활성 / 재활성 | — |
| /management/frame/building-editor/ | 0 / 0 | — / — | — |
| /management/frame/asset-editor/ | 0 / 0 | — / — | — |
| /ui-760627ceb5b9b0b3/review/design-system.html | 0 / 0 | — / — | — |
| /management/frame/map-review/?map=iseulon&townPage=1 | 0 / 0 | — / — | — |
| /management/frame/model-management/ | 0 / 0 | — / — | — |
| /management/frame/effect-editor/ | 0 / 0 | 재활성 / 재활성 | — |
| /management/frame/sprite-sheet-editor/ | 0 / 0 | — / — | — |
| /management/frame/world-map/ | 0 / 0 | — / — | — |
| /ui-760627ceb5b9b0b3/review/battlefield-preview.html | 0 / 0 | — / — | — |
| /management/frame/prompt-translation/ | 0 / 0 | 재활성 / — | — |
| /management/frame/writer-agent/ | 0 / 0 | — / — | — |
| /management/frame/hermes-agent/ | 0 / 0 | — / — | — |
| /management/frame/kimodo-history/ | 0 / 0 | 재활성 / 재활성 | 확인 / 확인 |
| /management/assistant/qwen-archive/ | 0 / 0 | — / — | — |
| /management/assistant/kimodo/ | 0 / 0 | — / — | — |
| /management/assistant/sprite-sheets/ | 0 / 0 | — / — | — |
| /management/assistant/effects/ | 0 / 0 | 재활성 / 재활성 | — |
| /management/assistant/billboards/ | 0 / 0 | — / — | — |
| /management/assistant/buildings/ | 0 / 0 | — / — | — |
| /management/assistant/field-map/ | 0 / 0 | — / — | — |
| /management/assistant/town-map/ | 0 / 0 | — / — | — |
| /management/assistant/battlefield/ | 0 / 0 | — / — | — |
| /management/frame/wan22-fun-control-history/ | 0 / 0 | 재활성 / — | 확인 / 확인 |
| /management/assistant/fun-control/ | 0 / 0 | 재활성 / 재활성 | — |
| /management/frame/wan22-vace-history/ | 0 / 0 | 재활성 / 재활성 | 확인 / 확인 |
| /management/frame/wan-video-history/ | 0 / 0 | 재활성 / 재활성 | 확인 / 확인 |
| /management/frame/wan22-i2v-history/ | 0 / 0 | 재활성 / 재활성 | 확인 / 확인 |
| /management/frame/minimax-h3-video-history/ | 0 / 0 | 재활성 / 재활성 | 확인 / 확인 |
| /management/frame/minimax-h3-image-history/ | 0 / 0 | 재활성 / 재활성 | 확인 / 확인 |
| /management/frame/wan21-t2v-generator/ | 0 / 0 | — / — | — |
| /management/frame/wan21-i2v-generator/ | 0 / 0 | — / — | — |
| /management/assistant/vace/ | 0 / 0 | 재활성 / 재활성 | — |
| /management/frame/wan22-animate2-history/ | 0 / 0 | 재활성 / 재활성 | 확인 / 확인 |
| /management/frame/hermes-agent/documents/ | 0 / 0 | — / — | — |
| /management/frame/flux-image-history/ | 0 / 0 | 재활성 / 재활성 | 확인 / 확인 |
| /management/frame/audio-history/ | 0 / 0 | 재활성 / 재활성 | 확인 / 확인 |
| /management/assistant/heartmula/ | 0 / 0 | — / 재활성 | — |
| /management/assistant/sound-effect/ | 0 / 0 | 재활성 / 재활성 | — |
| /management/assistant/dwpose/ | 0 / 0 | 재활성 / 재활성 | — |
| /management/frame/dwpose-history/ | 0 / 0 | 재활성 / 재활성 | 확인 / 확인 |
| /management/assistant/models/ | 0 / 0 | — / — | — |
| /management/assistant/translation/ | 0 / 0 | 재활성 / 재활성 | — |
| /management/assistant/ | 0 / 0 | — / — | — |
| /management/ | 0 / 0 | — / — | — |
| /management/frame/flux-image-history/?service=flux-image | 0 / 0 | 재활성 / 재활성 | 확인 / 확인 |
| /management/frame/flux-image-history/?service=flux-character | 0 / 0 | — / 재활성 | 확인 / 확인 |
| /management/frame/flux-image-history/?service=flux-mannequin | 0 / 0 | 재활성 / 재활성 | 확인 / 확인 |
| /management/frame/flux-image-history/?service=flux-billboard | 0 / 0 | 재활성 / 재활성 | 확인 / 확인 |
| /management/frame/flux-image-history/?service=flux-prop | 0 / 0 | 재활성 / 재활성 | 확인 / 확인 |
| /management/frame/flux-image-history/?service=flux-vegetation | 0 / 0 | 재활성 / 재활성 | 확인 / 확인 |
| /management/frame/flux-image-history/?service=flux-building | 0 / 0 | 재활성 / 재활성 | 확인 / 확인 |
| /management/frame/flux-image-history/?service=flux-seamless | 0 / 0 | 재활성 / 재활성 | 확인 / 확인 |
| /management/frame/flux-image-history/?service=flux-expression | 0 / 0 | 재활성 / 재활성 | 확인 / 확인 |
| /management/frame/minimax-h3-image-history/?form=building | 0 / 0 | 재활성 / — | 확인 / 확인 |
| /management/frame/minimax-h3-image-history/?form=mannequin | 0 / 0 | 재활성 / — | 확인 / 확인 |
| /management/frame/minimax-h3-image-history/?form=character | 0 / 0 | 재활성 / — | 확인 / 확인 |
| /management/frame/minimax-h3-image-history/?form=expression | 0 / 0 | 재활성 / — | 확인 / 확인 |
| /management/frame/minimax-h3-image-history/?form=prop | 0 / 0 | 재활성 / — | 확인 / 확인 |
| /management/frame/minimax-h3-image-history/?form=vegetation | 0 / 0 | 재활성 / — | 확인 / 확인 |
| /management/frame/minimax-h3-image-history/?form=billboard | 0 / 0 | 재활성 / — | 확인 / 확인 |
| /management/frame/minimax-h3-image-history/?form=seamless | 0 / 0 | 재활성 / — | 확인 / 확인 |
| /management/frame/minimax-h3-video-history/?service=minimax-h3-i2v | 0 / 0 | 재활성 / — | 확인 / 확인 |
| /management/frame/minimax-h3-video-history/?service=minimax-h3-ref2va | 0 / 0 | 재활성 / 재활성 | 확인 / 확인 |
| /management/frame/audio-history/?service=sfx-dasheng-audiogen | 0 / 0 | 재활성 / — | 확인 / 확인 |
| /management/frame/audio-history/?service=music-heartmula | 0 / 0 | 재활성 / — | 확인 / 확인 |
| /management/assistant/?panel=jobs | 0 / 0 | — / — | — |
| /management/frame/wan-video-history/?service=wan22-i2v | 0 / 0 | 재활성 / — | 확인 / 확인 |
| /management/frame/wan-video-history/?service=wan22-vace | 0 / 0 | 재활성 / — | 확인 / 확인 |
| /management/frame/wan-video-history/?service=wan22-fun-control | 0 / 0 | 재활성 / — | 확인 / 확인 |
| /management/frame/wan-video-history/?service=wan22-animate2 | 0 / 0 | 재활성 / — | 확인 / 확인 |

## 대화 이력 서비스 조회

독립 화면 방문과 별도로 실제 대화 탐색에서 각 서비스를 선택하고 Enter로 이력 조회를 실행했다. 표의 숫자는 첫 응답에서 화면에 표시한 카드 수다.

| 서비스 | 기본 | 200% |
|---|---|---|
| dwpose | 9건 | 9건 |
| flux-billboard | 0건 | 0건 |
| flux-building | 2건 | 2건 |
| flux-character | 10건 | 10건 |
| flux-expression | 2건 | 2건 |
| flux-image | 10건 | 10건 |
| flux-mannequin | 1건 | 1건 |
| flux-prop | 0건 | 0건 |
| flux-seamless | 7건 | 7건 |
| flux-vegetation | 0건 | 0건 |
| kimodo | 10건 | 10건 |
| minimax-h3-i2v | 7건 | 7건 |
| minimax-h3-image | 10건 | 10건 |
| minimax-h3-ref2va | 10건 | 10건 |
| music-heartmula | 10건 | 10건 |
| music-minimax | 1건 | 1건 |
| prompt-translation | 10건 | 10건 |
| sfx-dasheng-audiogen | 8건 | 8건 |
| wan21-i2v | 10건 | 10건 |
| wan21-t2v | 2건 | 2건 |
| wan22-animate2 | 10건 | 10건 |
| wan22-fun-control | 8건 | 8건 |
| wan22-i2v | 4건 | 4건 |
| wan22-vace | 10건 | 10건 |
| writer-agent | 오류 | 오류 |
| billboard-generator | 0건 | 0건 |
| building-generator | 0건 | 0건 |
| character-animation | 0건 | 0건 |
| expression | 0건 | 0건 |
| floor-tile | 0건 | 0건 |
| mannequin-generator | 0건 | 0건 |
| prop-generator | 0건 | 0건 |
| qwen-21 | 0건 | 0건 |
| qwen-21-circular | 0건 | 0건 |
| seamless-tile | 0건 | 0건 |
| vegetation-generator | 0건 | 0건 |

## 지도 원본 로딩

도시·필드별 선택값과 캔버스 초점을 확인했다. 상태 열에는 관측 시점의 화면 문구를 남겼다. 리소스를 불러오는 중인 항목의 렌더 완료는 별도 재검 대상이다.

| 지도 | 기본 배율 상태 | 200% 상태 |
|---|---|---|
| map-review-iseulon | 게임 공용 마을 렌더러 · 내부 해상도 2배 · 건물 14개 · 고정 시점 | 지도 검수 화면을 불러오지 못했습니다. |
| map-review-reedhaven | 지도 검수 화면을 불러오지 못했습니다. | 게임 공용 마을 렌더러 · 내부 해상도 2배 · 건물 13개 · 고정 시점 |
| map-review-stonewarm | 지도 검수 화면을 불러오지 못했습니다. | 대기 |
| map-review-grainstead | 게임 공용 마을 렌더러 · 내부 해상도 2배 · 건물 16개 · 고정 시점 | 대기 |
| map-review-saltford | 지도 검수 화면을 불러오지 못했습니다. | 대기 |
| map-review-grove | 지도 검수 화면을 불러오지 못했습니다. | 대기 |
| map-review-meadow | Error: document.querySelector('#status') | 대기 |
| map-review-ash-edge | Error: document.querySelector('#status') | 대기 |
| map-review-dry-creek | 선택 맵 리소스 불러오는 중 · 11 / 17 | 대기 |
| map-review-mist-lake | 선택 맵 리소스 불러오는 중 · 10 / 23 | 대기 |
| map-review-salt-flat | 선택 맵 리소스 불러오는 중 · 6 / 20 | 대기 |
| map-review-boar-ridge | 선택 맵 리소스 불러오는 중 · 8 / 26 | 대기 |
| map-review-brine-bank | 선택 맵 리소스 불러오는 중 · 6 / 25 | 대기 |
| map-review-mill-ridge | 지도를 불러오는 중입니다. | 대기 |
| map-review-root-trail | 지도를 불러오는 중입니다. | 대기 |
| map-review-wind-hills | 지도를 불러오는 중입니다. | 대기 |
| map-review-cinder-path | 지도를 불러오는 중입니다. | 대기 |
| map-review-clover-bank | 지도를 불러오는 중입니다. | 대기 |
| map-review-crystal-cut | 지도를 불러오는 중입니다. | 대기 |
| map-review-old-orchard | 지도를 불러오는 중입니다. | 대기 |
| map-review-lantern-wood | 지도를 불러오는 중입니다. | 대기 |
| map-review-pebble-shore | 지도를 불러오는 중입니다. | 대기 |
| map-review-silver-marsh | 선택 맵 리소스 불러오는 중 · 0 / 17 | 대기 |
| map-review-windrow-road | 선택 맵 리소스 불러오는 중 · 6 / 11 | 대기 |
| map-review-broken-quarry | 선택 맵 리소스 불러오는 중 · 6 / 24 | 대기 |
| map-review-dawn-overlook | 지도를 불러오는 중입니다. | 대기 |
| map-review-granary-flats | 지도를 불러오는 중입니다. | 대기 |
| map-review-moss-clearing | 지도를 불러오는 중입니다. | 대기 |
| map-review-reed-crossing | 지도를 불러오는 중입니다. | 대기 |
| map-review-old-boundary-gate | 선택 맵 리소스 불러오는 중 · 0 / 21 | 대기 |

## 패널 컴포넌트 대조

보이는 버튼·선택란 중 높이 44px 미만인 조작 수와, 화면에서 Enter로 읽기 전용 영역을 열고 닫은 결과를 기록했다.

| 패널 | 44px 미만(기본/200%) | 펼침·복귀(기본/200%) |
|---|---|---|
| sfx-dasheng-audiogen/generator-form | 0 / 0 | 확인 / 확인 |
| dwpose-generator/generator-form | 0 / 0 | 확인 / 확인 |
| music-heartmula/generator-form | 0 / 0 | 확인 / 확인 |
| kimodo-generator/generator-form | 0 / 0 | 확인 / 확인 |
| minimax-h3-i2v-generator/generator-form | 0 / 0 | 확인 / 확인 |
| minimax-h3-ref2va-generator/generator-form | 0 / 0 | 확인 / 확인 |
| minimax-h3-building-generator/generator-form | 0 / 0 | 확인 / 확인 |
| minimax-h3-mannequin-generator/generator-form | 0 / 0 | 확인 / 확인 |
| minimax-h3-billboard-generator/generator-form | 0 / 0 | 확인 / 확인 |
| minimax-h3-prop-generator/generator-form | 0 / 0 | 확인 / 확인 |
| minimax-h3-vegetation-generator/generator-form | 0 / 0 | 확인 / 확인 |
| minimax-h3-seamless-generator/generator-form | 0 / 0 | 확인 / 확인 |
| minimax-h3-image-generator/generator-form | 0 / 0 | 확인 / 확인 |
| minimax-h3-character-generator/generator-form | 0 / 0 | 확인 / 확인 |
| minimax-h3-expression-generator/generator-form | 0 / 0 | 확인 / 확인 |
| wan22-animate2-generator/generator-form | 0 / 0 | 확인 / 확인 |
| wan22-fun-control-generator/video-form | 0 / 0 | 확인 / 확인 |
| wan22-i2v-generator/generator-form | 0 / 0 | 확인 / 확인 |
| wan22-vace-generator/generator-form | 0 / 0 | 확인 / 확인 |
| prompt-translation/generator-form | 0 / 0 | 확인 / 확인 |
| writer-agent/generator-form | 0 / 0 | 확인 / 확인 |
| tools | 0 / 0 | — / — |
| capabilities | 0 / 0 | — / — |
| expressions | 0 / 0 | — / — |
| billboards | 0 / 0 | — / — |
| keyframes | 0 / 0 | — / — |
| history | 0 / 0 | — / — |
| anchors | 0 / 0 | — / — |
| services | 0 / 0 | — / — |
| content | 0 / 0 | — / — |

## 종료 경로

공식 GUI 서버가 종료 응답을 명시한 직접 경로를 확인했다. 상태 코드는 실제 GET 요청 결과다.

| 종료 경로 | HTTP |
|---|---|
| /management/frame/pose-transfer-generator/ | 410 Gone |
| /management/frame/hy-motion-generator/ | 410 Gone |
| /management/frame/momask-generator/ | 410 Gone |
| /management/frame/character-animation/ | 410 Gone |
| /management/frame/character-review/ | 410 Gone |
| /management/frame/sprite-editor/ | 410 Gone |
| /management/frame/image-generator/ | 410 Gone |
| /management/frame/three-reference-generator/ | 410 Gone |
| /management/frame/floor-tile-generator/ | 410 Gone |
| /management/frame/seamless-tile-generator/ | 410 Gone |

## 검수 기준과 범위

서식은 페이지 제목 18px, 주요 구역 제목 16px를 기준으로 비교했다. 같은 화면 역할을 가진 별칭은 행 수에 포함되므로 경로 건수와 개별 제목 수를 함께 본다. 일반 조작의 최소 높이는 44 CSS px이고, 패널 내부의 독립 스크롤과 문서 전체의 가로 스크롤을 구분했다. [글자·행간 기준](typography-spacing.md) · [레이아웃과 카드 경계](layout-components.md)

게시본 교체 전후 두 버전에서 게임 UI 문서 2개의 메뉴와 직접 주소를 재조회했다. 두 버전 모두 운영 대화로 이동했다. 소스에 남은 종료 경로는 별도 표에 기록했다. 생성·발송·삭제·원본 덮어쓰기를 수반하는 상태와 기존 기록에서 도달하지 못한 결과는 실측 통계에서 제외한다.

## 게시 원본 주소와 호환 경로

같은 게임 UI 문서의 게시 버전이 바뀌면 주소도 바뀐다. 메뉴 ID로 연 화면과 게시 원본에 저장된 HTML 주소의 도달 결과를 각각 대조했다. 현재 게시 목록에 적힌 지도 원본 HTML 주소 30개는 맵 매개변수를 보존했으나 운영 대화로 이동했다. 같은 지도 30개의 메뉴 ID는 도시·필드 검수 화면을 열었다.

| 출처 | 검수한 주소 | HTTP | 도달 주소 | 기본 배율 | 200% |
|---|---|---:|---|---|---|
| 게시 원본 animation-1 | /animation-1/anchors.html | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool | 24px / 0px / A | 24px / 0px / A |
| 게시 원본 animation-8 | /animation-8/anchors.html | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool | 24px / 0px / A | 24px / 0px / A |
| 게시 원본 animation-11 | /animation-11/anchors.html | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.ash-fox.attack | 24px / 0px / A | 24px / 0px / A |
| 게시 원본 animation-12 | /animation-12/anchors.html | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.beast.attack | 24px / 0px / A | 24px / 0px / A |
| 게시 원본 animation-13 | /animation-13/anchors.html | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.crystal-bat.attack | 24px / 0px / A | 24px / 0px / A |
| 게시 원본 animation-14 | /animation-14/anchors.html | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.crystal-lizard.attack | 24px / 0px / A | 24px / 0px / A |
| 게시 원본 animation-15 | /animation-15/anchors.html | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.ember-hedgehog.attack | 24px / 0px / A | 24px / 0px / A |
| 게시 원본 animation-16 | /animation-16/anchors.html | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.field-rabbit.attack | 24px / 0px / A | 24px / 0px / A |
| 게시 원본 animation-17 | /animation-17/anchors.html | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.giant.attack | 24px / 0px / A | 24px / 0px / A |
| 게시 원본 animation-18 | /animation-18/anchors.html | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.lantern-moth.attack | 24px / 0px / A | 24px / 0px / A |
| 게시 원본 animation-19 | /animation-19/anchors.html | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.mist-frog.attack | 24px / 0px / A | 24px / 0px / A |
| 게시 원본 animation-20 | /animation-20/anchors.html | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.moss-turtle.attack | 24px / 0px / A | 24px / 0px / A |
| 게시 원본 animation-21 | /animation-21/anchors.html | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.reed-crawler.attack | 24px / 0px / A | 24px / 0px / A |
| 게시 원본 animation-22 | /animation-22/anchors.html | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.ridge-boar.attack | 24px / 0px / A | 24px / 0px / A |
| 게시 원본 animation-23 | /animation-23/anchors.html | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.sand-scorpion.attack | 24px / 0px / A | 24px / 0px / A |
| 게시 원본 animation-24 | /animation-24/anchors.html | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.slime.attack | 24px / 0px / A | 24px / 0px / A |
| 게시 원본 animation-25 | /animation-25/anchors.html | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.stone-crab.attack | 24px / 0px / A | 24px / 0px / A |
| 게시 원본 animation-26 | /animation-26/anchors.html | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.ash-fox.idle | 24px / 0px / A | 24px / 0px / A |
| 게시 원본 animation-27 | /animation-27/anchors.html | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.beast.idle | 24px / 0px / A | 24px / 0px / A |
| 게시 원본 animation-28 | /animation-28/anchors.html | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.crystal-bat.idle | 24px / 0px / A | 24px / 0px / A |
| 게시 원본 animation-29 | /animation-29/anchors.html | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.crystal-lizard.idle | 24px / 0px / A | 24px / 0px / A |
| 게시 원본 animation-30 | /animation-30/anchors.html | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.ember-hedgehog.idle | 24px / 0px / A | 24px / 0px / A |
| 게시 원본 animation-31 | /animation-31/anchors.html | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.field-rabbit.idle | 24px / 0px / A | 24px / 0px / A |
| 게시 원본 animation-32 | /animation-32/anchors.html | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.giant.idle | 24px / 0px / A | 24px / 0px / A |
| 게시 원본 animation-33 | /animation-33/anchors.html | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.lantern-moth.idle | 24px / 0px / A | 24px / 0px / A |
| 게시 원본 animation-34 | /animation-34/anchors.html | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.mist-frog.idle | 24px / 0px / A | 24px / 0px / A |
| 게시 원본 animation-35 | /animation-35/anchors.html | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.moss-turtle.idle | 24px / 0px / A | 24px / 0px / A |
| 게시 원본 animation-36 | /animation-36/anchors.html | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.reed-crawler.idle | 24px / 0px / A | 24px / 0px / A |
| 게시 원본 animation-37 | /animation-37/anchors.html | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.ridge-boar.idle | 24px / 0px / A | 24px / 0px / A |
| 게시 원본 animation-38 | /animation-38/anchors.html | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.sand-scorpion.idle | 24px / 0px / A | 24px / 0px / A |
| 게시 원본 animation-39 | /animation-39/anchors.html | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.slime.idle | 24px / 0px / A | 24px / 0px / A |
| 게시 원본 animation-40 | /animation-40/anchors.html | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.stone-crab.idle | 24px / 0px / A | 24px / 0px / A |
| 게시 원본 animation-41 | /animation-41/anchors.html | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Ascenery.waypoint.guide | 24px / 0px / A | 24px / 0px / A |
| 게시 원본 map-review-iseulon | /isloon-map-review/map-review.html?map=iseulon&townPage=1 | 200 | /management/frame/hermes-agent/?map=iseulon&townPage=1 | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON |
| 게시 원본 map-review-reedhaven | /isloon-map-review/map-review.html?map=reedhaven&townPage=1 | 200 | /management/frame/hermes-agent/?map=reedhaven&townPage=1 | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON |
| 게시 원본 map-review-stonewarm | /isloon-map-review/map-review.html?map=stonewarm&townPage=1 | 200 | /management/frame/hermes-agent/?map=stonewarm&townPage=1 | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON |
| 게시 원본 map-review-grainstead | /isloon-map-review/map-review.html?map=grainstead&townPage=1 | 200 | /management/frame/hermes-agent/?map=grainstead&townPage=1 | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON |
| 게시 원본 map-review-saltford | /isloon-map-review/map-review.html?map=saltford&townPage=1 | 200 | /management/frame/hermes-agent/?map=saltford&townPage=1 | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON |
| 게시 원본 map-review-grove | /isloon-map-review/map-review.html?map=grove&townPage=1 | 200 | /management/frame/hermes-agent/?map=grove&townPage=1 | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON |
| 게시 원본 map-review-meadow | /isloon-map-review/map-review.html?map=meadow&townPage=1 | 200 | /management/frame/hermes-agent/?map=meadow&townPage=1 | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON |
| 게시 원본 map-review-ash-edge | /isloon-map-review/map-review.html?map=ash-edge&townPage=1 | 200 | /management/frame/hermes-agent/?map=ash-edge&townPage=1 | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON |
| 게시 원본 map-review-dry-creek | /isloon-map-review/map-review.html?map=dry-creek&townPage=1 | 200 | /management/frame/hermes-agent/?map=dry-creek&townPage=1 | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON |
| 게시 원본 map-review-mist-lake | /isloon-map-review/map-review.html?map=mist-lake&townPage=1 | 200 | /management/frame/hermes-agent/?map=mist-lake&townPage=1 | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON |
| 게시 원본 map-review-salt-flat | /isloon-map-review/map-review.html?map=salt-flat&townPage=1 | 200 | /management/frame/hermes-agent/?map=salt-flat&townPage=1 | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON |
| 게시 원본 map-review-boar-ridge | /isloon-map-review/map-review.html?map=boar-ridge&townPage=1 | 200 | /management/frame/hermes-agent/?map=boar-ridge&townPage=1 | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON |
| 게시 원본 map-review-brine-bank | /isloon-map-review/map-review.html?map=brine-bank&townPage=1 | 200 | /management/frame/hermes-agent/?map=brine-bank&townPage=1 | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON |
| 게시 원본 map-review-mill-ridge | /isloon-map-review/map-review.html?map=mill-ridge&townPage=1 | 200 | /management/frame/hermes-agent/?map=mill-ridge&townPage=1 | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON |
| 게시 원본 map-review-root-trail | /isloon-map-review/map-review.html?map=root-trail&townPage=1 | 200 | /management/frame/hermes-agent/?map=root-trail&townPage=1 | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON |
| 게시 원본 map-review-wind-hills | /isloon-map-review/map-review.html?map=wind-hills&townPage=1 | 200 | /management/frame/hermes-agent/?map=wind-hills&townPage=1 | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON |
| 게시 원본 map-review-cinder-path | /isloon-map-review/map-review.html?map=cinder-path&townPage=1 | 200 | /management/frame/hermes-agent/?map=cinder-path&townPage=1 | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON |
| 게시 원본 map-review-clover-bank | /isloon-map-review/map-review.html?map=clover-bank&townPage=1 | 200 | /management/frame/hermes-agent/?map=clover-bank&townPage=1 | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON |
| 게시 원본 map-review-crystal-cut | /isloon-map-review/map-review.html?map=crystal-cut&townPage=1 | 200 | /management/frame/hermes-agent/?map=crystal-cut&townPage=1 | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON |
| 게시 원본 map-review-old-orchard | /isloon-map-review/map-review.html?map=old-orchard&townPage=1 | 200 | /management/frame/hermes-agent/?map=old-orchard&townPage=1 | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON |
| 게시 원본 map-review-lantern-wood | /isloon-map-review/map-review.html?map=lantern-wood&townPage=1 | 200 | /management/frame/hermes-agent/?map=lantern-wood&townPage=1 | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON |
| 게시 원본 map-review-pebble-shore | /isloon-map-review/map-review.html?map=pebble-shore&townPage=1 | 200 | /management/frame/hermes-agent/?map=pebble-shore&townPage=1 | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON |
| 게시 원본 map-review-silver-marsh | /isloon-map-review/map-review.html?map=silver-marsh&townPage=1 | 200 | /management/frame/hermes-agent/?map=silver-marsh&townPage=1 | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON |
| 게시 원본 map-review-windrow-road | /isloon-map-review/map-review.html?map=windrow-road&townPage=1 | 200 | /management/frame/hermes-agent/?map=windrow-road&townPage=1 | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON |
| 게시 원본 map-review-broken-quarry | /isloon-map-review/map-review.html?map=broken-quarry&townPage=1 | 200 | /management/frame/hermes-agent/?map=broken-quarry&townPage=1 | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON |
| 게시 원본 map-review-dawn-overlook | /isloon-map-review/map-review.html?map=dawn-overlook&townPage=1 | 200 | /management/frame/hermes-agent/?map=dawn-overlook&townPage=1 | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON |
| 게시 원본 map-review-granary-flats | /isloon-map-review/map-review.html?map=granary-flats&townPage=1 | 200 | /management/frame/hermes-agent/?map=granary-flats&townPage=1 | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON |
| 게시 원본 map-review-moss-clearing | /isloon-map-review/map-review.html?map=moss-clearing&townPage=1 | 200 | /management/frame/hermes-agent/?map=moss-clearing&townPage=1 | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON |
| 게시 원본 map-review-reed-crossing | /isloon-map-review/map-review.html?map=reed-crossing&townPage=1 | 200 | /management/frame/hermes-agent/?map=reed-crossing&townPage=1 | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON |
| 게시 원본 map-review-old-boundary-gate | /isloon-map-review/map-review.html?map=old-boundary-gate&townPage=1 | 200 | /management/frame/hermes-agent/?map=old-boundary-gate&townPage=1 | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON |
| 게시 원본 ui-a3b61d8cded87c7f-design-system | /ui-a3b61d8cded87c7f/review/design-system.html | 200 | /management/frame/hermes-agent/ | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON |
| 새 게시 ID ui-a3b61d8cded87c7f-design-system | /management?review=ui-a3b61d8cded87c7f-design-system | 200 | /management/frame/hermes-agent/ | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON |
| 게시 원본 ui-a3b61d8cded87c7f-battlefield-layout | /ui-a3b61d8cded87c7f/review/battlefield-preview.html | 200 | /management/frame/hermes-agent/ | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON |
| 새 게시 ID ui-a3b61d8cded87c7f-battlefield-layout | /management?review=ui-a3b61d8cded87c7f-battlefield-layout | 200 | /management/frame/hermes-agent/ | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON |
| 게시 원본 writer-agent | /writer-agent/ | 200 | /management/frame/writer-agent/ | 18px / 0px / BUTTON | 18px / 0px / BUTTON |
| 게시 원본 expression-generator | /expression-generator/ | 200 | /management/assistant/qwen-archive/?service=expression | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY |
| 네이티브 등록 billboard-generator | /management/frame/billboard-generator/ | 200 | /management/assistant/qwen-archive/?service=billboard-generator | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY |
| 네이티브 등록 building-generator | /management/frame/building-generator/ | 200 | /management/assistant/qwen-archive/?service=billboard-generator | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY |
| 네이티브 등록 character-generator | /management/frame/character-generator/ | 200 | /management/assistant/qwen-archive/?service=qwen-21 | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY |
| 네이티브 등록 expression-generator | /management/frame/expression-generator/ | 200 | /management/assistant/qwen-archive/?service=expression | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY |
| 네이티브 등록 mannequin-generator | /management/frame/mannequin-generator/ | 200 | /management/assistant/qwen-archive/?service=mannequin-generator | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY |
| 네이티브 등록 map-review | /management/frame/map-review/ | 200 | /management/assistant/field-map/ | 24px / 0px / A | 24px / 0px / A |
| 네이티브 등록 prop-generator | /management/frame/prop-generator/ | 200 | /management/assistant/qwen-archive/?service=prop-generator | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY |
| 네이티브 등록 qwen-21-circular-generator | /management/frame/qwen-21-circular-generator/ | 200 | /management/assistant/qwen-archive/?service=qwen-21-circular | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY |
| 네이티브 등록 qwen-21-generator | /management/frame/qwen-21-generator/ | 200 | /management/assistant/qwen-archive/?service=qwen-21 | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY |
| 네이티브 등록 vegetation-generator | /management/frame/vegetation-generator/ | 200 | /management/assistant/qwen-archive/?service=vegetation-generator | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY |
| 이전 FLUX 생성기 | /management/frame/flux-image-generator/ | 200 | /management/frame/flux-image-history/?service=flux-image | 18px / 0px / BODY | 18px / 0px / BODY |
| 이전 FLUX 생성기 | /management/frame/flux-building-generator/ | 200 | /management/frame/flux-image-history/?service=flux-building | 18px / 0px / BODY | 18px / 0px / BODY |
| 이전 FLUX 생성기 | /management/frame/flux-character-generator/ | 200 | /management/frame/flux-image-history/?service=flux-character | 18px / 0px / SELECT | 18px / 0px / SELECT |
| 이전 FLUX 생성기 | /management/frame/flux-mannequin-generator/ | 200 | /management/frame/flux-image-history/?service=flux-mannequin | 18px / 0px / BODY | 18px / 0px / BODY |
| 이전 FLUX 생성기 | /management/frame/flux-billboard-generator/ | 200 | /management/frame/flux-image-history/?service=flux-billboard | 18px / 0px / BODY | 18px / 0px / BODY |
| 이전 FLUX 생성기 | /management/frame/flux-prop-generator/ | 200 | /management/frame/flux-image-history/?service=flux-prop | 18px / 0px / BODY | 18px / 0px / BODY |
| 이전 FLUX 생성기 | /management/frame/flux-vegetation-generator/ | 200 | /management/frame/flux-image-history/?service=flux-vegetation | 18px / 0px / BODY | 18px / 0px / BODY |
| 이전 FLUX 생성기 | /management/frame/flux-seamless-generator/ | 200 | /management/frame/flux-image-history/?service=flux-seamless | 18px / 0px / BODY | 18px / 0px / BODY |
| 이전 FLUX 생성기 | /management/frame/flux-expression-generator/ | 200 | /management/frame/flux-image-history/?service=flux-expression | 18px / 0px / SELECT | 18px / 0px / SELECT |
| 게이트웨이 호환 | /billboard-generator/ | 200 | /management/assistant/qwen-archive/?service=billboard-generator | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY |
| 게이트웨이 호환 | /building-generator/ | 200 | /management/assistant/qwen-archive/?service=billboard-generator | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY |
| 게이트웨이 호환 | /image-generation-21-circular/ | 200 | /management/assistant/qwen-archive/?service=qwen-21-circular | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY |
| 게이트웨이 호환 | /image-generation-21/ | 200 | /management/assistant/qwen-archive/?service=qwen-21 | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY |
| 게이트웨이 호환 | /management/frame/animation-separation/ | 410 | /management/frame/animation-separation/ | 종료 | 종료 |
| 게이트웨이 호환 | /management/frame/anny-attribute-renderer/ | 410 | /management/frame/anny-attribute-renderer/ | 종료 | 종료 |
| 게이트웨이 호환 | /management/frame/anny-attributes/ | 410 | /management/frame/anny-attributes/ | 종료 | 종료 |
| 게이트웨이 호환 | /management/frame/anny-landmarks/ | 410 | /management/frame/anny-landmarks/ | 종료 | 종료 |
| 게이트웨이 호환 | /management/frame/hermes-direct/ | 200 | /management/frame/hermes-agent/?panel=capabilities | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON |
| 게이트웨이 호환 | /management/frame/mock-animate-validation/ | 410 | /management/frame/mock-animate-validation/ | 종료 | 종료 |
| 게이트웨이 호환 | /management/frame/mock-dwpose-validation/ | 410 | /management/frame/mock-dwpose-validation/ | 종료 | 종료 |
| 게이트웨이 호환 | /management/frame/mock-progress-validation/ | 410 | /management/frame/mock-progress-validation/ | 종료 | 종료 |
| 게이트웨이 호환 | /management/frame/operations-history/ | 200 | /management/frame/hermes-agent/?panel=jobs | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON |
| 게이트웨이 호환 | /management/frame/outfit-transfer-generator/ | 410 | /management/frame/outfit-transfer-generator/ | 종료 | 종료 |
| 게이트웨이 호환 | /management/frame/sprite-editor-v2/ | 410 | /management/frame/sprite-editor-v2/ | 종료 | 종료 |
| 게이트웨이 호환 | /management/frame/static-review/ | 404 | /management/frame/static-review/ | HTTP 404 | HTTP 404 |
| 게이트웨이 호환 | /management/frame/wan22-animate-generator/ | 410 | /management/frame/wan22-animate-generator/ | 종료 | 종료 |
| 게이트웨이 호환 | /prop-generator/ | 200 | /management/assistant/qwen-archive/?service=prop-generator | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY |
| 게이트웨이 호환 | /vegetation-generator/ | 200 | /management/assistant/qwen-archive/?service=vegetation-generator | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY |

## 운영 대화 조건부 화면

기존 대화에서 검색 결과 0건 안내를 확인했고 검색을 초기화하면 입력란으로 초점이 복귀했다. 확인한 기존 대화에는 저장 접수폼 링크, 도구 실행 결과 열기 버튼, 대기 요청 편집 행이 없었다. 해당 UI의 실제 데이터 상태는 미검증이다. 보관된 대화의 복구·삭제와 메시지 발송은 수행하지 않았다.

## 기능별 후속 검증

모델 관리에서 일치하지 않는 검색어를 입력한 뒤 검색 지우기를 키보드로 실행했다. 두 배율 모두 등록 모델 23개와 이전 선택 항목이 다시 표시됐고 초점은 검색 입력으로 돌아왔다. 프롬프트 번역에서는 용어 형식 오류 시 해당 입력란으로 초점이 이동했다. 용어를 수정하면 요청 확인 화면이 열렸고 입력 폼은 잠겼다. 확인 화면의 가로 넘침은 0px였다. 번역 작업은 접수하지 않았다.

Antigravity에서 두 화면의 기본 배율과 200% 캡처를 확인했다. 보이는 범위에서 겹침은 없었다. 200% 모델 목록은 첫 행만 시작점에 보였고, 번역 화면은 바로 이동과 모델 준비가 첫 화면 대부분을 차지했다. 번역 입력과 모델 목록의 하단 조작은 각 화면으로 이동해 별도로 검증했다.

소금여울 도시 지도는 200%에서 새로 열어 진행 문구가 끝날 때까지 기다렸을 때 시간 초과 안내와 새 탭 재시도 링크를 표시했다. 당시 선택값은 saltford였고 캔버스에 키보드 초점이 들어갔다. 이 관측은 지도 본문의 정상 렌더 확인과 구분한다.

## 등록 목록 대조와 우선순위

게시 메뉴 68개와 대화 도구 31개의 진입 주소를 다시 대조했다. 게시 버전 식별자를 정규화했을 때 미방문은 0개다. 최신 이력 서비스 36개 중 두 배율의 선택 기록이 빠진 서비스는 0개다.

두 배율에서 표시된 독립 주소 254개 중 목적 화면으로 연결되지 않은 주소는 38개다. 올바른 목적 화면에서 제목 24px 또는 문서 가로 넘침을 실측한 독립 주소는 중복 제거 후 112개다(제목 111개, 가로 넘침 1개). 별칭을 포함한 주소 단위 집계이며 측정하지 못한 상태는 통과 수에 넣지 않았다.

1. 게시 메뉴와 원본 HTML의 연결을 복구한다. 두 UI 문서와 30개 지도에서 선택한 문서·지도가 그대로 열리는지 재검한다.
2. Agent Hub에서 긴 입력과 조작 행이 창 너비 안에 들어오도록 배치를 수정하고 200%에서 오른쪽 버튼의 초점과 조작을 확인한다.
3. 도시·필드 검수의 지도 리소스 로드 실패와 시간 초과를 해소하고, 각 지도의 렌더 완료와 재시도 결과를 다시 확인한다.
4. 편집기와 검수 화면의 페이지 제목에 공통 18px 서식을 적용하고 확대 시 제목·도움말이 첫 조작을 과도하게 밀어내는 화면을 다시 확인한다.

새 메뉴·별칭·패널 또는 새 상태가 추가되면 이 대장에 진입점을 먼저 등록한다. 같은 기능군에서 기본 배율과 200% 방문, 키보드·상태·복구 확인, 가이드 대조와 기록을 마친 뒤 다음 기능군으로 진행한다.
