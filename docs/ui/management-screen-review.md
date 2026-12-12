# 관리도구 전체 화면 순회 · 2026-12-13

[관리 GUI 화면 목록](screen-inventory.md)에서 이어지는 실제 브라우저 검수 기록이다. 공식 관리 GUI의 게시 메뉴와 대화 도구, 관리 카탈로그, React 라우트, 서비스별 이력 주소를 대조했다. 같은 화면에 도달하는 서로 다른 경로도 각각 기록한다.

## 균등 블록 배치 · 지도 표시 옵션

Chrome 기본 배율과 200%에서 안개 호수 필드맵의 표시 옵션 5개를 확인했다. 공통 블록은 146×44 CSS px, 행·열 간격은 8px이었다. 그룹 너비 454px에서는 3개와 2개로 나뉘고, 453px에서는 2개·2개·1개로 나뉘었다. 폭을 50px까지 줄이면 모든 블록이 한 열에서 같은 높이로 늘어나며 가로 넘침 없이 문구가 줄바꿈됐다.

HTML 가이드의 짧은 문구 그룹은 블록 너비 65px, 지도 문구 그룹은 132px이었다. 3열이 들어가는 최소 폭은 각각 211px과 412px였고, 1px 줄이면 2열이 됐다. 다섯 항목이 3열로 놓일 때 마지막 빈자리의 위와 왼쪽에 내부 점선을 확인했다. 두 배율에서 라벨 클릭, Tab 초점과 Space 전환을 확인했다.

Antigravity ‘UI 검수 세션’에서 200% 가이드와 실제 지도 화면을 대조했다. 체크 상자 시작선과 초점 윤곽선이 정렬되고 잘림·겹침은 없었다. 가장 긴 ‘결계탑 · 결계 오러’ 문구는 블록 너비를 거의 채워 다음 열에 가까워 보인다.

후속 검수에서 실제 지도에는 내부 경계 스타일이 빠져 있음을 확인하고 공통 균등 블록에 적용했다. 수정 후 기본 배율 캡처에서 세로 점을, 200%의 3+2 배치에서 가로·세로 점과 빈자리 위·왼쪽의 경계 픽셀을 확인했다. 라벨 클릭과 키보드 전환도 두 배율에서 통과했다.

## 게시 문서·지도 연결 복구 재검

2026-12-13 실제 관리 GUI에서 수정 전 게시 원본 주소 32개가 모두 헤르메스 운영 대화로 열리는 현상을 재현했다. 게임 문서 2개는 게시된 네이티브 모듈을 직접 여는 HTML 진입점을 복구했다. 지도 원본 30개는 선택 ID와 지도 종류를 관리 화면에 전달한다. 지도 선택 없이 이전 통합 지도 메뉴를 열면 카탈로그에 등록된 이슬온이 열린다.

최종 게시 목록의 진입 주소 221개를 GET으로 확인하고 1440px 데스크톱 Chrome의 기본 배율과 200%에서 각각 열었다. 두 배율 모두 잘못된 연결은 0건이었다. 문서는 본문 제목 또는 전장 미리보기 요소, 지도는 도시·야외필드 경로와 맵 선택값을 대조했다. 검수 도중 GUI 재시작으로 접근하거나 본문을 읽지 못한 주소는 다시 열어 확인했다.

| 화면 | 수정 전 원본 주소 | 재검한 진입 경로 수 | 기본 배율·200%에서 확인한 도달 화면 |
|---|---|---:|---|
| 이슬온 | 운영 대화 | 10 | 도시맵 검수 · 선택 `iseulon` |
| 갈대나루 | 운영 대화 | 7 | 도시맵 검수 · 선택 `reedhaven` |
| 돌온재 | 운영 대화 | 7 | 도시맵 검수 · 선택 `stonewarm` |
| 곡온벌 | 운영 대화 | 7 | 도시맵 검수 · 선택 `grainstead` |
| 소금여울 | 운영 대화 | 7 | 도시맵 검수 · 선택 `saltford` |
| 푸른 숲 | 운영 대화 | 7 | 야외필드 검수 · 선택 `grove` |
| 이슬 초원 | 운영 대화 | 7 | 야외필드 검수 · 선택 `meadow` |
| 잿빛 숲가 | 운영 대화 | 7 | 야외필드 검수 · 선택 `ash-edge` |
| 마른 개울 | 운영 대화 | 7 | 야외필드 검수 · 선택 `dry-creek` |
| 안개 호수 | 운영 대화 | 7 | 야외필드 검수 · 선택 `mist-lake` |
| 흰소금벌 | 운영 대화 | 7 | 야외필드 검수 · 선택 `salt-flat` |
| 강모 능선 | 운영 대화 | 7 | 야외필드 검수 · 선택 `boar-ridge` |
| 짠물둔덕 | 운영 대화 | 7 | 야외필드 검수 · 선택 `brine-bank` |
| 맷돌등성이 | 운영 대화 | 7 | 야외필드 검수 · 선택 `mill-ridge` |
| 뿌리 오솔길 | 운영 대화 | 7 | 야외필드 검수 · 선택 `root-trail` |
| 바람 구릉 | 운영 대화 | 7 | 야외필드 검수 · 선택 `wind-hills` |
| 식은 잿길 | 운영 대화 | 7 | 야외필드 검수 · 선택 `cinder-path` |
| 토끼풀 언덕 | 운영 대화 | 7 | 야외필드 검수 · 선택 `clover-bank` |
| 결정 절개지 | 운영 대화 | 7 | 야외필드 검수 · 선택 `crystal-cut` |
| 묵은 과수원 | 운영 대화 | 7 | 야외필드 검수 · 선택 `old-orchard` |
| 등불 숲 | 운영 대화 | 7 | 야외필드 검수 · 선택 `lantern-wood` |
| 조약돌 물가 | 운영 대화 | 7 | 야외필드 검수 · 선택 `pebble-shore` |
| 은빛 습지 | 운영 대화 | 7 | 야외필드 검수 · 선택 `silver-marsh` |
| 이삭바람길 | 운영 대화 | 7 | 야외필드 검수 · 선택 `windrow-road` |
| 깨진 채석장 | 운영 대화 | 7 | 야외필드 검수 · 선택 `broken-quarry` |
| 새벽 전망대 | 운영 대화 | 7 | 야외필드 검수 · 선택 `dawn-overlook` |
| 곡창들 | 운영 대화 | 7 | 야외필드 검수 · 선택 `granary-flats` |
| 이끼 공터 | 운영 대화 | 7 | 야외필드 검수 · 선택 `moss-clearing` |
| 갈대 여울 | 운영 대화 | 7 | 야외필드 검수 · 선택 `reed-crossing` |
| 옛 경계문터 | 운영 대화 | 7 | 야외필드 검수 · 선택 `old-boundary-gate` |
| 디자인 시스템 | 운영 대화 | 4 | 게임 디자인 시스템 · 디자인 시스템 |
| 전투 레이아웃 | 운영 대화 | 4 | 게임 전장 검수 · 샘플 계단 정원 전장 미리보기 · 5×4 타일 |

문서별 4개 경로는 게시 원본 HTML, review 메뉴 ID, tool 메뉴 ID, static-review 직접 메뉴다. 지도별 7개 경로는 게시 원본 HTML, review 메뉴 ID, 게시 분류·통합 분류의 tool 메뉴 ID, frame 경로, 도시·필드 화면 직접 주소, 지도 종류를 지정한 복구 주소다. 이슬온에는 이전 통합 지도 ID의 세 가지 주소도 포함했다.

최초 검수 번들과 새 게시 번들에서 두 문서를 모두 확인했다. 회귀 검사에서는 같은 서버의 등록 목록을 다른 번들 식별자로 교체하고, 메뉴의 새 문서 연결과 locale 전달을 확인했다. 단일 포트 라우팅·검수 런타임·번들 회귀 검사 23개가 통과했다.

대표 렌더 재검에서 두 배율 모두 전장 문서가 샘플 계단 정원 5×4 타일의 렌더 완료를 표시했고, 곡온벌은 건물 16개의 공용 마을 렌더러를 표시했다. 최초에는 갈대 여울에서 지도 데이터가 HTTP 500을 반환했고 돌온재에서 시간이 초과됐다. 후속 재검에서는 두 배율 모두 갈대 여울의 필드 렌더와 돌온재의 건물 17개 표시 및 시점 컨트롤 활성화를 확인했다.

Antigravity의 기존 ‘UI 검수 세션’이 문서 캡처 4장에서 디자인 시스템과 전장 타일·유닛을 식별했다. 200% 지도 캡처에서는 곡온벌의 활성 컨트롤과 갈대 여울의 로딩 실패·비활성 컨트롤을 확인했다. 곡온벌의 캔버스는 첫 화면 아래에 있었다.

### 지도 로딩과 오류 복구

돌온재의 버전 지정 빌보드 URL에서 누락된 `versions/` 경로를 복구하고, 해당 이미지의 실제 HTTP 응답과 등록 SHA-256 일치를 확인했다. 안개 호수(`mist-lake`)에는 안개 시트가 있었지만 지도 응답에 정렬 정보가 빠져 있었다. 지형 이펙트가 있는 필드의 응답에 등록된 이펙트 카탈로그의 정렬값을 포함했다. 안개 호수는 기본·200%에서 필드 렌더 완료와 지도 컨트롤 활성화를 확인했다. Antigravity의 기존 UI 검수 세션에서도 두 배율의 실제 캔버스에서 지형과 반투명 안개층을 식별했다.

같은 관리 GUI의 검수 탭에서만 지도 데이터 HTTP 503, 빌보드 이미지 연결 실패, 지도 요청 30초 무응답을 각각 재현했다. 기본·200% 모두 지도 제목 아래에서 서버 오류 문구, 실패한 이미지 주소 또는 시간이 초과된 단계와 경로를 읽을 수 있었다. 오류 안내와 복구 동작이 첫 화면 안에 표시됐고 긴 이미지 주소도 줄바꿈됐다. 요청 제한을 해제하고 ‘다시 불러오기’를 누르면 같은 탭에서 돌온재가 다시 열렸다.

## 최종 검수 범위

| 검수 단위 | 결과 |
|---|---|
| 독립 진입 주소 | 470개. 게시 ID, 카탈로그의 직접 주소, 원본 HTML, 이전 메뉴와 종료 경로 포함 |
| 실제 브라우저 표시 | 418개 주소를 기본 배율·200%에서 실측. 오연결된 응답 화면 포함 |
| 대화 패널 | 32개를 두 배율에서 실측. 이력 탐색 패널에서는 서비스 36개를 별도로 선택 |
| 목적 화면 접근 차단 | 최초 조사에서 오연결 42개, HTTP 404 12개. 이후 구버전 문서 주소와 메뉴 ID 4개가 오연결에서 404로 변경 |
| 종료 응답 | 40개 주소가 HTTP 410을 반환 |
| 제목·가로 넘침 불일치 | 독립 주소 246개. 같은 화면의 별칭 포함. 제목 24px 244개, Agent Hub 가로 넘침 2개 |
| 이력 카드 불일치 | 대화 패널의 이미지·효과음 이력에서 간격 9.6px 확인. MiniMax 이미지의 다음 버튼은 두 배율에서 목록 아래에 표시 |

렌더 실패, 데이터가 없는 상태와 실제 쓰기가 필요한 조작은 통과로 집계하지 않았다. 아래 집계는 주소·패널·상태별 측정 단위를 유지한다.

[우선 개선 목록](#등록-목록-대조와-우선순위) · [지도 재검 집계](#지도-재검-집계) · [독립 이력과 대화 패널 비교](#독립-이력과-대화-패널의-차이)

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

게시 원본·게이트웨이 별칭·종료 주소까지 포함한 조사 대상은 독립 주소 470개와 대화 패널 32개다. 독립 주소 중 두 배율에서 응답 화면이 표시된 곳은 418개다. 종료 응답 40개, 정적 검수·이전 도구의 404 응답 12개를 별도 확인했다. 두 게시 버전과 지도 원본 주소를 포함해 목적 화면이 운영 대화로 바뀐 경로는 42개다.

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
| map-review-stonewarm | 지도 검수 화면을 불러오지 못했습니다. | 지도 검수 화면을 불러오지 못했습니다. |
| map-review-grainstead | 게임 공용 마을 렌더러 · 내부 해상도 2배 · 건물 16개 · 고정 시점 | 게임 공용 마을 렌더러 · 내부 해상도 2배 · 건물 16개 · 고정 시점 |
| map-review-saltford | 지도 검수 화면을 불러오지 못했습니다. | 지도 검수 화면을 불러오지 못했습니다. |
| map-review-grove | 지도 검수 화면을 불러오지 못했습니다. | 지도 검수 화면을 불러오지 못했습니다. |
| map-review-meadow | 지도 검수 화면을 불러오지 못했습니다. | 지도 검수 화면을 불러오지 못했습니다. |
| map-review-ash-edge | 지도 검수 화면을 불러오지 못했습니다. | 지도 검수 화면을 불러오지 못했습니다. |
| map-review-dry-creek | 지도 검수 화면을 불러오지 못했습니다. | 지도 검수 화면을 불러오지 못했습니다. |
| map-review-mist-lake | 지도 검수 화면을 불러오지 못했습니다. | 지도 검수 화면을 불러오지 못했습니다. |
| map-review-salt-flat | 게임 공용 필드 렌더러 · 내부 해상도 2배 · 높이 단위 10px · 타일 80×40 · 빌보드 0.5배 · 결계 높이 7.5px · 고정 시점 | 지도 검수 화면을 불러오지 못했습니다. |
| map-review-boar-ridge | 게임 공용 필드 렌더러 · 내부 해상도 2배 · 높이 단위 10px · 타일 80×40 · 빌보드 0.5배 · 결계 높이 7.5px · 고정 시점 | 지도 검수 화면을 불러오지 못했습니다. |
| map-review-brine-bank | 게임 공용 필드 렌더러 · 내부 해상도 2배 · 높이 단위 10px · 타일 80×40 · 빌보드 0.5배 · 결계 높이 7.5px · 고정 시점 | 지도 검수 화면을 불러오지 못했습니다. |
| map-review-mill-ridge | 지도 검수 화면을 불러오지 못했습니다. | 지도 검수 화면을 불러오지 못했습니다. |
| map-review-root-trail | 지도 검수 화면을 불러오지 못했습니다. | 지도 검수 화면을 불러오지 못했습니다. |
| map-review-wind-hills | 지도 검수 화면을 불러오지 못했습니다. | 지도 검수 화면을 불러오지 못했습니다. |
| map-review-cinder-path | 지도 검수 화면을 불러오지 못했습니다. | 지도 검수 화면을 불러오지 못했습니다. |
| map-review-clover-bank | 지도 검수 화면을 불러오지 못했습니다. | 지도 검수 화면을 불러오지 못했습니다. |
| map-review-crystal-cut | 지도 검수 화면을 불러오지 못했습니다. | 지도 검수 화면을 불러오지 못했습니다. |
| map-review-old-orchard | 지도 검수 화면을 불러오지 못했습니다. | 지도 검수 화면을 불러오지 못했습니다. |
| map-review-lantern-wood | 지도 검수 화면을 불러오지 못했습니다. | 지도 검수 화면을 불러오지 못했습니다. |
| map-review-pebble-shore | 지도 검수 화면을 불러오지 못했습니다. | 지도 검수 화면을 불러오지 못했습니다. |
| map-review-silver-marsh | 지도 검수 화면을 불러오지 못했습니다. | 지도 검수 화면을 불러오지 못했습니다. |
| map-review-windrow-road | 지도 검수 화면을 불러오지 못했습니다. | 지도 검수 화면을 불러오지 못했습니다. |
| map-review-broken-quarry | 지도 검수 화면을 불러오지 못했습니다. | 지도 검수 화면을 불러오지 못했습니다. |
| map-review-dawn-overlook | 지도 검수 화면을 불러오지 못했습니다. | 지도 검수 화면을 불러오지 못했습니다. |
| map-review-granary-flats | 지도 검수 화면을 불러오지 못했습니다. | 게임 공용 필드 렌더러 · 내부 해상도 2배 · 높이 단위 10px · 타일 80×40 · 빌보드 0.5배 · 결계 높이 7.5px · 고정 시점 |
| map-review-moss-clearing | 지도 검수 화면을 불러오지 못했습니다. | 게임 공용 필드 렌더러 · 내부 해상도 2배 · 높이 단위 10px · 타일 80×40 · 빌보드 0.5배 · 결계 높이 7.5px · 고정 시점 |
| map-review-reed-crossing | 지도 검수 화면을 불러오지 못했습니다. | 게임 공용 필드 렌더러 · 내부 해상도 2배 · 높이 단위 10px · 타일 80×40 · 빌보드 0.5배 · 결계 높이 7.5px · 고정 시점 |
| map-review-old-boundary-gate | 지도 검수 화면을 불러오지 못했습니다. | 게임 공용 필드 렌더러 · 내부 해상도 2배 · 높이 단위 10px · 타일 80×40 · 빌보드 0.5배 · 결계 높이 7.5px · 고정 시점 |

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
| agent-hub | /?tool=agent-hub&category=writer-agent | 200 | /management/frame/agent-hub/ | 18px / 638px / A | 18px / 1089px / A |
| sfx-dasheng-audiogen | /?tool=sfx-dasheng-audiogen&category=sound-management | 200 | /management/frame/sfx-dasheng-audiogen/ | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY |
| dwpose-generator | /?tool=dwpose-generator&category=animation-tool | 200 | /management/frame/dwpose-generator/ | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY |
| music-heartmula | /?tool=music-heartmula&category=sound-management | 200 | /management/frame/music-heartmula/ | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY |
| kimodo-generator | /?tool=kimodo-generator&category=animation-tool | 200 | /management/frame/kimodo-generator/ | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY |
| minimax-h3-i2v-generator | /?tool=minimax-h3-i2v-generator&category=animation-tool | 200 | /management/frame/minimax-h3-i2v-generator/ | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY |
| minimax-h3-ref2va-generator | /?tool=minimax-h3-ref2va-generator&category=animation-tool | 200 | /management/frame/minimax-h3-ref2va-generator/ | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY |
| minimax-h3-building-generator | /?tool=minimax-h3-building-generator&category=image-generation | 200 | /management/frame/minimax-h3-building-generator/ | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY |
| minimax-h3-mannequin-generator | /?tool=minimax-h3-mannequin-generator&category=image-generation | 200 | /management/frame/minimax-h3-mannequin-generator/ | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY |
| minimax-h3-billboard-generator | /?tool=minimax-h3-billboard-generator&category=image-generation | 200 | /management/frame/minimax-h3-billboard-generator/ | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY |
| minimax-h3-prop-generator | /?tool=minimax-h3-prop-generator&category=image-generation | 200 | /management/frame/minimax-h3-prop-generator/ | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY |
| minimax-h3-vegetation-generator | /?tool=minimax-h3-vegetation-generator&category=image-generation | 200 | /management/frame/minimax-h3-vegetation-generator/ | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY |
| minimax-h3-seamless-generator | /?tool=minimax-h3-seamless-generator&category=image-generation | 200 | /management/frame/minimax-h3-seamless-generator/ | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY |
| minimax-h3-image-generator | /?tool=minimax-h3-image-generator&category=image-generation | 200 | /management/frame/minimax-h3-image-generator/ | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY |
| minimax-h3-character-generator | /?tool=minimax-h3-character-generator&category=image-generation | 200 | /management/frame/minimax-h3-character-generator/ | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY |
| minimax-h3-expression-generator | /?tool=minimax-h3-expression-generator&category=image-generation | 200 | /management/frame/minimax-h3-expression-generator/ | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY |
| wan22-animate2-generator | /?tool=wan22-animate2-generator&category=animation-tool | 200 | /management/frame/wan22-animate2-generator/ | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY |
| wan22-fun-control-generator | /?tool=wan22-fun-control-generator&category=animation-tool | 200 | /management/frame/wan22-fun-control-generator/ | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY |
| wan22-i2v-generator | /?tool=wan22-i2v-generator&category=animation-tool | 200 | /management/frame/wan22-i2v-generator/ | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY |
| wan22-vace-generator | /?tool=wan22-vace-generator&category=animation-tool | 200 | /management/frame/wan22-vace-generator/ | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY |
| map-review-reed-crossing | /?tool=map-review-reed-crossing&category=map-review | 200 | /management/assistant/field-map/?map=reed-crossing&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| map-review-reedhaven | /?tool=map-review-reedhaven&category=map-review | 200 | /management/assistant/town-map/?map=reedhaven&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| animation-21 | /?tool=animation-21&category=animation-tool | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.reed-crawler.attack | 24px / 0px / A | 24px / 0px / A |
| animation-36 | /?tool=animation-36&category=animation-tool | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.reed-crawler.idle | 24px / 0px / A | 24px / 0px / A |
| map-review-boar-ridge | /?tool=map-review-boar-ridge&category=map-review | 200 | /management/assistant/field-map/?map=boar-ridge&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| building-editor | /?tool=building-editor&category=map-review | 200 | /management/frame/building-editor/ | 24px / 0px / A | 24px / 0px / A |
| map-review-crystal-cut | /?tool=map-review-crystal-cut&category=map-review | 200 | /management/assistant/field-map/?map=crystal-cut&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| animation-14 | /?tool=animation-14&category=animation-tool | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.crystal-lizard.attack | 24px / 0px / A | 24px / 0px / A |
| animation-29 | /?tool=animation-29&category=animation-tool | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.crystal-lizard.idle | 24px / 0px / A | 24px / 0px / A |
| animation-17 | /?tool=animation-17&category=animation-tool | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.giant.attack | 24px / 0px / A | 24px / 0px / A |
| animation-32 | /?tool=animation-32&category=animation-tool | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.giant.idle | 24px / 0px / A | 24px / 0px / A |
| map-review-grainstead | /?tool=map-review-grainstead&category=map-review | 200 | /management/assistant/town-map/?map=grainstead&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| map-review-granary-flats | /?tool=map-review-granary-flats&category=map-review | 200 | /management/assistant/field-map/?map=granary-flats&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| asset-editor | /?tool=asset-editor&category=map-review | 200 | /management/frame/asset-editor/ | 24px / 0px / A | 24px / 0px / A |
| animation-1 | /?tool=animation-1&category=animation-tool | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool | 24px / 0px / A | 24px / 0px / A |
| map-review-broken-quarry | /?tool=map-review-broken-quarry&category=map-review | 200 | /management/assistant/field-map/?map=broken-quarry&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| animation-12 | /?tool=animation-12&category=animation-tool | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.beast.attack | 24px / 0px / A | 24px / 0px / A |
| animation-27 | /?tool=animation-27&category=animation-tool | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.beast.idle | 24px / 0px / A | 24px / 0px / A |
| animation-25 | /?tool=animation-25&category=animation-tool | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.stone-crab.attack | 24px / 0px / A | 24px / 0px / A |
| animation-40 | /?tool=animation-40&category=animation-tool | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.stone-crab.idle | 24px / 0px / A | 24px / 0px / A |
| map-review-stonewarm | /?tool=map-review-stonewarm&category=map-review | 200 | /management/assistant/town-map/?map=stonewarm&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| animation-16 | /?tool=animation-16&category=animation-tool | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.field-rabbit.attack | 24px / 0px / A | 24px / 0px / A |
| animation-31 | /?tool=animation-31&category=animation-tool | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.field-rabbit.idle | 24px / 0px / A | 24px / 0px / A |
| map-review-lantern-wood | /?tool=map-review-lantern-wood&category=map-review | 200 | /management/assistant/field-map/?map=lantern-wood&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| animation-18 | /?tool=animation-18&category=animation-tool | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.lantern-moth.attack | 24px / 0px / A | 24px / 0px / A |
| animation-33 | /?tool=animation-33&category=animation-tool | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.lantern-moth.idle | 24px / 0px / A | 24px / 0px / A |
| animation-22 | /?tool=animation-22&category=animation-tool | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.ridge-boar.attack | 24px / 0px / A | 24px / 0px / A |
| animation-37 | /?tool=animation-37&category=animation-tool | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.ridge-boar.idle | 24px / 0px / A | 24px / 0px / A |
| ui-a3b61d8cded87c7f-design-system | /?tool=ui-a3b61d8cded87c7f-design-system&category=game-ui | 200 | /management/frame/hermes-agent/ | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON |
| map-review-dry-creek | /?tool=map-review-dry-creek&category=map-review | 200 | /management/assistant/field-map/?map=dry-creek&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| map-review-mill-ridge | /?tool=map-review-mill-ridge&category=map-review | 200 | /management/assistant/field-map/?map=mill-ridge&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| model-management | /?tool=model-management&category=model-management | 200 | /management/frame/model-management/ | 18px / 0px / A | 18px / 0px / A |
| animation-23 | /?tool=animation-23&category=animation-tool | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.sand-scorpion.attack | 24px / 0px / A | 24px / 0px / A |
| animation-38 | /?tool=animation-38&category=animation-tool | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.sand-scorpion.idle | 24px / 0px / A | 24px / 0px / A |
| map-review-old-orchard | /?tool=map-review-old-orchard&category=map-review | 200 | /management/assistant/field-map/?map=old-orchard&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| animation-19 | /?tool=animation-19&category=animation-tool | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.mist-frog.attack | 24px / 0px / A | 24px / 0px / A |
| animation-34 | /?tool=animation-34&category=animation-tool | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.mist-frog.idle | 24px / 0px / A | 24px / 0px / A |
| map-review-wind-hills | /?tool=map-review-wind-hills&category=map-review | 200 | /management/assistant/field-map/?map=wind-hills&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| effect-editor | /?tool=effect-editor&category=map-review | 200 | /management/frame/effect-editor/ | 24px / 0px / A | 24px / 0px / A |
| animation-15 | /?tool=animation-15&category=animation-tool | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.ember-hedgehog.attack | 24px / 0px / A | 24px / 0px / A |
| animation-30 | /?tool=animation-30&category=animation-tool | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.ember-hedgehog.idle | 24px / 0px / A | 24px / 0px / A |
| map-review-root-trail | /?tool=map-review-root-trail&category=map-review | 200 | /management/assistant/field-map/?map=root-trail&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| map-review-dawn-overlook | /?tool=map-review-dawn-overlook&category=map-review | 200 | /management/assistant/field-map/?map=dawn-overlook&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| map-review-saltford | /?tool=map-review-saltford&category=map-review | 200 | /management/assistant/town-map/?map=saltford&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| animation-13 | /?tool=animation-13&category=animation-tool | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.crystal-bat.attack | 24px / 0px / A | 24px / 0px / A |
| animation-28 | /?tool=animation-28&category=animation-tool | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.crystal-bat.idle | 24px / 0px / A | 24px / 0px / A |
| sprite-sheet-editor | /?tool=sprite-sheet-editor&category=animation-tool | 200 | /management/frame/sprite-sheet-editor/ | 24px / 0px / A | 24px / 0px / A |
| animation-24 | /?tool=animation-24&category=animation-tool | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.slime.attack | 24px / 0px / A | 24px / 0px / A |
| animation-39 | /?tool=animation-39&category=animation-tool | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.slime.idle | 24px / 0px / A | 24px / 0px / A |
| map-review-cinder-path | /?tool=map-review-cinder-path&category=map-review | 200 | /management/assistant/field-map/?map=cinder-path&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| map-review-mist-lake | /?tool=map-review-mist-lake&category=map-review | 200 | /management/assistant/field-map/?map=mist-lake&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| animation-8 | /?tool=animation-8&category=animation-tool | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool | 24px / 0px / A | 24px / 0px / A |
| map-review-old-boundary-gate | /?tool=map-review-old-boundary-gate&category=map-review | 200 | /management/assistant/field-map/?map=old-boundary-gate&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| world-map | /?tool=world-map&category=map-review | 200 | /management/frame/world-map/ | 18px / 0px / A | 18px / 0px / A |
| animation-41 | /?tool=animation-41&category=animation-tool | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Ascenery.waypoint.guide | 24px / 0px / A | 24px / 0px / A |
| map-review-silver-marsh | /?tool=map-review-silver-marsh&category=map-review | 200 | /management/assistant/field-map/?map=silver-marsh&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| map-review-moss-clearing | /?tool=map-review-moss-clearing&category=map-review | 200 | /management/assistant/field-map/?map=moss-clearing&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| animation-20 | /?tool=animation-20&category=animation-tool | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.moss-turtle.attack | 24px / 0px / A | 24px / 0px / A |
| animation-35 | /?tool=animation-35&category=animation-tool | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.moss-turtle.idle | 24px / 0px / A | 24px / 0px / A |
| map-review-windrow-road | /?tool=map-review-windrow-road&category=map-review | 200 | /management/assistant/field-map/?map=windrow-road&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| map-review-meadow | /?tool=map-review-meadow&category=map-review | 200 | /management/assistant/field-map/?map=meadow&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| map-review-iseulon | /?tool=map-review-iseulon&category=map-review | 200 | /management/assistant/town-map/?map=iseulon&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| map-review-ash-edge | /?tool=map-review-ash-edge&category=map-review | 200 | /management/assistant/field-map/?map=ash-edge&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| animation-11 | /?tool=animation-11&category=animation-tool | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.ash-fox.attack | 24px / 0px / A | 24px / 0px / A |
| animation-26 | /?tool=animation-26&category=animation-tool | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.ash-fox.idle | 24px / 0px / A | 24px / 0px / A |
| ui-a3b61d8cded87c7f-battlefield-layout | /?tool=ui-a3b61d8cded87c7f-battlefield-layout&category=game-ui | 200 | /management/frame/hermes-agent/ | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON |
| map-review-pebble-shore | /?tool=map-review-pebble-shore&category=map-review | 200 | /management/assistant/field-map/?map=pebble-shore&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| map-review-brine-bank | /?tool=map-review-brine-bank&category=map-review | 200 | /management/assistant/field-map/?map=brine-bank&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| map-review-clover-bank | /?tool=map-review-clover-bank&category=map-review | 200 | /management/assistant/field-map/?map=clover-bank&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| map-review-grove | /?tool=map-review-grove&category=map-review | 200 | /management/assistant/field-map/?map=grove&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| prompt-translation | /?tool=prompt-translation&category=writer-agent | 200 | /management/frame/prompt-translation/ | 18px / 0px / SUMMARY | 18px / 0px / SUMMARY |
| hermes-agent | /?tool=hermes-agent&category=writer-agent | 200 | /management/frame/hermes-agent/?category=writer-agent | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON |
| writer-agent | /?tool=writer-agent&category=writer-agent | 200 | /management/frame/writer-agent/ | 18px / 0px / BUTTON | 18px / 0px / BUTTON |
| map-review-salt-flat | /?tool=map-review-salt-flat&category=map-review | 200 | /management/assistant/field-map/?map=salt-flat&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| 이전 ID → map-review-iseulon | /management/?tool=map-review | 200 | /management/assistant/field-map/ | 24px / 0px / A | 24px / 0px / A |
| 이전 ID → animation-1 | /management/?tool=animation-2 | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool | 24px / 0px / A | 24px / 0px / A |
| 이전 ID → animation-1 | /management/?tool=animation-3 | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool | 24px / 0px / A | 24px / 0px / A |
| 이전 지형 검수 링크 | /?tool=map-review-meadow&category=field-map-review | 200 | /management/assistant/field-map/?map=meadow&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| ui-a3b61d8cded87c7f-design-system | /management/frame/static-review/?review=ui-a3b61d8cded87c7f-design-system | 200 | /management/frame/hermes-agent/ | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON |
| ui-a3b61d8cded87c7f-battlefield-layout | /management/frame/static-review/?review=ui-a3b61d8cded87c7f-battlefield-layout | 200 | /management/frame/hermes-agent/ | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON |
| 이전 도구 ID pose-transfer-generator | /?tool=pose-transfer-generator | 410 | / | 종료 | 종료 |
| 이전 도구 ID hy-motion-generator | /?tool=hy-motion-generator | 410 | / | 종료 | 종료 |
| 이전 도구 ID momask-generator | /?tool=momask-generator | 404 | /management/ | HTTP 404 | HTTP 404 |
| 이전 도구 ID character-animation | /?tool=character-animation | 404 | /management/ | HTTP 404 | HTTP 404 |
| 이전 도구 ID character-review | /?tool=character-review | 410 | / | 종료 | 종료 |
| 이전 도구 ID sprite-editor | /?tool=sprite-editor | 404 | /management/ | HTTP 404 | HTTP 404 |
| 이전 도구 ID image-generator | /?tool=image-generator | 404 | /management/ | HTTP 404 | HTTP 404 |
| 이전 도구 ID three-reference-generator | /?tool=three-reference-generator | 404 | /management/ | HTTP 404 | HTTP 404 |
| 이전 도구 ID floor-tile-generator | /?tool=floor-tile-generator | 404 | /management/ | HTTP 404 | HTTP 404 |
| 이전 도구 ID seamless-tile-generator | /?tool=seamless-tile-generator | 404 | /management/ | HTTP 404 | HTTP 404 |
| 이전 도구 ID animation-separation | /?tool=animation-separation | 410 | / | 종료 | 종료 |
| 이전 도구 ID anny-attribute-renderer | /?tool=anny-attribute-renderer | 410 | / | 종료 | 종료 |
| 이전 도구 ID anny-attributes | /?tool=anny-attributes | 410 | / | 종료 | 종료 |
| 이전 도구 ID anny-landmarks | /?tool=anny-landmarks | 410 | / | 종료 | 종료 |
| 이전 도구 ID hermes-direct | /?tool=hermes-direct | 200 | /management/frame/hermes-agent/?panel=capabilities | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON |
| 이전 도구 ID mock-animate-validation | /?tool=mock-animate-validation | 404 | /management/ | HTTP 404 | HTTP 404 |
| 이전 도구 ID mock-dwpose-validation | /?tool=mock-dwpose-validation | 404 | /management/ | HTTP 404 | HTTP 404 |
| 이전 도구 ID mock-progress-validation | /?tool=mock-progress-validation | 404 | /management/ | HTTP 404 | HTTP 404 |
| 이전 도구 ID operations-history | /?tool=operations-history | 200 | /management/frame/hermes-agent/?panel=jobs | 17.92px / 0px / BUTTON | 17.92px / 0px / BUTTON |
| 이전 도구 ID outfit-transfer-generator | /?tool=outfit-transfer-generator | 410 | / | 종료 | 종료 |
| 이전 도구 ID sprite-editor-v2 | /?tool=sprite-editor-v2 | 404 | /management/ | HTTP 404 | HTTP 404 |
| 이전 도구 ID wan22-animate-generator | /?tool=wan22-animate-generator | 410 | / | 종료 | 종료 |
| 이전 서비스 루트 | /pose-transfer/ | 410 | /pose-transfer/ | 종료 | 종료 |
| 이전 서비스 루트 | /hy-motion-generator/ | 410 | /hy-motion-generator/ | 종료 | 종료 |
| 이전 서비스 루트 | /momask-generator/ | 410 | /momask-generator/ | 종료 | 종료 |
| 이전 서비스 루트 | /character-animation/ | 410 | /character-animation/ | 종료 | 종료 |
| 이전 서비스 루트 | /character-animation/sprite-editor/ | 410 | /character-animation/sprite-editor/ | 종료 | 종료 |
| 이전 서비스 루트 | /image-generation/ | 410 | /image-generation/ | 종료 | 종료 |
| 이전 서비스 루트 | /image-generation-2511/ | 410 | /image-generation-2511/ | 종료 | 종료 |
| 이전 서비스 루트 | /floor-tile-generator/ | 410 | /floor-tile-generator/ | 종료 | 종료 |
| 이전 서비스 루트 | /seamless-tile-generator/ | 410 | /seamless-tile-generator/ | 종료 | 종료 |
| 이전 서비스 루트 | /animation-separation/ | 410 | /animation-separation/ | 종료 | 종료 |
| 이전 서비스 루트 | /outfit-transfer/ | 410 | /outfit-transfer/ | 종료 | 종료 |
| 동적 카탈로그 map-review-reed-crossing | /management/frame/map-review/?map=reed-crossing&townPage=1 | 200 | /management/assistant/field-map/?map=reed-crossing&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 map-review-reedhaven | /management/frame/map-review/?map=reedhaven&townPage=1 | 200 | /management/assistant/town-map/?map=reedhaven&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 animation-21 | /management/frame/static-review/?review=animation-21 | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.reed-crawler.attack | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 animation-36 | /management/frame/static-review/?review=animation-36 | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.reed-crawler.idle | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 map-review-boar-ridge | /management/frame/map-review/?map=boar-ridge&townPage=1 | 200 | /management/assistant/field-map/?map=boar-ridge&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 map-review-crystal-cut | /management/frame/map-review/?map=crystal-cut&townPage=1 | 200 | /management/assistant/field-map/?map=crystal-cut&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 animation-14 | /management/frame/static-review/?review=animation-14 | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.crystal-lizard.attack | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 animation-29 | /management/frame/static-review/?review=animation-29 | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.crystal-lizard.idle | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 animation-17 | /management/frame/static-review/?review=animation-17 | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.giant.attack | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 animation-32 | /management/frame/static-review/?review=animation-32 | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.giant.idle | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 map-review-grainstead | /management/frame/map-review/?map=grainstead&townPage=1 | 200 | /management/assistant/town-map/?map=grainstead&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 map-review-granary-flats | /management/frame/map-review/?map=granary-flats&townPage=1 | 200 | /management/assistant/field-map/?map=granary-flats&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 animation-1 | /management/frame/static-review/?review=animation-1 | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 map-review-broken-quarry | /management/frame/map-review/?map=broken-quarry&townPage=1 | 200 | /management/assistant/field-map/?map=broken-quarry&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 animation-12 | /management/frame/static-review/?review=animation-12 | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.beast.attack | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 animation-27 | /management/frame/static-review/?review=animation-27 | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.beast.idle | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 animation-25 | /management/frame/static-review/?review=animation-25 | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.stone-crab.attack | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 animation-40 | /management/frame/static-review/?review=animation-40 | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.stone-crab.idle | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 map-review-stonewarm | /management/frame/map-review/?map=stonewarm&townPage=1 | 200 | /management/assistant/town-map/?map=stonewarm&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 animation-16 | /management/frame/static-review/?review=animation-16 | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.field-rabbit.attack | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 animation-31 | /management/frame/static-review/?review=animation-31 | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.field-rabbit.idle | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 map-review-lantern-wood | /management/frame/map-review/?map=lantern-wood&townPage=1 | 200 | /management/assistant/field-map/?map=lantern-wood&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 animation-18 | /management/frame/static-review/?review=animation-18 | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.lantern-moth.attack | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 animation-33 | /management/frame/static-review/?review=animation-33 | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.lantern-moth.idle | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 animation-22 | /management/frame/static-review/?review=animation-22 | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.ridge-boar.attack | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 animation-37 | /management/frame/static-review/?review=animation-37 | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.ridge-boar.idle | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 map-review-dry-creek | /management/frame/map-review/?map=dry-creek&townPage=1 | 200 | /management/assistant/field-map/?map=dry-creek&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 map-review-mill-ridge | /management/frame/map-review/?map=mill-ridge&townPage=1 | 200 | /management/assistant/field-map/?map=mill-ridge&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 animation-23 | /management/frame/static-review/?review=animation-23 | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.sand-scorpion.attack | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 animation-38 | /management/frame/static-review/?review=animation-38 | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.sand-scorpion.idle | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 map-review-old-orchard | /management/frame/map-review/?map=old-orchard&townPage=1 | 200 | /management/assistant/field-map/?map=old-orchard&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 animation-19 | /management/frame/static-review/?review=animation-19 | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.mist-frog.attack | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 animation-34 | /management/frame/static-review/?review=animation-34 | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.mist-frog.idle | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 map-review-wind-hills | /management/frame/map-review/?map=wind-hills&townPage=1 | 200 | /management/assistant/field-map/?map=wind-hills&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 animation-15 | /management/frame/static-review/?review=animation-15 | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.ember-hedgehog.attack | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 animation-30 | /management/frame/static-review/?review=animation-30 | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.ember-hedgehog.idle | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 map-review-root-trail | /management/frame/map-review/?map=root-trail&townPage=1 | 200 | /management/assistant/field-map/?map=root-trail&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 map-review-dawn-overlook | /management/frame/map-review/?map=dawn-overlook&townPage=1 | 200 | /management/assistant/field-map/?map=dawn-overlook&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 map-review-saltford | /management/frame/map-review/?map=saltford&townPage=1 | 200 | /management/assistant/town-map/?map=saltford&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 animation-13 | /management/frame/static-review/?review=animation-13 | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.crystal-bat.attack | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 animation-28 | /management/frame/static-review/?review=animation-28 | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.crystal-bat.idle | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 animation-24 | /management/frame/static-review/?review=animation-24 | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.slime.attack | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 animation-39 | /management/frame/static-review/?review=animation-39 | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.slime.idle | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 map-review-cinder-path | /management/frame/map-review/?map=cinder-path&townPage=1 | 200 | /management/assistant/field-map/?map=cinder-path&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 map-review-mist-lake | /management/frame/map-review/?map=mist-lake&townPage=1 | 200 | /management/assistant/field-map/?map=mist-lake&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 animation-8 | /management/frame/static-review/?review=animation-8 | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 map-review-old-boundary-gate | /management/frame/map-review/?map=old-boundary-gate&townPage=1 | 200 | /management/assistant/field-map/?map=old-boundary-gate&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 animation-41 | /management/frame/static-review/?review=animation-41 | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Ascenery.waypoint.guide | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 map-review-silver-marsh | /management/frame/map-review/?map=silver-marsh&townPage=1 | 200 | /management/assistant/field-map/?map=silver-marsh&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 map-review-moss-clearing | /management/frame/map-review/?map=moss-clearing&townPage=1 | 200 | /management/assistant/field-map/?map=moss-clearing&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 animation-20 | /management/frame/static-review/?review=animation-20 | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.moss-turtle.attack | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 animation-35 | /management/frame/static-review/?review=animation-35 | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.moss-turtle.idle | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 map-review-windrow-road | /management/frame/map-review/?map=windrow-road&townPage=1 | 200 | /management/assistant/field-map/?map=windrow-road&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 map-review-meadow | /management/frame/map-review/?map=meadow&townPage=1 | 200 | /management/assistant/field-map/?map=meadow&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 map-review-ash-edge | /management/frame/map-review/?map=ash-edge&townPage=1 | 200 | /management/assistant/field-map/?map=ash-edge&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 animation-11 | /management/frame/static-review/?review=animation-11 | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.ash-fox.attack | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 animation-26 | /management/frame/static-review/?review=animation-26 | 200 | /management/frame/sprite-sheet-editor/?tool=sprite-sheet-editor&category=animation-tool&action=asset%3Amonster.ash-fox.idle | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 map-review-pebble-shore | /management/frame/map-review/?map=pebble-shore&townPage=1 | 200 | /management/assistant/field-map/?map=pebble-shore&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 map-review-brine-bank | /management/frame/map-review/?map=brine-bank&townPage=1 | 200 | /management/assistant/field-map/?map=brine-bank&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 map-review-clover-bank | /management/frame/map-review/?map=clover-bank&townPage=1 | 200 | /management/assistant/field-map/?map=clover-bank&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 map-review-grove | /management/frame/map-review/?map=grove&townPage=1 | 200 | /management/assistant/field-map/?map=grove&townPage=1 | 24px / 0px / A | 24px / 0px / A |
| 동적 카탈로그 map-review-salt-flat | /management/frame/map-review/?map=salt-flat&townPage=1 | 200 | /management/assistant/field-map/?map=salt-flat&townPage=1 | 24px / 0px / A | 24px / 0px / A |

## 운영 대화 조건부 화면

기존 대화에서 검색 결과 0건 안내를 확인했고 검색을 초기화하면 입력란으로 초점이 복귀했다. 확인한 기존 대화에는 저장 접수폼 링크, 도구 실행 결과 열기 버튼, 대기 요청 편집 행이 없었다. 해당 UI의 실제 데이터 상태는 미검증이다. 보관된 대화의 복구·삭제와 메시지 발송은 수행하지 않았다.

## 기능별 후속 검증

모델 관리에서 일치하지 않는 검색어를 입력한 뒤 검색 지우기를 키보드로 실행했다. 두 배율 모두 등록 모델 23개와 이전 선택 항목이 다시 표시됐고 초점은 검색 입력으로 돌아왔다. 프롬프트 번역에서는 용어 형식 오류 시 해당 입력란으로 초점이 이동했다. 용어를 수정하면 요청 확인 화면이 열렸고 입력 폼은 잠겼다. 확인 화면의 가로 넘침은 0px였다. 번역 작업은 접수하지 않았다.

Antigravity에서 두 화면의 기본 배율과 200% 캡처를 확인했다. 보이는 범위에서 겹침은 없었다. 200% 모델 목록은 첫 행만 시작점에 보였고, 번역 화면은 바로 이동과 모델 준비가 첫 화면 대부분을 차지했다. 번역 입력과 모델 목록의 하단 조작은 각 화면으로 이동해 별도로 검증했다.

소금여울 도시 지도는 200%에서 새로 열어 진행 문구가 끝날 때까지 기다렸을 때 시간 초과 안내와 새 탭 재시도 링크를 표시했다. 당시 선택값은 saltford였고 캔버스에 키보드 초점이 들어갔다. 이 관측은 지도 본문의 정상 렌더 확인과 구분한다.

## 등록 목록 대조와 우선순위

게시 메뉴 68개와 대화 도구 31개의 진입 주소를 다시 대조했다. 게시 버전 식별자를 정규화했을 때 미방문은 0개다. 최신 이력 서비스 36개 중 두 배율의 선택 기록이 빠진 서비스는 0개다.

두 배율에서 표시된 독립 주소 418개 중 목적 화면으로 연결되지 않은 주소는 42개다. 올바른 목적 화면에서 제목 24px 또는 문서 가로 넘침을 실측한 독립 주소는 중복 제거 후 246개다(제목 244개, 가로 넘침 2개). 별칭을 포함한 주소 단위 집계이며 측정하지 못한 상태는 통과 수에 넣지 않았다.

1. 게시 메뉴와 원본 HTML의 연결을 복구한다. 두 UI 문서와 30개 지도에서 선택한 문서·지도가 그대로 열리는지 재검한다.
2. Agent Hub에서 긴 입력과 조작 행이 창 너비 안에 들어오도록 배치를 수정하고 200%에서 오른쪽 버튼의 초점과 조작을 확인한다.
3. 도시·필드 검수의 지도 리소스 로드 실패와 시간 초과를 해소하고, 각 지도의 렌더 완료와 재시도 결과를 다시 확인한다.
4. 대화 이력 패널의 카드 간격을 독립 이력과 같은 8px로 맞추고, 검색과 페이지 이동을 카드 목록 위로 올린다. 첫 카드의 결과나 대체 상태를 확인할 수 있도록 표시한다.
5. 편집기와 검수 화면의 페이지 제목에 공통 18px 서식을 적용하고 확대 시 제목·도움말이 첫 조작을 과도하게 밀어내는 화면을 다시 확인한다.

새 메뉴·별칭·패널 또는 새 상태가 추가되면 이 대장에 진입점을 먼저 등록한다. 같은 기능군에서 기본 배율과 200% 방문, 키보드·상태·복구 확인, 가이드 대조와 기록을 마친 뒤 다음 기능군으로 진행한다.

## 독립 이력의 카드와 페이지 이동

[통합 가이드의 카드 갤러리](../../../slime-server-private/docs/design/system/specifications/client-rendering/ui-visual-guide/layout-history.html)와 [생성 이력 사례](../../../slime-server-private/docs/design/system/specifications/client-rendering/ui-visual-guide/case-history.html)를 기준으로 독립 이력의 첫 페이지를 열었다. 같은 서비스에서도 독립 화면과 대화 패널은 따로 확인했다.

| 주소 | 첫 페이지 카드 수(기본/200%) | 카드 간격 | 검색과 페이지 이동 버튼 | 카드 펼침·복귀 | 다음·이전 페이지 왕복 |
|---|---|---|---|---|---|
| /management/frame/kimodo-history/ | 10 / 10 | 8px / 8px | 확인 / 확인 | 확인 / 확인 | 확인 / 확인 |
| /management/frame/wan22-fun-control-history/ | 8 / 8 | 8px / 8px | 확인 / 확인 | 확인 / 확인 | 해당 상태 없음 / 해당 상태 없음 |
| /management/frame/wan22-vace-history/ | 10 / 10 | 8px / 8px | 확인 / 확인 | 확인 / 확인 | 확인 / 확인 |
| /management/frame/wan-video-history/ | 4 / 4 | 8px / 8px | 확인 / 확인 | 확인 / 확인 | 해당 상태 없음 / 해당 상태 없음 |
| /management/frame/wan22-i2v-history/ | 4 / 4 | 8px / 8px | 확인 / 확인 | 확인 / 확인 | 해당 상태 없음 / 해당 상태 없음 |
| /management/frame/minimax-h3-video-history/ | 7 / 7 | 8px / 8px | 확인 / 확인 | 확인 / 확인 | 해당 상태 없음 / 해당 상태 없음 |
| /management/frame/minimax-h3-image-history/ | 10 / 10 | 8px / 8px | 확인 / 확인 | 확인 / 확인 | 확인 / 확인 |
| /management/frame/wan22-animate2-history/ | 10 / 10 | 8px / 8px | 확인 / 확인 | 확인 / 확인 | 확인 / 확인 |
| /management/frame/flux-image-history/ | 10 / 10 | 8px / 8px | 확인 / 확인 | 확인 / 확인 | 확인 / 확인 |
| /management/frame/audio-history/ | 8 / 8 | 8px / 8px | 확인 / 확인 | 확인 / 확인 | 해당 상태 없음 / 해당 상태 없음 |
| /management/frame/dwpose-history/ | 9 / 9 | 8px / 8px | 확인 / 확인 | 확인 / 확인 | 해당 상태 없음 / 해당 상태 없음 |
| /management/frame/flux-image-history/?service=flux-image | 10 / 10 | 8px / 8px | 확인 / 확인 | 확인 / 확인 | 확인 / 확인 |
| /management/frame/flux-image-history/?service=flux-character | 10 / 10 | 8px / 8px | 확인 / 확인 | 확인 / 확인 | 확인 / 확인 |
| /management/frame/flux-image-history/?service=flux-mannequin | 1 / 1 | 8px / 8px | 확인 / 확인 | 확인 / 확인 | 해당 상태 없음 / 해당 상태 없음 |
| /management/frame/flux-image-history/?service=flux-billboard | 0 / 0 | 8px / 8px | 확인 / 확인 | 해당 상태 없음 / 해당 상태 없음 | 해당 상태 없음 / 해당 상태 없음 |
| /management/frame/flux-image-history/?service=flux-prop | 0 / 0 | 8px / 8px | 확인 / 확인 | 해당 상태 없음 / 해당 상태 없음 | 해당 상태 없음 / 해당 상태 없음 |
| /management/frame/flux-image-history/?service=flux-vegetation | 0 / 0 | 8px / 8px | 확인 / 확인 | 해당 상태 없음 / 해당 상태 없음 | 해당 상태 없음 / 해당 상태 없음 |
| /management/frame/flux-image-history/?service=flux-building | 2 / 2 | 8px / 8px | 확인 / 확인 | 확인 / 확인 | 해당 상태 없음 / 해당 상태 없음 |
| /management/frame/flux-image-history/?service=flux-seamless | 7 / 7 | 8px / 8px | 확인 / 확인 | 확인 / 확인 | 해당 상태 없음 / 해당 상태 없음 |
| /management/frame/flux-image-history/?service=flux-expression | 2 / 2 | 8px / 8px | 확인 / 확인 | 확인 / 확인 | 해당 상태 없음 / 해당 상태 없음 |
| /management/frame/minimax-h3-image-history/?form=building | 10 / 10 | 8px / 8px | 확인 / 확인 | 확인 / 확인 | 확인 / 확인 |
| /management/frame/minimax-h3-image-history/?form=mannequin | 10 / 10 | 8px / 8px | 확인 / 확인 | 확인 / 확인 | 확인 / 확인 |
| /management/frame/minimax-h3-image-history/?form=character | 10 / 10 | 8px / 8px | 확인 / 확인 | 확인 / 확인 | 확인 / 확인 |
| /management/frame/minimax-h3-image-history/?form=expression | 10 / 10 | 8px / 8px | 확인 / 확인 | 확인 / 확인 | 확인 / 확인 |
| /management/frame/minimax-h3-image-history/?form=prop | 10 / 10 | 8px / 8px | 확인 / 확인 | 확인 / 확인 | 확인 / 확인 |
| /management/frame/minimax-h3-image-history/?form=vegetation | 10 / 10 | 8px / 8px | 확인 / 확인 | 확인 / 확인 | 확인 / 확인 |
| /management/frame/minimax-h3-image-history/?form=billboard | 10 / 10 | 8px / 8px | 확인 / 확인 | 확인 / 확인 | 확인 / 확인 |
| /management/frame/minimax-h3-image-history/?form=seamless | 10 / 10 | 8px / 8px | 확인 / 확인 | 확인 / 확인 | 확인 / 확인 |
| /management/frame/minimax-h3-video-history/?service=minimax-h3-i2v | 7 / 7 | 8px / 8px | 확인 / 확인 | 확인 / 확인 | 해당 상태 없음 / 해당 상태 없음 |
| /management/frame/minimax-h3-video-history/?service=minimax-h3-ref2va | 10 / 10 | 8px / 8px | 확인 / 확인 | 확인 / 확인 | 확인 / 확인 |
| /management/frame/audio-history/?service=sfx-dasheng-audiogen | 8 / 8 | 8px / 8px | 확인 / 확인 | 확인 / 확인 | 해당 상태 없음 / 해당 상태 없음 |
| /management/frame/audio-history/?service=music-heartmula | 10 / 10 | 8px / 8px | 확인 / 확인 | 확인 / 확인 | 해당 상태 없음 / 해당 상태 없음 |
| /management/frame/wan-video-history/?service=wan22-i2v | 4 / 4 | 8px / 8px | 확인 / 확인 | 확인 / 확인 | 해당 상태 없음 / 해당 상태 없음 |
| /management/frame/wan-video-history/?service=wan22-vace | 10 / 10 | 8px / 8px | 확인 / 확인 | 확인 / 확인 | 확인 / 확인 |
| /management/frame/wan-video-history/?service=wan22-fun-control | 8 / 8 | 8px / 8px | 확인 / 확인 | 확인 / 확인 | 해당 상태 없음 / 해당 상태 없음 |
| /management/frame/wan-video-history/?service=wan22-animate2 | 10 / 10 | 8px / 8px | 확인 / 확인 | 확인 / 확인 | 확인 / 확인 |
| /management/assistant/qwen-archive/?service=expression | 0 / 0 | 8px / 8px | 확인 / 확인 | 해당 상태 없음 / 해당 상태 없음 | 해당 상태 없음 / 해당 상태 없음 |
| /management/assistant/qwen-archive/?service=billboard-generator | 0 / 0 | 8px / 8px | 확인 / 확인 | 해당 상태 없음 / 해당 상태 없음 | 해당 상태 없음 / 해당 상태 없음 |
| /management/assistant/qwen-archive/?service=qwen-21 | 0 / 0 | 8px / 8px | 확인 / 확인 | 해당 상태 없음 / 해당 상태 없음 | 해당 상태 없음 / 해당 상태 없음 |
| /management/assistant/qwen-archive/?service=mannequin-generator | 0 / 0 | 8px / 8px | 확인 / 확인 | 해당 상태 없음 / 해당 상태 없음 | 해당 상태 없음 / 해당 상태 없음 |
| /management/assistant/qwen-archive/?service=prop-generator | 0 / 0 | 8px / 8px | 확인 / 확인 | 해당 상태 없음 / 해당 상태 없음 | 해당 상태 없음 / 해당 상태 없음 |
| /management/assistant/qwen-archive/?service=qwen-21-circular | 0 / 0 | 8px / 8px | 확인 / 확인 | 해당 상태 없음 / 해당 상태 없음 | 해당 상태 없음 / 해당 상태 없음 |
| /management/assistant/qwen-archive/?service=vegetation-generator | 0 / 0 | 8px / 8px | 확인 / 확인 | 해당 상태 없음 / 해당 상태 없음 | 해당 상태 없음 / 해당 상태 없음 |

## 대화 이력의 카드와 결과

대화의 이력 서비스 선택란에서 첫 페이지를 조회했다. 미리보기 수는 첫 카드 안의 이미지·영상·오디오·캔버스 요소 수다. 결과 보기가 있는 카드는 키보드로 열고 닫았다.

| 서비스 | 카드 수(기본/200%) | 첫 카드 미리보기 수 | 결과 열기 |
|---|---|---|---|
| billboard-generator | 0 / 0 | — / — | 해당 조작 없음 / 해당 조작 없음 |
| building-generator | 0 / 0 | — / — | 해당 조작 없음 / 해당 조작 없음 |
| character-animation | 0 / 0 | — / — | 해당 조작 없음 / 해당 조작 없음 |
| dwpose | 9 / 9 | 0 / 0 | 확인 / 확인 |
| expression | 0 / 0 | — / — | 해당 조작 없음 / 해당 조작 없음 |
| floor-tile | 0 / 0 | — / — | 해당 조작 없음 / 해당 조작 없음 |
| flux-billboard | 0 / 0 | — / — | 해당 조작 없음 / 해당 조작 없음 |
| flux-building | 2 / 2 | 0 / 0 | 확인 / 확인 |
| flux-character | 10 / 10 | 0 / 0 | 확인 / 확인 |
| flux-expression | 2 / 2 | 0 / 0 | 확인 / 확인 |
| flux-image | 10 / 10 | 0 / 0 | 확인 / 확인 |
| flux-mannequin | 1 / 1 | 0 / 0 | 확인 / 확인 |
| flux-prop | 0 / 0 | — / — | 해당 조작 없음 / 해당 조작 없음 |
| flux-seamless | 7 / 7 | 0 / 0 | 확인 / 확인 |
| flux-vegetation | 0 / 0 | — / — | 해당 조작 없음 / 해당 조작 없음 |
| kimodo | 10 / 10 | 0 / 0 | 확인 / 확인 |
| mannequin-generator | 0 / 0 | — / — | 해당 조작 없음 / 해당 조작 없음 |
| minimax-h3-i2v | 7 / 7 | 0 / 0 | 확인 / 확인 |
| minimax-h3-image | 10 / 10 | 0 / 0 | 확인 / 확인 |
| minimax-h3-ref2va | 10 / 10 | 0 / 0 | 확인 / 확인 |
| music-heartmula | 10 / 10 | 0 / 0 | 확인 / 확인 |
| music-minimax | 1 / 1 | 0 / 0 | 확인 / 확인 |
| prompt-translation | 10 / 10 | 0 / 0 | 해당 조작 없음 / 해당 조작 없음 |
| prop-generator | 0 / 0 | — / — | 해당 조작 없음 / 해당 조작 없음 |
| qwen-21 | 0 / 0 | — / — | 해당 조작 없음 / 해당 조작 없음 |
| qwen-21-circular | 0 / 0 | — / — | 해당 조작 없음 / 해당 조작 없음 |
| seamless-tile | 0 / 0 | — / — | 해당 조작 없음 / 해당 조작 없음 |
| sfx-dasheng-audiogen | 8 / 8 | 0 / 0 | 확인 / 확인 |
| vegetation-generator | 0 / 0 | — / — | 해당 조작 없음 / 해당 조작 없음 |
| wan21-i2v | 10 / 10 | 0 / 0 | 확인 / 확인 |
| wan21-t2v | 2 / 2 | 0 / 0 | 확인 / 확인 |
| wan22-animate2 | 10 / 10 | 0 / 0 | 확인 / 확인 |
| wan22-fun-control | 8 / 8 | 0 / 0 | 확인 / 확인 |
| wan22-i2v | 4 / 4 | 0 / 0 | 확인 / 확인 |
| wan22-vace | 10 / 10 | 0 / 0 | 확인 / 확인 |
| writer-agent | 조회 실패 / 조회 실패 | — / — | 조회 실패 / 조회 실패 |

활성 대화 3개를 각각 선택해 확인했다. 두 배율 모두 저장 접수폼 링크·도구 실행 결과 링크·대기 편집 행의 노출 건수는 0이었다. 보관 목록의 첫 조회에서 두 배율 모두 30행이 표시됐다.

## 지도 재검 집계

각 지도 메뉴에는 두 배율에서 진입했다. 아래 수치는 메뉴가 열린 뒤 지도 본문이 최종 렌더 단계에 도달했는지를 나타낸다. 실측 중 다른 화면의 조회와 지도 리소스 요청이 겹칠 수 있어 시간 초과 수치는 운영 환경의 평상시 실패율로 해석할 수 없다.

| 관측 결과 | 기본 배율 | 200% |
|---|---:|---:|
| 렌더 완료 | 5 | 6 |
| 시간 초과 | 23 | 21 |
| 리소스 실패 | 2 | 2 |
| 화면 오류 | 0 | 1 |

stonewarm와 소금여울(saltford)에서 빌보드 리소스 로드 실패가 관측됐다. 같은 PNG 주소를 직접 GET한 결과는 HTTP 422였고 서버는 미등록 맵 타일이라고 응답했다. 200%에서 stonewarm의 새 탭 재시도 링크를 Enter로 실행하자 같은 도시가 선택된 새 탭이 열렸고, 그 탭에서는 시간 초과 안내가 표시됐다.

## 팔레트와 초점 실측

[공통 컬러 팔레트](../../../slime-server-private/docs/design/system/specifications/client-rendering/ui-visual-guide/palette.html)에 맞춰 등록 주소별 루트 배경, 카드 배경·테두리, 강조색 버튼 글자를 계산된 CSS 색으로 확인했다. 루트와 카드의 수치는 해당 요소의 CSS 색이며 전체 화면의 픽셀 색을 뜻하지 않는다. 표에서 분모는 목적 화면에 도달해 해당 요소의 색을 실제로 읽은 주소 수다.

| 관측 항목 | 기준 | 기본 배율 일치/측정 | 200% 일치/측정 |
|---|---|---|---|
| 페이지 루트 배경 | rgb(8, 31, 35) | 154/154 | 154/154 |
| 첫 구역 카드 또는 이력 카드 배경 | rgb(17, 45, 49) | 69/69 | 69/69 |
| 해당 카드 위쪽 테두리 색 | rgb(42, 73, 77) | 69/69 | 69/69 |
| 강조색 버튼의 글자 | rgb(8, 44, 41) | 28/28 | 29/29 |

## 종료·미등록 응답의 안내

대체 도구가 명시된 경우 응답 문구에 그 이름을 남겼다. 같은 응답을 보낸 진입 주소를 한 행에 모았다.

| HTTP | 실제 안내 | 해당 주소 |
|---:|---|---|
| 404 | 등록된 검수 화면을 찾을 수 없습니다. | `/management/frame/static-review/` |
| 404 | 등록된 관리 도구를 찾을 수 없습니다. | `/?tool=character-animation` · `/?tool=floor-tile-generator` · `/?tool=image-generator` · `/?tool=mock-animate-validation` · `/?tool=mock-dwpose-validation` · `/?tool=mock-progress-validation` · `/?tool=momask-generator` · `/?tool=seamless-tile-generator` · `/?tool=sprite-editor` · `/?tool=sprite-editor-v2` · `/?tool=three-reference-generator` |
| 410 | ANNY 속성 렌더러·모델·결과는 폐기되었습니다. | `/?tool=anny-attribute-renderer` · `/?tool=anny-attributes` · `/management/frame/anny-attribute-renderer/` · `/management/frame/anny-attributes/` |
| 410 | ANNY 해부학 기준점 페이지와 기능은 폐기되었습니다. | `/?tool=anny-landmarks` · `/management/frame/anny-landmarks/` |
| 410 | HY-Motion 생성기와 결과는 폐기되었습니다. Kimodo를 사용하세요. | `/?tool=hy-motion-generator` · `/hy-motion-generator/` · `/management/frame/hy-motion-generator/` |
| 410 | MoMask has been retired. Use Kimodo.. | `/management/frame/momask-generator/` · `/momask-generator/` |
| 410 | This animation generator has been retired. Use VNCCS pose transfer.. | `/character-animation/` · `/management/frame/character-animation/` |
| 410 | This editor has been retired.. | `/character-animation/sprite-editor/` · `/management/frame/sprite-editor/` |
| 410 | This generator has been retired.. | `/floor-tile-generator/` · `/image-generation-2511/` · `/image-generation/` · `/management/frame/floor-tile-generator/` · `/management/frame/image-generator/` · `/management/frame/seamless-tile-generator/` · `/management/frame/three-reference-generator/` · `/seamless-tile-generator/` |
| 410 | Wan2.2 Animate 생성기·모델·결과는 폐기되었습니다. | `/?tool=wan22-animate-generator` · `/management/frame/wan22-animate-generator/` |
| 410 | 모의 검수 기능은 폐기되었습니다. | `/management/frame/mock-animate-validation/` · `/management/frame/mock-dwpose-validation/` · `/management/frame/mock-progress-validation/` |
| 410 | 복장 착용 생성기와 이력은 폐기되었습니다. | `/?tool=outfit-transfer-generator` · `/management/frame/outfit-transfer-generator/` · `/outfit-transfer/` |
| 410 | 스프라이트 정규화 편집기 v2는 폐기되었습니다. | `/management/frame/sprite-editor-v2/` |
| 410 | 캐릭터 레퍼런스 복장 분리 생성기와 이력은 폐기되었습니다. | `/?tool=animation-separation` · `/animation-separation/` · `/management/frame/animation-separation/` |
| 410 | 캐릭터 표현 검수 페이지는 폐기되었습니다. | `/?tool=character-review` · `/management/frame/character-review/` |
| 410 | 포즈 변환 생성기와 결과는 폐기되었습니다. | `/?tool=pose-transfer-generator` · `/management/frame/pose-transfer-generator/` · `/pose-transfer/` |

## 독립 이력과 대화 패널의 차이

동일한 화면 역할을 비교하기 위해 이미지·효과음 이력을 다시 조회했다. 간격은 목록의 계산된 CSS gap이다. 페이지 이동 위치는 실제 첫 페이지에 다음 버튼이 있을 때 목록의 아래 경계와 버튼의 위쪽 경계를 비교했다.

| 패널 서비스 | 기본 배율 | 200% |
|---|---|---|
| flux-character | 카드 10개 · 간격 9.6px · 첫 카드 미리보기 0개 · 다음 버튼이 목록 아래 | 해당 원본 이력을 조회 중입니다. 완료 후 다시 조회하세요. |
| flux-building | 해당 원본 이력을 조회 중입니다. 완료 후 다시 조회하세요. | 카드 2개 · 간격 9.6px · 첫 카드 미리보기 0개 |
| sfx-dasheng-audiogen | 카드 8개 · 간격 9.6px · 첫 카드 미리보기 0개 | 카드 8개 · 간격 9.6px · 첫 카드 미리보기 0개 |
| minimax-h3-image | 카드 10개 · 간격 9.6px · 첫 카드 미리보기 0개 · 다음 버튼이 목록 아래 | 카드 10개 · 간격 9.6px · 첫 카드 미리보기 0개 · 다음 버튼이 목록 아래 |

대화 패널의 이미지·효과음 이력에도 8px 카드 간격을 적용하고, 카드 안에서 결과나 대체 상태를 식별할 수 있게 한다. 다음 이력 버튼이 목록 아래에 있는 이미지 패널은 검색 조건과 페이지 이동을 갤러리 위에 모은 가이드와 다르다. 독립 이력 43개 주소에서는 두 배율 모두 8px 그리드와 검색·페이지 이동 컨트롤을 확인했다. 첫 페이지에 다음이 활성화된 18개 주소에서 다음 페이지로 이동한 뒤 첫 페이지로 복귀했다.

## 최종 등록부 대조

게시 메뉴 68개, 메뉴 API의 대화 도구 31개, 생성기 식별 등록 19개, 네이티브 등록 41개, React의 정적 경로 52개와 프로필별 동적 경로를 대조했다. 게시된 개별 지도·스프라이트의 카탈로그 직접 주소도 별도로 방문했다. 이력 서비스 36개를 포함해 대장에서 누락된 등록 항목은 0개다.

구 게시본에서 처음 실측한 문서 원본·메뉴 주소 4개는 게시본 교체 뒤 모두 404였다. 현 게시본의 디자인 시스템·전투 레이아웃 원본 주소 2개를 다시 GET한 결과는 모두 HTTP 200이었고 최종 경로는 헤르메스 운영 대화였다. 현재 게시본의 메뉴와 원본 연결을 우선 복구해야 한다.

기존 데이터로 실행 가능한 카드는 각 서비스의 첫 페이지에서 확인했다. 준비된 입력 없이 생성·취소·삭제·복원을 실행해야 하는 상태, 활성 대화에 없는 저장 폼·실행 결과 링크·대기 편집 행, 문서 폴더 설정 오류로 막힌 작가 이력, 지도 렌더 실패로 실행할 수 없었던 시점·셀 조작은 별도 재검 대상이다.

100% 브라우저에서 reed-crossing 지도의 확대·축소 버튼을 Enter로 실행했다. 지도 배율 표시는 200% → 250% → 200%였고 마지막 초점은 축소 버튼에 있었다.

100% 브라우저에서 grainstead 지도의 확대·축소 버튼을 Enter로 실행했다. 지도 배율 표시는 200% → 250% → 200%였고 마지막 초점은 축소 버튼에 있었다.

200% 브라우저에서 reed-crossing 지도의 확대·축소 버튼을 Enter로 실행했다. 지도 배율 표시는 200% → 250% → 200%였고 마지막 초점은 축소 버튼에 있었다.

200% 브라우저에서 grainstead 지도의 확대·축소 버튼을 Enter로 실행했다. 지도 배율 표시는 200% → 250% → 200%였고 마지막 초점은 축소 버튼에 있었다.

개별 재진입을 포함하면 30개 지도 중 기본 배율에서 6개, 200%에서 6개가 렌더 완료 문구를 표시했다. 두 배율 모두에서 확인한 지도는 2개다. 두 배율 중 어느 쪽에서도 렌더 완료를 관찰하지 못한 지도는 20개다.
