# AGENTS.md

## 원장 수정

등록·수정·재시작 복구에는 [공통 원장 편집 스킬](skills/shared/slime-ledger-edit/SKILL.md)을 적용한다. 소유 DB 가동 중에는 DB 편집 경로를 사용하고, 중지와 종료 발행 완료가 확인된 때만 소유 원장을 수정한다. 작업 ID별로 리비전과 수정일·해시를 기록한다.

## 자료 버전 규칙

- 문서·기획안·맵·이미지·스프라이트·콘텐츠 원장 등 모든 작업 자료의 신규 채택본은 `main`으로 표기한다. 예를 들어 `meadow-r3.json`을 채택하면 `meadow-main.json`에 반영한다. 고정 파일명은 유지하고 본문이나 관리 기록에 채택 상태를 표시한다.
- `r`은 리비전(revision)을 뜻한다. 신규 검수본은 자료별로 `r1`, `r2` 순으로 보관한다. 기존 `v1-rN`과 `rN`의 최대 번호에 1을 더하고 채택 후에도 이어간다. 한 후보에 속한 파일은 같은 번호를 쓴다.
- 기존 채택본도 수정 저장하거나 재채택할 때는 `main`으로 변경하고 참조 경로를 함께 갱신한다. 기존 리비전은 개명하거나 덮어쓰지 않는다. 검수 중에는 채택본을 유지하고 사용자가 선택한 내용만 반영한다.
- API·스키마 버전과 등록부의 불변 버전·해시·이력은 각 저장소 규칙을 따른다.
- 교체 전에는 기존 파일을 이력에서 복구할 수 있는지 확인하고, 확정 후에는 파일명·문서 링크·해시가 선택한 결과와 일치하는지 확인한다. 등록부의 불변 버전과 기존 제작 기록은 보존한다.

## 브라우저 검수 사전 승인

- 브라우저 검수는 선택 사항이며 작업 완료 조건에 포함하지 않는다. 기본 검증은 브라우저 없이 진행한다.
- 브라우저 검수는 토큰 소모가 크므로 수동 화면 확인, 브라우저 자동화, 다른 에이전트에 맡기는 화면 검수 전에 대상과 범위를 설명하고 사용자의 명시적 승인을 받는다. 사용자가 직접 요청하거나 이미 승인한 범위는 다시 묻지 않는다.

## 승인된 브라우저 E2E 검수 환경

- 브라우저 E2E 검수를 진행할 때는 프로젝트에 이미 구성된 검수 환경과 DB를 사용한다. E2E용 격리 실험환경, DB 사본, 임시 서버 또는 모의 화면을 만들거나 사용하지 않는다.
- 시나리오에 추가 사용자가 필요하면 같은 환경에 전용 테스트 계정을 정의한다. 실제 화면에서 재현할 수 없는 단계는 차단 사유와 함께 기록한다.
- E2E 실행·기록 코드는 스펙 테스트 코드와 별도 경로에 둔다.

## 장시간 스펙 테스트와 회귀 검사

- 전체 스펙 테스트와 오래 걸리는 회귀 검사는 Docker 작업으로 비동기 실행한다. 실행기는 작업을 접수한 뒤 실행 ID와 보고서 위치를 반환한다. 개발 중 빠르게 결과가 필요한 선별 단위 테스트는 로컬에서 실행할 수 있다.
- 테스트 실행기는 컨테이너가 종료된 뒤에도 읽을 수 있는 위치에 실행별 보고서를 저장한다. 보고서에는 검사 범위, 통과·실패·오류·건너뜀 수, 종료 코드, 소요 시간과 상세 로그 경로를 기록한다. 테스트 시작이나 집계에 실패하면 그 사유를 기록한다.
- 에이전트는 접수 후 다른 작업을 진행한다. 완료 통지나 사용자 요청이 있을 때 해당 실행 ID의 최종 보고서를 확인한다. 같은 검사를 중복 접수하거나 진행률과 로그를 반복 조회하지 않는다.

## Scope
- Web game project
- WebGL frontend
- AWS infrastructure
## Architecture
### Frontend
- Deliver static assets via **S3 + CloudFront**.
- Cache policy:
  - Use hashed filenames for immutable assets.
  - Use short TTL or invalidation for entry files (for example, `index.html`).
### Backend
- Provide API and database per service.
- Keep API versioning paths (for example, `/v1`, `/v2`).
### Deployment
- Default deployment is **Lambda + API Gateway (HTTP API)**.
- Ensure zero-downtime rollout and rollback path for both frontend and backend.
## Zero-Downtime
- DB migration order: **Expand → rollout → Contract**
- Preserve compatibility with at least one previous API version.
- Use release gates based on health checks, error rate, and latency.
## Cost (Minimum-Cost Operations)
- Target minimum cost without breaking required reliability/performance.
- Use serverless-first in early stages.
- Avoid fixed-cost resources unless clearly required.
- Maximize CDN cache hit ratio.
- Keep log/monitoring retention to the minimum required period.
- Remove idle resources regularly.
## Local Development Rules
- Local backend stack: `FastAPI + uvicorn`, `DynamoDB Local (Docker)`, optional `SAM local`.
- Separate environments by stage: `local/dev/prod`.
- Local default config must never point to production resources.
## Workflow Source Domains
- 상위 도메인은 `workflow`이며 기존 `management` URL·식별자는 호환 경로다. 하위 도메인은 `gui`, `gateway`, `cli`, `mcp`, `generators`, `baseline`이다. `review`는 과거 디자인 검수 기능의 명칭이며 워크플로우 전체의 도메인명이 아니다. GUI·생성기·기준 데이터의 원본은 `workflow/` 아래에 두며 루트의 `gui`, `generators`, `baseline`은 기존 경로 호환 연결이다.
- 워크플로우 소스는 [도메인 구조 가이드](workflow/README.md)를 따른다. 공용 Python은 `workflow/common/`, 생성기별 서비스는 `workflow/domains/`, UI는 `gui/ui/`에서 관리한다.
- 루트의 이전 서비스 파일은 import·직접 실행 호환 연결이다. 신규 기능은 정식 도메인 모듈에 추가하며 URL·CLI·기록 저장 경로를 디렉터리 이동에 맞춰 바꾸지 않는다.

## Generator Page and Changelog Standard
- 모든 현행·신규 생성기는 생성 기능과 해당 생성기 페이지를 한 세트로 제공한다. 각 생성기는 독립 `CHANGELOG.md`를 Git으로 관리하고, 페이지 안에서 그 문서의 내용을 읽을 수 있어야 한다. 링크만 제공하거나 생성 작업 이력으로 대체하지 않는다.
- 생성기별 폴더 구성, 변경 기록 형식, 공용 코드와 기존 경로의 이관·검증 기준은 [생성기 구성 가이드](docs/generator-structure.md)를 따른다. 기존 생성기도 전환 대상이며 가이드 작성만으로 페이지·체인지로그 구현이 완료된 것으로 간주하지 않는다.

## Workflow UI Guide
- 도구 페이지를 생성·수정하기 전에 [UI 가이드 목차](docs/ui/README.md)에서 적용 순서를 확인하고 [워크플로우 UI 가이드](docs/management-ui.md)의 해당 항목을 읽는다. 독립 창은 목차에서 연결한 통합 UI 가이드의 관리도구 페이지(`layout-tool-page.html`)를 먼저 확인한다.
- 미전환 독립 HTML의 전역 스타일은 `gui/ui/shared/management.css`에서 관리한다. 웹 페이지는 `/management/style.css`를 연결하고, 단독 검수 HTML은 `read_review_shared_styles()`로 삽입한다. 도메인 CSS에는 배치만 추가하며 공용 색상·상태 스타일을 복제하지 않는다.
- 생성 UI는 [예상 시간 표시 규칙](docs/management-ui.md#생성-예상-시간-표시-규칙)에 따라 예상 남은 시간·완료 시각과 추정 근거를 표시한다. 근거가 없으면 계산 중임을 안내한다.
- 프롬프트 원문을 표시할 때는 [단어 수 표시 규칙](docs/management-ui.md#프롬프트-단어-수-표시-규칙)에 따라 개별·최종 단어 수를 함께 표시한다. 최종 수치는 방향·변수 치환 후 실제 모델 입력을 기준으로 한다.
- 워크플로우 UI를 신규 작성하거나 수정할 때 [워크플로우 UI 가이드](docs/management-ui.md)를 기준으로 한다. 공용 색상·레이아웃, 고정 설정 표시, 생성 버튼 상태, 로그, 누적 이력, 재생 컨트롤과 검증 범위를 다룬다.
- 공통 UI 동작은 공용 코드에서 관리하고 페이지별 복제를 피한다. 비활성 버튼에는 사유와 해결 방법을 표시하며, 실행 중인 사용자 작업을 UI 검증 목적으로 취소하거나 덮어쓰지 않는다.
- GUI·CLI 명령 및 기록 저장 구조는 아래 Management Client and Gateway Standard와 [워크플로우 클라이언트 가이드](docs/management-clients.md)를 함께 따른다.

- 시드를 입력받는 생성 UI는 공용 `build_generation_seed()`의 시드 입력·랜덤 시드 버튼을 기본 제공한다. 랜덤 선택은 입력값만 변경하며 생성·재개를 자동 실행하지 않는다.

## Workflow UI Framework Standard
- 관리 화면은 React와 공용 명령 게이트웨이를 사용한다.
- 확인 UI의 표현과 실행 정책을 구분한다. GPU 사용 중·대기 작업 존재 등 기존 확인 조건, 취소 시 무실행, 중복 접수 방지와 확인 대상을 보존한다. GUI 연결 종료가 작업 종료나 이력 삭제를 의미하지 않는다.
- 기존 URL·공용 명령 게이트웨이·작업 서비스·생성 ID·이력 저장 경로를 유지한다. GPU 추론과 렌더링은 기존 독립 작업 프로세스가 수행한다.
- 관리 메뉴와 미리보기에는 iframe·srcdoc 래퍼를 새로 도입하지 않는다. 프레임 동기 재생·편집은 브라우저 컴포넌트에서 처리한다.
- 사용자 GPU 작업을 검증 목적으로 접수하거나 취소하지 않는다. 자동화 검사만으로 브라우저 검증을 완료했다고 표현하지 않는다.
- 모의 검수 기능은 폐기되었다. 검수 목적으로 모의 생성기·모의 작업 화면·임시 검수 서버나 별도 포트의 모의 UI를 새로 만들거나 운영 기능으로 추가하지 않는다. 실제 화면에서 안전하게 확인할 수 없는 생성·취소 흐름은 실행하지 말고 미검증으로 보고한다. 자동화 단위·계약 테스트의 격리된 테스트 더블은 제품의 모의 검수 기능과 별개로 사용할 수 있다.

## Management Client and Gateway Standard
- 워크플로우의 기준 구조는 **GUI·통합 CLI → 공용 명령 게이트웨이 → 작업 서비스 → 공용 기록 저장소**이다. 상세 구현·사용법은 [워크플로우 클라이언트 가이드](docs/management-clients.md)를 따른다.
- `tools/manager.py`는 CLI 진입점만 담당한다. 서비스·명령 등록, 최상위 `command`·`help`, 실행 디스패치와 HTTP 명령 전송은 `workflow/common/management_gateway.py`에서 관리한다. 별도 CLI 실행 체계나 중복 서비스 레지스트리를 만들지 않는다.
- CLI 인자 파싱·파일 입력·진행 대기·취소와 명령 디스패치는 게이트웨이의 공통 구현을 사용한다. 생성기별 독립 CLI 실행 모듈이나 로그/상태 직접 조회 루프를 만들지 않는다. GUI와 CLI 모두 `execute_management_command`로 진입하며 실제 생성·상태 변경·기록 저장은 작업 서비스에 둔다.
- 웹 페이지는 GUI 클라이언트다. 명령 요청은 게이트웨이를 거쳐 CLI와 같은 작업 서비스를 호출한다. 기존 웹 API 주소는 호환 어댑터로 유지할 수 있으며, 새 통합 HTTP 명령은 `POST /management/command`의 `{service, command, payload}` 계약을 사용한다.
- 브라우저 요청을 셸 문자열로 변환하거나 요청마다 CLI 프로세스를 실행하지 않는다. 명령 게이트웨이와 서비스 코드를 공유한다. 이미지·프레임·정적 UI 파일 조회는 명령 실행과 구분한다.
- 현행 모션 생성 서비스는 `kimodo`다. MiniMax 이미지 및 편집 서비스의 지원 명령은 게이트웨이 등록과 클라이언트 가이드를 따른다. `character-animation`은 스프라이트·앵커 편집 명령만 현행 사용법으로 안내한다. GUI와 통합 CLI는 독립 `gateway_server.py`의 HTTP API를 사용하며 GUI 서버 없이도 CLI 실행이 가능하다. GUI 서버는 작업 서비스를 생성하거나 게이트웨이 수명을 관리하지 않는다. GPU 대기·실행기는 기존 독립 프로세스를 유지한다. 개별 서비스 등록이나 호환 코드의 존재만으로 모든 기능의 통합이 완료됐다고 기술하지 않는다. 신규 관리 기능과 기존 기능의 통합 작업에는 이 구조를 적용한다.
- GUI와 CLI는 같은 생성 ID·요청·상태·로그·결과·이력 경로를 공유한다. 클라이언트별 저장소를 만들거나 기존 경로를 임의로 이전하지 않는다. 현재 서비스별 경로는 클라이언트 가이드를 기준으로 하며, 이 경로에 대한 통합 작업은 일반 실험 폴더 규칙을 이유로 기존 기록을 이동하지 않는다.
- 생성 이력은 누적하고 결과를 양쪽에서 조회할 수 있어야 한다. 생성 이력 초기화는 명시적인 수동 명령으로 수행하는 디스크 정리 기능이며, 해당 생성기의 작업별 입력 사본·결과·로그·실행 기록과 이력 인덱스를 함께 삭제한다. 목록만 비우는 동작으로 구현하지 않는다. 상세 삭제 범위와 보호 규칙은 아래 Generator History Reset Disk Cleanup Standard를 따른다. 초기화된 이력을 작업 종료 시 자동 복원하지 않는다.
- 입력 검증·동시 실행 제어·취소·완료/실패 상태 기록은 작업 서비스가 책임진다. HTTP 어댑터는 Host·Origin·요청 크기·JSON 형식 검사를 유지하고, 허용된 서비스·명령만 전달한다. GPU 실행 및 모델 경로 정책도 GUI·CLI에서 동일하게 적용한다.
- 새 명령을 추가하면 게이트웨이 등록·CLI 인자·`help`·GUI 연결·사용 가이드를 함께 갱신한다. 해당 기능의 GUI/CLI 계약 일치, 잘못된 입력 거절, 상태·이력 공유를 검증한다. 구조 변경 시 `test_management_gateway.py`, `test_kimodo_generation.py`, `test_active_generator_contracts.py` 중 영향받는 테스트를 실행하고 필요한 계약 검증을 보강한다.

## Generator History Reset Disk Cleanup Standard
- 생성기의 `생성 이력 초기화`·공용 게이트웨이 `history-reset`은 디스크 용량 확보를 위한 실제 파일 삭제 기능이다. 해당 생성기의 관리 작업 폴더에 있는 입력 이미지·영상·마스크 사본, 중간 산출물, 결과 이미지·영상·프레임 시트·다운로드 묶음, 모든 실행 시도의 요청·상태·로그·측정 기록 및 이력 인덱스를 함께 삭제한다. 목록만 초기화하고 작업 파일을 남기는 구현은 요구사항을 충족하지 않는다.
- 이전에 이력 목록에서 숨기거나 제거한 작업 폴더도 정리 대상에 포함한다. 이력 인덱스만으로 대상을 열거하지 않고 서비스 소유 작업 루트에서 검증 가능한 작업 폴더를 확인한다. 다른 생성기·실험 폴더를 포괄적으로 삭제하지 않는다.
- 사용자가 첨부한 파일의 외부 원본 경로, Git 추적 제작 기준 데이터, 등록·승인된 재사용 에셋, 모델 가중치·캐시는 보호한다. 여기서 입력 파일 삭제는 생성기가 작업 폴더에 보관한 사본을 뜻한다. 심볼릭 링크를 따라 관리 루트 밖을 삭제하지 않는다.
- GUI 확인 영역에 대상 생성기·작업 수·삭제 범위·복구 불가를 표시하고 확인·취소를 제공한다. 확인 전에는 삭제하지 않는다. 단순 목록 숨기기 기능이 필요하면 별도 명칭으로 제공하며 `생성 이력 초기화`로 부르지 않는다. CLI도 같은 게이트웨이·서비스 삭제 계약을 사용한다.
- 생성·재개·실행 예약과 일관된 잠금 아래 전체 대상을 먼저 검증한다. 실행·대기 작업 또는 상태·경로가 불명확한 대상이 있으면 삭제 전에 거절하며 임의로 작업을 중단하지 않는다. 삭제 실패는 실패 경로와 원인을 명시하고 부분 삭제를 전체 성공으로 보고하지 않는다. 삭제한 이력을 자동 복원하지 않는다.
- 완료 응답에는 삭제 작업 수·실제 삭제 파일 용량을 기록한다. 격리된 임시 작업으로 입력·결과·로그·숨겨진 이력 작업 삭제, 외부 원본·다른 작업·모델 보호, 실행·대기 중 거절, 확인 취소, GUI/CLI 일치를 검증한다. 운영 데이터를 검증용으로 삭제하지 않는다.
- 이 규칙은 생성 이력 전체 초기화에 적용한다. 편집기 좌표·앵커의 버전 이력 초기화는 별도로 관리한다. 생성기의 선택 이력 삭제도 아래 기준에 따라 실제 작업 파일을 삭제한다. 문서 변경만으로 미전환 생성기의 파일 삭제 구현이 완료됐다고 보고하지 않는다.

## Generator Selected History Deletion Standard
- 생성이력의 `우선 실행`은 공통 기본 기능이다. `queued` 작업만 공용 게이트웨이 `prioritize`로 대기열 맨 앞으로 이동하며 실행 중 작업을 선점·중단하지 않는다. GPU 메모리 조건은 유지한다. 실행 예약과 동일한 잠금으로 상태를 재검증하고 GUI·CLI·대기열 조회에 같은 순서를 제공한다.
- 공용 이력 항목은 기본적으로 접고 항목별 별도 펼치기 버튼으로 결과·진행 상태를 표시한다. 여러 항목을 독립적으로 동시에 펼칠 수 있다. 펼친 항목의 공용 선택 행동은 `입력값 불러오기 → 생성 재개 → 우선 실행 → 작업 중지 → 선택 이력 삭제` 순서로 동일 너비로 구성한다. 미선택·실행 중·종료 작업의 우선 실행은 비활성화하고 대기 작업 선택 안내를 표시한다. 공용 코드 적용과 미전환 화면 적용 여부를 구분하여 보고한다.
- 생성 이력의 `생성 재개` 대기열 확인은 선택 이력 패널의 공용 행동 버튼 바로 아래에 인라인 확인 영역으로 표시한다. 결과·로그 뒤나 신규 생성 입력 영역으로 떨어뜨리지 않는다. 확인 대상 입력 보존·취소 시 무실행·중복 접수 방지를 유지한다.
- 선택 이력 삭제는 모든 생성기의 필수 기본 기능이다. 신규·기존 생성기에 모두 적용하며 전체 이력 초기화만 제공하는 것으로 대체하지 않는다. 공용 UI의 선택 옵션이나 특정 도구만의 기능으로 취급하지 않는다.
- GUI는 이력 선택 후 `선택 이력 삭제` 버튼과 대상 생성 ID·삭제 범위 확인 단계를 제공한다. 선택만으로 삭제하지 않으며 확인 중 선택 대상이 바뀌면 삭제를 거절한다. 비활성 상태에는 사유와 해결 방법을 표시한다.
- GUI·통합 CLI는 동일한 공용 명령 게이트웨이의 `history-delete`와 작업 서비스를 사용한다. 작업 서비스는 ID·경로·현재 상태를 검증하고 실행·대기 중인 대상 삭제를 거절하며 동시 생성·재개·삭제와 일관된 잠금을 사용한다.
- 선택 이력 삭제는 디스크 용량 관리를 위한 실제 파일 삭제 기능이다. 선택한 생성 ID의 관리 작업 폴더에 저장된 입력 사본·중간 산출물·결과·모든 실행 시도의 로그·요청·상태·측정 기록과 이력 인덱스를 함께 삭제한다. 목록만 제거하거나 파일 삭제를 별도 옵션으로 미루지 않는다. 확인 화면에 실제 파일 삭제 범위와 복구 불가를 명시한다. 외부 입력 원본·다른 작업·Git 추적 기준 데이터·등록 및 승인된 재사용 에셋·모델 캐시는 보호하며 심볼릭 링크를 따라 관리 루트 밖을 삭제하지 않는다. 제거한 이력을 작업 종료 시 자동 복원하지 않는다. 완료 응답에는 삭제 작업 수와 실제 삭제 파일 용량을 기록하고, 부분 실패를 전체 성공으로 보고하지 않는다.
- 검증에는 격리된 임시 작업의 선택 대상 입력 사본·중간 산출물·결과·모든 시도 기록과 이력 인덱스가 함께 삭제되는지, 다른 이력·외부 원본·등록 에셋·모델 보존, 실행·대기 중 거절, 미선택·잘못된 ID·선택 변경·경로 이탈 거절, 확인 취소 시 무삭제, 삭제 용량 보고와 GUI/CLI 계약 일치를 포함한다. 운영 데이터를 검증용으로 삭제하지 않는다. 규칙 정의나 공용 컴포넌트 구현만으로 모든 생성기에 적용 완료됐다고 보고하지 않는다.

## Generator Live Progress and ETA Standard
- 모든 생성기는 실시간 예상 총 소요 시간·남은 시간·완료 시각과 현재 예상 진행률 계산 기능을 반드시 포함한다. 신규 생성기뿐 아니라 기존 생성기에도 적용하는 필수 계약이며, UI 표시만으로 구현 완료로 간주하지 않는다.
- 계산은 작업 서비스의 공용 추정 코드에서 수행하고 게이트웨이를 통해 GUI·CLI에 동일한 상태를 제공한다. 클라이언트별 추정식을 만들지 않는다. 진행 이벤트와 최대 5초 간격 heartbeat마다 실행 관측치를 반영하여 재계산하고 기록한다.
- 단계·완료 수/전체 수·실측 진행률과 예상 진행률을 구분한다. 같은 작업의 실측 처리 시간과 조건이 일치하는 과거 이력을 사용하고, 추정 범위·근거·표본 수·갱신 시각을 함께 제공한다. 단계별 진행률을 전체 진행률로 표시하지 않는다.
- GPU 대기·모델 준비·추론·후처리의 포함 범위를 명시한다. 근거가 부족하면 추정값을 미정으로 제공하고 ‘계산 중’과 이유를 안내한다. 임의의 백분율·음수 남은 시간·완료 전 100%를 만들지 않는다. 지연·단계 전환·재개 시 재계산하고 완료·실패·취소 시 최종 상태를 확정한다.
- 생성기 변경 검증에는 실측 없음·정상 진행·대기·지연·재개·종료 및 GUI/CLI 추정값 일치를 포함한다. 상세 표시 규칙은 [생성 예상 시간 표시 규칙](docs/management-ui.md#생성-예상-시간-표시-규칙)을 따른다.

## Generator GPU Memory Peak Standard
- 모든 GPU 생성기는 VRAM 사용량 피크 측정·기록을 기본 기능으로 제공한다. 신규·기존 생성기 모두 적용하며 모델 로드·추론·리타게팅·렌더·후처리 등 GPU 사용 단계와 별도 자식 프로세스를 포함한다. 일부 모델의 피크만 측정하고 전체 작업 피크로 표시하지 않는다.
- 측정은 공용 작업 실행기·작업 서비스에서 수행하고 GUI·CLI는 게이트웨이를 통해 같은 기록을 조회한다. 작업 ID·실행 시도별로 현재 사용량·관측 최대값·단위(MiB)·GPU 식별자·측정 방식·대상 범위·샘플 간격·갱신 시각을 보존한다. 여러 GPU는 장치별로 기록하며 각 장치의 서로 다른 시점 최대값 합계를 동시 피크로 표현하지 않는다.
- 프로세스 기반 VRAM 사용량과 장치 전체 사용량을 구분한다. 장치 전체 값에는 다른 프로세스가 포함될 수 있음을 명시한다. PyTorch의 allocated/reserved 최대값은 프레임워크 할당자 통계로 별도 기록하며 GPU 실행 컨텍스트·외부 라이브러리·Blender를 포함한 실제 전체 VRAM 피크로 대체하지 않는다.
- GPU 작업 시작 전부터 종료까지 주기적으로 측정하고 단계 전환·최대 5초 간격 heartbeat마다 누적 피크를 기록한다. 샘플링 최대값은 ‘관측 피크’로 표시하며 순간 피크를 놓칠 수 있다는 한계를 명시한다. 측정 불가·지원하지 않는 장치·권한 오류는 0으로 기록하지 않고 미측정 사유와 측정 누락 구간을 남긴다.
- 완료·실패·취소·OOM에도 확보한 피크를 실행 로그와 영구 실행 기록에 보존한다. 강제 종료에 대비해 실행 중에도 저장하며 재개 시 새 시도의 피크와 기존 시도 기록을 분리한다. GUI에는 현재 사용량·관측 피크·측정 범위를 표시하고 종료 후에는 최종 피크를 유지한다.
- 검증에는 정상 완료·실패/OOM·취소·재개·별도 렌더 프로세스·측정 불가·GUI/CLI 값 일치를 포함한다. 규칙 추가만으로 모든 생성기의 구현이 완료됐다고 보고하지 않는다.

## Language Rules (Current default in this repository)
- Runtime output/comments/docstrings/markdown should be Korean-first.
- Keep identifiers (variables/functions/files), standard keywords, and AWS resource names in English.
- User/operation guidance should be Korean-first.
## 함수 단위 온보딩

**읽기 쉬운 코드를 우선한다.** 처음 읽는 개발자가 함수 선언과 본문에서 입력 조건, 결과, 실패 후 남는 상태를 파악할 수 있게 한다. [온보딩 스킬](skills/shared/slime-code-onboarding/SKILL.md)에 단계별 검수 절차가 있다.

- 호출부에서 업무 흐름을 읽을 수 있게 한다. 독립적인 판단이나 중복 처리는 이름을 붙여 분리한다. 함께 성공하거나 실패해야 하는 쓰기는 트랜잭션 경계를 한곳에 유지한다.
- 인자의 의미와 반환 구조는 타입, 명시적인 필드명과 키워드 인자로 드러낸다. 공개 호출 규약과 저장 형식은 유지한다. 입력 누락과 빈 값의 의미가 다르면 기본값으로 합치지 않는다.
- 실패했을 때 누가 복구하는지 명확히 한다. 예를 들어 작업자가 여러 소켓을 열면 호출자가 정리 범위를 관리하고, 각 시작 함수는 연결 준비에 실패했을 때 해당 스레드를 시작하지 않는다.
- 쓰기 결과와 후속 조회 결과를 구분한다. 변경이 성공하고 목록 갱신만 실패하면 이전 항목에서 같은 변경을 다시 실행할 수 없게 하고 조회만 재시도한다. 접수 여부가 불분명하면 기존 요청 ID로 상태를 확인할 수 있게 한다.
- 검수는 호출부와 함께 한다. 정상 결과 외에 변경한 판단을 구분할 수 있는 입력과 주요 실패 경로를 확인한다. GUI 저장 실패라면 입력 보존과 재시도 가능 여부를, 작업 요청이라면 중복 실행 여부를 확인한다.

## Source Code Naming and Declaration Rules
- 프로젝트에서 정의하는 함수·변수·파라미터·상수의 이름은 의미 있는 영어 단어 **3개 이상**으로 구성한다.
- 언어 관례에 따라 `snake_case`, `camelCase`, `UPPER_SNAKE_CASE`를 사용한다. 예: `calculate_party_reward`, `currentPlayerHealth`, `FIELD_RECOVERY_PER_MINUTE`.
- 단어 수를 맞추기 위한 무의미한 접두사·접미사를 붙이지 않고 역할·대상·의미가 드러나도록 이름을 정한다.
- 선언부는 언어의 유효 범위와 의존 관계를 지키면서 코드 전반부에 처리 로직보다 앞서 배치한다. 공통 상수와 설정은 모듈 상단 또는 전용 constants/config 모듈에 모으고, 선언 목적과 사용 맥락을 이해하는 데 필요한 주석을 함께 둔다.
- 주석은 한국어로 작성하고 처음 참여하는 개발자의 온보딩을 기준으로 한다. 코드만으로 알기 어려운 목적·도메인 맥락·제약·주의할 부작용을 설명하고, 코드의 동작을 그대로 반복하는 주석은 피한다. 코드 식별자·표준 용어·고유명은 원문을 유지할 수 있으며, 변경 시 주석도 함께 갱신한다.
- 새로 작성하거나 수정하는 코드에 적용하며, 기존 전체 코드의 일괄 이름 변경은 별도 리팩터링으로 진행한다. 외부 API·DB 필드·프레임워크가 요구하는 식별자는 계약 변경 없이 임의로 바꾸지 않는다.
## 매직 스트링 금지

- 신규·수정 코드에서 매직 스트링을 금지한다. 상태·이벤트·서비스·명령 ID, 경로, 저장 키, 오류 식별자처럼 동작을 결정하는 문자열은 한 번만 사용해도 의미가 드러나는 상수·열거형·등록표에 정의한다.
- 기존 정의를 먼저 찾고 같은 계약은 한 곳에서 관리한다. 한 모듈에서만 쓰면 해당 모듈 상단에, 여러 모듈이 공유하면 소유 도메인의 공용 모듈에 둔다. 등록표에서만 쓰는 키는 해당 표에 직접 선언할 수 있다. 값이 같아도 의미와 변경 주기가 다른 항목은 분리한다.
- 사용자에게 보여 주는 문구, 언어·프레임워크 표준값, 선언부의 API 필드명, 외부 계약을 독립 검증하는 테스트 기대값은 직접 쓸 수 있다. 화면 문구를 분기 조건으로 쓰지 않는다. 오류 코드가 없는 기존 연동은 호환 판정을 한 곳으로 모은다.
- GUI의 서비스·명령은 [관리 식별자](gui/managementIds.mjs), 공통 요청 경로는 [관리 경로](gui/managementPaths.mjs)에서 먼저 찾는다. 콜백이 접두사를 붙이는 경우 조합 책임을 한곳에 두고 최종 전송값을 확인한다. 화면 영역명과 서버 명령명은 철자가 같아도 별개로 관리한다.
- 등록표에서 외부 입력으로 실행할 작업을 고를 때는 `Map`이나 `Object.hasOwn`으로 등록 여부를 확인한다. 누락되거나 알 수 없는 종류를 임의의 쓰기 명령으로 대체하지 않는다.
- 검토 시 문자열의 정의와 호출부를 함께 확인한다. 기존 코드는 해당 흐름을 수정할 때 순차 적용하고, 전송값·저장 형식과 알 수 없는 값의 처리 결과가 유지되는지 검증한다.

## Frontend Layout Rules
- Do not hard-code layout constants inside frequently called functions.
- Manage layout values as top-level constants or in a dedicated `constants` module.
- Layout functions should only combine constants and compute derived values.
## Commit Message Rules
- All commit messages must follow **Conventional Commits**.
- Default format: `type(scope): description` or `type: description`.
- `type`과 선택적 `scope`는 영어로 작성하고, 설명(description)과 본문(body)은 한국어로 작성한다. 코드 식별자·표준 용어·고유명은 원문 표기를 유지한다.
- 예: `feat(party): 파티원 보상 분배 규칙 추가`.
- AGENTS.md-related commits follow the same rule.
## Image Commit Rules
- For image commits, verify only:
  - File exists
  - Filename matches
  - Destination path matches
## Script Logging Rules
- Workflow scripts must emit stepwise trace logs.
- Keep a consistent log format including `timestamp/area/stage`.
- On failure, print failing line/command via `trap` or equivalent.
- Long-running jobs must emit heartbeat logs at least every **5 seconds**.
- Heartbeat should include progress summary; during stalls include recent logs/line count/warnings and resource/artifact changes.
- Persist execution logs to file and print tail on failure.
## Security/Ops Baseline
- Never commit secrets.
- Enforce least-privilege IAM.
- Maintain alerts, dashboards, and runbooks.
- Never store secrets/tokens/sensitive keys in `env` files including `.env.local`.
- Keep repository/workflows/tests free from `OPENAI_API_KEY` dependency.
## Change Management
- Explain architecture/deployment/cost-impacting changes against this document.
- For exceptions, document reason, duration, and mitigation.
- Default image commit review is filename/path check only.
## Workflow Model Policy
- Nodes must not select models from user input.
- Model selection must be fixed by code/pipeline configuration.
- 프롬프트에는 의미가 충돌하거나 스타일을 오인시킬 수 있는 표현을 넣지 않는다. 예를 들어 포즈 정밀도를 뜻하는 `pixel accurate` 대신 `match the pose precisely`처럼 작성하고, `pixel art`와 혼동될 수 있는 표현은 명시적으로 피한다.
- 생성 실험은 최종 프롬프트 원문·단어 수·해시를 실행 기록에 보존하고, 프롬프트 변경마다 1프레임 샘플로 먼저 검증한 뒤 배치 생성으로 확대한다.
- Use `.model` only as model download/cache directory.
- Validate model input/output schemas strictly; fail fast on violations.
- Accept only allowed output formats; disallow permissive recovery parsing.
- If rules conflict, model card I/O policy takes precedence.
- For Musician-Llama nodes, prioritize natural-language input + pipe/comma MIDI tuple contract.
- 모델 추론 연산은 AMD GPU의 ROCm 환경에서 수행한다. GPU를 사용할 수 없을 때 CPU 추론으로 대체하지 않고 명확한 원인과 함께 즉시 실패한다. 기존 NVIDIA CUDA 실행 환경은 사용하지 않는다.
- AMD 추론 환경 확인과 CUDA 이전 시 메모리 영역·데이터 단위·dtype·어텐션·수치 검증은 [ROCm 추론 가이드](docs/rocm-inference.md)를 따른다. 모델별 실행 정책과 검증 범위는 아래 규칙과 각 생성기 문서를 함께 확인한다.
- 개발 호스트는 2026-11-14 기준 AMD Ryzen AI Max+ PRO 395와 Radeon 8060S(`gfx1151`), Ubuntu 26.04.1 LTS, Python 3.14.4를 사용한다. 호스트 `rocminfo`에서 ROCm GPU 인식을 확인했다. 환경은 변경될 수 있으므로 작업 전에 다시 확인한다.
- AMD 모델 실행과 준비는 해당 GPU·OS·Python에 맞는 ROCm PyTorch 및 전처리 런타임을 검증한다. PyTorch의 `torch.cuda` API는 ROCm에서도 사용하므로 이름만으로 NVIDIA 전용 여부를 판정하지 않는다. CUDA 전용 확장·ONNX 실행 공급자·OpenCV 전처리는 AMD 지원 여부를 별도로 확인한다. 패키지 설치가 기존 ROCm PyTorch를 다른 빌드로 교체하지 않도록 확인한다.
- CUDA에서 ROCm으로 생성기를 이전할 때 실행 완료·출력 파일 존재·유한한 최종 출력만으로 수치 정확도나 생성 품질을 승인하지 않는다. 해당 모델의 실제 입력·정밀도·텐서 크기·마스크·캐시·시드와 GPU 환경을 기록하고, 중간 활성값·어텐션 출력·생성 점수와 최종 결과의 NaN·무한대를 확인한다. 비정상 값이 있으면 원인과 발생 단계를 기록하고 실패 처리하며 임의 치환하거나 결과를 정상 완료로 표시하지 않는다. 음악·이미지·영상의 품질은 별도로 청취·시각 검수한다.
- ROCm 어텐션에서 유한한 Q·K·V로 NaN이 나오면 실제 문제 입력과 마스크를 보존하여 같은 GPU의 기본 SDPA와 수학 SDPA를 비교하고, 입력 모양·정밀도·GPU·ROCm·PyTorch 버전과 결과를 기록한다. HeartMuLa 코드북 디코더에서는 기본 구현의 NaN과 동일 입력에서 수학 구현의 정상 출력을 관측하여 해당 디코더에만 수학 SDPA를 적용했다. 이것이 모든 ROCm 환경이나 모든 어텐션에 같은 문제가 있다는 뜻은 아니며, 내부 커널의 근본 원인은 미확인이다. 대체 구현을 적용할 때는 영향을 받는 경로에 한정하고 실제 생성·결과 품질과 메모리·속도를 다시 검증한다. GPU 부족을 이유로 CPU 추론이나 자동 양자화·오프로드로 우회하지 않는다.
- GPU 메모리 할당 옵션은 PyTorch와 GPU를 초기화하기 전에 설정하고 실행 기록에 실제 적용값을 남긴다. HeartMuLa 어텐션 NaN은 `False`에서도 재현됐으므로 할당 옵션을 일률적 원인으로 단정하지 않고 모델별로 분리 검증한다.
- VRAM 절감을 위한 CPU 메모리 오프로드는 허용한다. 가중치를 CPU RAM에 대기시키고 연산 시 GPU로 옮기는 모델·레이어 단위 오프로드와 단계별 GPU 로드·해제를 사용할 수 있다. CPU 추론 금지를 CPU 메모리 오프로드 금지로 해석하지 않는다.
- 비양자화 이미지 생성·편집 모델은 CPU 오프로드 없이 AMD GPU에서 실행한다. GPU 메모리가 부족하면 자동 오프로드·양자화·CPU 추론으로 대체하지 않는다. GPU 대기열은 오프로드 실행과 별도의 메모리 프로필을 사용한다.
- 외부 구현의 `offload` 옵션은 실제 연산 장치를 확인한다. 텍스트 인코더 등 모델 구성요소를 CPU에서 연산하는 방식은 CPU 메모리 오프로드와 구분하며 위 GPU 추론 규칙을 적용한다.
- GPU 상태 확인·모델 준비·GPU 추론은 샌드박스 밖에서 실행한다. 샌드박스 내부 접근 실패를 GPU 부재로 판단하지 않으며, 외부 실행에서도 GPU를 사용할 수 없을 때 명확한 원인으로 즉시 실패한다.
- All music pipelines must prepare model artifacts before execution.
- If prepare fails, fail immediately (no fallback) and print `model_id/model_root(or download_tmp_dir)/model_path(or bundle)/binary path` to stdout.
- On successful prepare, log resolved output path and reuse it in runtime.
- MIDI node defaults:
  - `MUSIC_MIDI_COMPOSER_MODEL_ID=Ghanibhuti/Musician-Llama-3.2-1B-Instruct`
  - `TEXT2MIDI_MODEL_ROOT=.model/music_midi_composer`
- Recommended model prepare entrypoints:
  - Ollama: `workflow.nodes.music_structure_plan.runtime.prepare`
## Fail-Fast Rules
- Do not add/keep fallback logic by default.
- Unsupported input/missing dependency/invalid state must fail fast with explicit root-cause exception.
- Prefer explicit exceptions over implicit failure return values.
- Quality threshold misses (for example MIDI diversity) are not hard failures; record as `WARN` + `quality_warnings` and continue.
- Final quality approval is the user’s responsibility.
## Repository Boundary
- 이 저장소는 AI 제작 노드·파이프라인, 관리도구와 Hermes 연동을 관리한다.
- 다른 저장소의 소스 또는 상대 경로를 런타임 의존성으로 사용하지 않는다.
- 프론트엔드와 백엔드는 버전이 있는 HTTP API로 연결한다.
- 워크플로우 산출물은 검수 후 명시적으로 전달하며 프론트엔드에 직접 쓰지 않는다.
## Design Document Ownership
- 비공개 기획·설계는 주제별 비공개 문서 저장소에서 관리한다.
- `slime-workflow`는 생성기·제작 파이프라인, 리그·모션·리타깃, 산출물 검증·변환·내보내기, 관리도구·에이전트·실행 환경의 공개 기술 설계를 구현과 함께 관리한다. 공통 절차는 해당 저장소의 `docs/`와 루트 README에, 생성기별 사용법과 검증 기준은 해당 생성기 문서에 둔다.
- 한 문서에 기술 규격과 게임 전용 정보가 섞여 있으면 주제별로 분리한다. 등록 에셋의 원본·불변 버전·출처는 `slime-assets`, 게임 판정과 런타임 동작 명세는 `slime-system-docs`, 공통 서버 구현은 `slime-server`, 공식 운영 설정·비공개 제작 지침은 비공개 작업공간에서 관리한다.
- 이관 전에는 기존 원본에서만 수정한다. 이관할 때는 대상 저장소의 구현과 기존 문서를 대조하고, 고유한 결정과 제안 상태를 보존한다. 참조·색인·소비 경로를 갱신하고 검증한 뒤 이전 원본을 제거한다.
- Hermes 대화·게이트웨이·MCP의 사용 절차는 `docs/management-clients.md`, 서비스 경계·작업 이력·GPU 대기열과 검증 기준은 `generators/hermes_agent/README.md`에 둔다. 제안과 현재 지원 범위를 구분하며 완료된 개편 과정은 Git 이력에서 확인한다.
- 공개 `slime-frontend`와 `slime-workflow`에는 비공개 설계의 원본·복제본·요약본을 커밋하지 않는다. 게임 내부 기획, 제작 지시·내부 프롬프트, 실제 대화·로그와 비공개 운영 정보는 공개 기술 문서에서 제외한다. 공개판 실행·검증에 비공개 문서를 요구하지 않는다.
## Base Data Format
- 프로젝트의 기본 데이터·콘텐츠 테이블·설정 파일은 JSON보다 YAML(`.yaml`)을 우선 사용한다.
- 동일 데이터의 YAML·JSON 원본을 중복 관리하지 않는다.
- 데이터 로딩 시 필수 필드·자료형·허용 값·알 수 없는 필드·중복 키를 엄격히 검증하고, 오류는 명확한 원인과 함께 즉시 실패시킨다.
- API 요청·응답, DB 저장 표현, 도구·표준이 요구하는 JSON 파일과 생성 산출물은 해당 계약을 유지한다. 예: `package.json`, `tsconfig.json`, glTF 및 에셋 sidecar.
- 기존 파일은 관련 작업에서 소비 코드·검증·배포 구성을 함께 변경할 때 전환하며, 확장자만 일괄 변경하지 않는다.
## Generator Default Data Tracking
- 생성기에서 사용자가 실행 시 직접 입력·첨부하지 않는 제작 기준 데이터는 반드시 Git으로 추적한다. 기본·공통·방향별 보조 프롬프트, 템플릿, 예시 문구, 프리셋, 기본 파라미터, 참조 매핑과 이를 선택하는 설정을 포함한다.
- 이러한 원본을 `.local/`, `.tmp/`, Git 제외 경로 또는 작업자 개인 파일에만 두지 않는다. 생성기가 소유한 추적 경로를 사용하고, 설정 파일만 추적하면서 실제 참조 파일을 추적하지 않는 구조도 금지한다.
- 새 생성기를 추가하거나 기존 설정·프롬프트를 변경할 때 참조 경로를 끝까지 확인한다. `git check-ignore`로 제외 여부를, `git ls-files` 또는 스테이징 상태로 실제 추적 여부를 확인하고 관련 원본·소비 코드·설정을 함께 변경한다.
- 사용자가 입력한 실행별 프롬프트·첨부 파일, 생성 결과·로그, 모델 가중치·캐시는 이 규칙의 원본 데이터와 구분하며 기존 보관 정책을 따른다. 인증정보·비밀값을 Git에 넣으라는 의미가 아니다.
- 비공개 설계 자료와 생성기 실행용 기본 데이터를 구분한다. 생성기에 채택된 실행용 기본 프롬프트는 이 절에 따라 버전 관리하며, 아래 실험·비공개 설계 문서 규칙을 이유로 Git 추적에서 누락하지 않는다.

## 맵 타일 소유권
- 에셋 종류별 상세 관리 규칙은 [에셋 저장소 지침](../slime-assets/AGENTS.md)을 따른다.
- 지형 타일 원본은 `slime-assets/assets/tiles/`이며 ID·버전·경로·출처·SHA-256은 `content.asset_registrations`와 소유자별 YAML 원장에서 관리한다. 생성·크롭·후보·로그는 `slime-workflow`에 두고 사용자가 선택한 결과만 에셋 저장소에 등록한다.
- 게임과 관리도구는 각각 등록 원본을 검증해 사용한다. 특정 맵에 적용할 때 양쪽의 선택·검수 경로를 갱신하고 에셋 버전·해시가 일치하는지 확인한다. 게임에만 적용한 상태를 검수 화면에도 반영한 것으로 보고하지 않는다.

## Asset Generation and Output Ownership
- `slime-workflow`는 에셋 생성 방식·모델 준비·제작 노드·파이프라인·검증·export를 관리한다.
- 채택된 에셋의 원본 위치는 에셋 종류별 소유권을 따른다. 에셋 보관과 게임 런타임 채택은 구분한다.
- 생성 과정의 중간 결과물(관절 모션·SMPL 피팅 결과·Depth·마스크·보정 전 프레임 등)은 `slime-workflow`에 보관한다. 실행별 경로와 출처를 유지하고 최종 전달 에셋과 구분한다.
- 승인된 현행 모션·리그·피팅 산출물은 `slime-workflow`의 재사용 가능한 제작 자산이다. 실행별 임시 파일로 취급하지 않고 식별자·불변 버전·출처·호환 정보를 관리하며 캐시 정리로 삭제하지 않는다.
- 동일 모션·피팅 산출물을 방향별 렌더와 호환되는 외형 생성에 재사용한다. 리그·관절·체형·좌표계·단위·프레임률 등의 호환 조건이 달라지면 재검증하고 필요 시 새 버전으로 피팅한다.
- 실행 기록은 재사용 자산의 식별자·버전·해시를 참조한다. 모델 다운로드·캐시만 `.model`에 두고 재사용 자산·실행 산출물·임시 캐시의 보관 경로와 정리 정책을 구분한다.
- 비공개 제작 지침·내부 프롬프트는 공개 저장소 밖의 비공개 작업공간에서 관리하고 공개 에셋과 함께 복제하지 않는다.
## Unregistered Asset Experiments
- `.result` 디렉터리는 사용하지 않는다. 관리 생성기 이력에 속하지 않는 독립 실험 기록과 후보·중간 산출물은 `.tmp/test/*`에만 저장한다.
- 실험 결과는 반드시 `.tmp/test/<experiment-name>/<YYYY-MM-DD_HH-mm-ss>/*` 구조에 생성한다. 실험명은 생성기·검수기·패커 등 실험 목적과 실행 코드를 식별할 수 있는 안정적인 이름으로 정하고, 시각은 한국 시간(Asia/Seoul)을 사용하며 기존 결과를 덮어쓰지 않는다.
- 실행일시 폴더에는 실험 프롬프트, 참조 이미지, 생성 결과, 실행 로그와 모델·파라미터·출처 기록을 함께 보관한다.
- 실행기는 시작 시각·실행기 구분·출력 루트·입력 목록을 로그에 남기고, 완료 또는 실패 상태를 실행일시 폴더 안의 결과 기록에 남긴다. 실행 중 생성되는 하위 프레임·단계 산출물도 해당 실행일시 폴더 밖에 만들지 않는다.
- 실험 프롬프트는 해당 `.tmp/test/` 실행 폴더에서 작성·수정하고 커밋하지 않는다. 비공개 제작 설계 문서는 공개 저장소 밖의 비공개 작업공간에서 관리한다. 생성기에 채택된 실행용 기본·보조 프롬프트는 위 Generator Default Data Tracking 규칙에 따라 생성기 저장소에서 Git으로 추적한다.
- 후보는 정식 에셋 폴더·등록부·게임 런타임에 자동 등록하지 않는다. 사용자가 채택 또는 정식 등록을 지시하면 에셋 종류별 소유권에 따라 등록하고 관련 잠금 목록과 소비자를 갱신한다.
- `.tmp/`는 각 저장소의 `.gitignore`에 등록하며 후보·실험 산출물은 커밋하지 않는다.
- 이 규칙은 정식 등록되지 않은 후보·실험 에셋에 적용한다. 현행 승인된 리그 및 버전이 고정된 제작 자산은 기존 보관 정책을 유지하며 `.tmp` 정리 대상에 포함하지 않는다.
- 재사용 근거가 없고 폐기된 실험 프롬프트는 삭제한다. 현재 실행·재사용 근거가 확인된 제작 방식·정식 채택 에셋의 출처 기록만 유지하며 동일 프롬프트의 불필요한 복사본을 남기지 않는다.
## Animation Pose Reference
- 현행 캐릭터 애니메이션의 모션·포즈 준비는 Kimodo의 SOMA 렌더와 직접 포즈 또는 DWPose 경로를 사용한다. 모션 자산 ID·버전·해시·원본 프레임 번호·방향·투영과 변환 경로를 실행 기록에 남긴다.
- 이미지 생성 결과에서 추측한 관절이나 임의로 만든 포즈로 대체하지 않는다. 투영 관절 맵과 실제 OpenPose 검출 결과를 구분해 기록한다.
## Registered Workflow Asset Paths
- 정식 재사용 제작 자산은 Git 추적 대상인 `assets/` 아래에서 식별자·버전·출처·해시와 함께 관리한다. `.tmp/`에만 보관한 상태를 정식 자산 등록으로 간주하지 않는다.
- 승인 루프·모션·리그·포즈 맵의 바이너리와 manifest·선택 설정을 함께 커밋한다. 모델 가중치는 계속 `.model/`에 두고 커밋하지 않는다.
## Generation Record Retention
- 관리 생성기의 작업별 입력 사본·요청·시도·결과·로그는 `.local/generation-history/<서비스 ID>/jobs/<작업 ID>/`, 색인은 같은 서비스의 `index/`에 보관한다. 경로 결정은 `workflow/common/generation_storage.py`를 사용한다. 사용자 확인을 거친 생성 이력 삭제 외의 일괄 정리에서 제외한다. 이력과 이관 저널은 Git에 추가하지 않는다.
- 관리 생성기 이력과 독립된 후보·검수·재시도·패킹 기록은 `.tmp/test/<experiment-name>/<YYYY-MM-DD_HH-mm-ss>/`에 보관하며 자동으로 Git 추적 대상에 추가하지 않는다.
- 리포트 또는 현재 생성기에 직접 연결된 기록만 저장소 보존 대상으로 검토한다. 생성기 코드 사본·이름 또는 에셋 관리번호가 있다는 사실만으로는 직접 연결로 간주하지 않는다.
- 사용자가 저장소 추적·보존을 명시적으로 지시한 경우에만 해당 기록을 `report/` 또는 `baseline/generation-records/`에 사본으로 보관하고, 커밋 지시가 있을 때 커밋한다. 연결 대상·목적·출처·버전·해시를 기록한다.
- 직접 연결 근거가 없는 기존 생성 기록은 추적 경로에서 폐기한다. 기존 리포트 및 현행 승인된 제작 자산의 보관 정책은 유지한다.

## 스프라이트 소유권

“다음 에셋”은 [후보 선별 절차](docs/management-clients.md#다음-에셋-선별)에 따라 미작업 완료 영상만 고른다. 후보가 없으면 조회 범위와 결과를 보고하고 멈춘다. 재작업은 별도 요청에 따른다.

- 전투 시작 프레임 PNG는 대상별 베이스라인 폴더에 직접 저장한다. 기본 플레이어는 `baseline/player/garam/`를 사용하며 전투 프레임 공용 폴더를 만들지 않는다.
- 도시와 필드의 배경 베이스라인에는 지형과 시설을 담고 인물은 넣지 않는다. 생성·검수·채택 시 [배경 원화 기준](baseline/map-compositions.md#배경-원화-기준)을 따른다.
- 주요 사물의 베이스라인은 [캐릭터 스토리](baseline/README.md#캐릭터-스토리-주요-사물)에 포함한다. 도시·필드 문서에서는 해당 원본을 링크한다.
- [제작용 베이스라인](baseline/README.md)은 영상 생성 24fps, 시트 재생 12fps를 적용한다. 대상별 디렉터리에 개별 원본 파일로 보관한다. ZIP 등 압축 묶음을 만들지 않고 문서와 원장에서 각 파일을 직접 참조한다.
- 인간형 NPC와 인간형 적의 전신·시작 프레임 제작 및 검수는 `docs/character-baseline-body-first.md`의 ‘전신과 야외 대기 검수’를 따른다. 생성 입력에 체형 마네킨 PNG를 첨부하고 정면 측정과 사선 비교를 각각 기록한다. 기존 외형과 복장을 유지하며 후보 채택 전에는 원장과 영상 입력을 바꾸지 않는다.
- 인간형 적과 몬스터는 플레이어와 반대인 왼쪽을 향한다. 야외 대기·걷기의 등록 방향은 플레이어가 오른쪽 사선(`down_right`), 적이 왼쪽 사선(`down_left`)이다. 인간형 적의 전투 준비·공격·피격은 왼쪽 정측면으로 맞춘다. 무기는 캐릭터 본인의 오른손으로 잡고 롱소드는 오른손을 가드 바로 아래에, 왼손을 손잡이 끝에 둔다. 동작별로 실제 그림을 확인한다. 오른쪽을 향한 적은 원본을 보존하고 등록용 시트에서만 셀별로 한 번 좌우 반전한다. 반전하면 왼손 주파지가 되는 전투 입력은 왼쪽 정측면·오른손 파지로 다시 제작한다. 반전 시 프레임 순서와 시간을 유지한다. 셀 내부 앵커 X는 `셀 너비 - 기존 X`로 변환하고 Y는 유지한다.
- 몬스터 스프라이트 최적화는 등록 체급에 따라 프레임 한 칸의 세로 상한을 소형 128px, 중형 256px, 대형 384px, 초대형 512px로 정한다. 캐릭터는 256px을 유지한다. 기본 여백은 상하좌우 각각 2px로 상한에 포함한다. 전체 프레임에 같은 배율을 적용하고 작은 원본은 확대하지 않는다. 베이스라인과 게임 표시 높이는 유지한다.
- 게임용 스프라이트 에셋을 준비할 때 반복 동작은 별도 요청 없이 루프 개선과 루프 압축 검토까지 진행한다. 원본에서 직접 6fps 시트와 검수 GIF만 만든다. 12fps 중간 시트·비교본·GIF·생성 이력은 만들지 않는다. 기존 이력과 원본 영상의 FPS는 유지한다.
- 마지막→첫 프레임의 자세와 이동 속도를 주기 안의 인접 프레임과 비교해 시작점과 프레임 간격을 조정한다. 대기·전투 준비는 발을 고정하고 호흡과 무기 움직임을 살린다. 걷기는 양발의 접지 순서와 보폭을 유지한다. 최종 6fps 시트를 두 주기 이상 검수하고 끊김·떨림·잔상이 남으면 다시 보정한다. 공격 등 단발 동작은 타점과 복귀 동작을 보존하고 반복으로 바꾸지 않는다.
- 루프 압축 검토는 반복 동작에만 적용한다. 중복되거나 움직임이 거의 없는 셀을 덜어낸 후보와 개선본을 각각 6fps로 두 주기 이상 비교한다. 프레임 수를 고정하지 않고 경계 속도, 발 접지, 호흡과 무기 궤적을 확인한다. 전후 프레임 수와 재생 시간, 제외한 셀 번호(1부터), 추천 근거를 보고한다. 자연스러운 후보가 없으면 개선본 유지를 권한다. 압축본은 사용자가 선택한 경우에만 적용한다.
- 걷기는 같은 발이 다시 같은 방향으로 닿을 때까지를 한 주기로 잡는다. 양발이 각각 들려 앞으로 나가고 체중을 받는지 확인한다. 프레임 차이가 작아도 접지·발 들림·보폭이 사라지는 압축은 권하지 않는다. 제자리 흔들림만 남는 원본은 문제 구간과 재생성 방향을 보고한다.
- 스프라이트 팔레트 배경 제거·축소 작업은 배치에서도 `gui/generatePaletteSheet.mjs`의 `generatePaletteSheet`로 생성한다. 축소 후 보정은 `refinePixels`에서 완료해 팔레트 기능이 최종본을 한 번만 자동 저장하게 한다. 별도 저장 명령을 실행하지 않는다. 반환된 `historyId`로 이력을 조회하고 검수 시트와 픽셀 일치를 확인한다.
- 축소·팔레트 적용 후 모든 셀을 밝고 어두운 배경에서 확대한다. 정수리·뒤통수·머리카락 안쪽의 흰점과 테두리 잔색을 주변 머리색으로 국소 보정한다. 눈·피부·장비의 밝은 부분과 검날, 투명 윤곽은 보존한다. 보정본에서 검수 GIF와 압축 후보를 다시 만든다.
- 스토리 대화 초상화와 표정 변형은 해당 인물의 채택된 베이스라인을 직접 입력해 그린다. 기준 이미지 선택과 검수는 [초상화 제작 지침](docs/character-baseline-body-first.md#스토리-대화-초상화)을 따른다.
- 캐릭터 원본은 `slime-assets/assets/characters/<character>/`의 `animations/`과 `emotion-cutins/`에 둔다. 기본 캐릭터는 가람(프로필 ID `garam`)이다. 원본 폴더는 `garam`이며 기존 애니메이션 등록 ID는 보존한다. 몬스터·구조물·빌보드는 에셋 저장소의 `assets/sprites/monsters/`, `assets/buildings/`, `assets/billboards/`에서 관리한다. 애니메이션 시트·재생·앵커·출처 메타데이터와 불변 버전은 함께 관리한다. 등록부에 ID·불변 버전·출처·SHA-256을 보존한다.
- 전투 컷인은 폐기했다. 전용 원본·표시 매핑은 등록부의 retired 이력으로 보존하고 신규 제작·활성 소비와 전용 프롬프트·프리셋·빈 작업 폴더 생성을 하지 않는다.
- 신규 채택·수정은 에셋 저장소에 먼저 등록하고 소비자 잠금 목록과 참조를 갱신한다. 생성 중간 결과·후보·로그·모델은 워크플로우의 보관 정책을 따른다.

## Direct Asset Consumption
- 프론트엔드 에셋 원본은 인접 `slime-assets/assets/`를 직접 참조한다. 프론트엔드 전달 사본은 만들지 않는다.
- 프론트엔드 잠금 목록의 `path`는 논리 식별 경로이며 `source_path`·SHA-256으로 원본을 검증한다. 준비 명령은 사본을 생성하지 않는다. UI 이미지·라벨·컷인 설정은 `slime-assets/assets/ui/`에 둔다.
- Vite 개발 서버는 원본을 제공하고 배포 빌드는 해시 파일명으로 번들링한다. 워크플로우는 검수 게시 사본과 출처·해시를 유지한다.

## Building Sprite Standard
- 건물용 벽·문·창문·지붕 타일은 폐기한다. 신규 건물은 `slime-assets/assets/buildings/`의 완성형 스프라이트로 등록하고 사용한다.
- 지형용 바닥·절벽 타일과 건물 스프라이트는 구분하며, 블록 조립용 건물 타일 카탈로그·프리팹·로딩을 재도입하지 않는다.

## Terrain Tile Organization
- 지형 타일은 `slime-assets/assets/tiles/terrain/road/`(도로)·`slime-assets/assets/tiles/terrain/non-road/`(통행 가능한 비도로)·`slime-assets/assets/tiles/terrain/blocked/`(진입 불가)로 구분한다. 도로에는 흙길·벽돌길·석판·포장 타일을, 비도로에는 풀·노출 바위 지면 등을, 진입 불가에는 물·큰 바위·나무 밑동·절벽 벽면을 둔다. 실제 셀 통행 판정은 백엔드 맵 데이터를 따른다. 마을별 하위 경로는 만들지 않는다.
- 경로 변경 시 등록부·잠금 목록·게임과 검수 참조를 함께 갱신하고 기존 ID·버전·출처·SHA-256을 유지한다.

## Map Original Direct Consumption
- 맵 배치·통행·연결·시작점·이름의 관리 원본은 `slime-assets/assets/maps/`다. 기존 백엔드 `config/`의 맵 원본 및 워크플로우 검수용 맵 JSON 사본은 폐기한다. 맵 데이터와 이미지의 소유권을 구분한다.
- 백엔드는 `map-data.lock.yaml`으로 해시를 검증하여 원본을 직접 읽고 버전이 있는 HTTP API로 게임에 제공한다. 워크플로우도 에셋 등록부의 동일 원본 YAML과 타일 이미지를 직접 읽어 제공하며 맵·타일 사본을 만들지 않는다.
- 설계 문서와 생성·컴파일 결과는 기획·후보 자료다. 원본 갱신은 에셋 저장소 등록부와 소비자 잠금 목록을 함께 수정한다. 배포 시 원본 경로는 `SLIME_MAP_ASSET_ROOT`로 명시하며 누락 시 즉시 실패한다.

## Map Modeling Thumbnail Reference
- 도시·필드 맵을 신규 모델링하거나 지형·건물·소품·식생을 수정할 때 해당 맵의 등록된 월드맵 썸네일을 먼저 확인한다. `slime-assets/assets/ui/world-map/thumbnails.yaml`에서 맵 ID로 조회하고 에셋 등록 테이블(`content.asset_registrations`)의 관리 ID·버전·경로·SHA-256과 대조한다.
- 썸네일은 256×256, 1:1 비율의 특징 표현이다. 색감·분위기·대표 지형·재료·실루엣을 모델링의 시각 참고로 사용하며, 세부 오브젝트 수·배치·축척·카메라를 그대로 복제하지 않는다. 배치·통행·연결·시작점은 등록된 맵 원본과 승인된 설계 기준을 따른다.
- 제작·검수 기록에 참조한 썸네일 ID·버전·해시와 반영할 특징을 남긴다. 누락·해시 불일치·설계 충돌은 명시하고, 썸네일에 맞추기 위해 이동 경로나 맵 원본을 임의 변경하지 않는다.
- 승인된 맵 화면 검수에서는 8770 공용 맵 검수 화면과 썸네일을 비교해 대표 특징과 색감이 드러나는지 확인하고, 통행·연결·가림·게임 카메라 가독성은 별도로 검증한다. 상세 절차는 [맵 제작 시 썸네일 참조](docs/map-sprite-output-guide.md#맵-모델링의-썸네일-참조)를 따른다.

## Regression Test Automation
- 테스트 범위는 변경 영향과 위험에 비례하여 정한다. 가벼운 수정 뒤 전체 회귀를 관성적으로 실행하지 않는다. 실행 전 영향받는 기능과 필요한 검사 범위를 짧게 명시한다.
- 개발 중에는 변경 부위에 필요한 선별 테스트를 우선한다. 전체 또는 광범위한 그룹 회귀는 반복 실행하지 않으며, 마무리 단계에서 변경 범위·위험·실패 근거 또는 사용자의 명시적 요청이 필요할 때 실행한다.
- 문서·주석·표시 문구만 바꾸면 diff·형식·링크 확인을 기본으로 하고 실행 테스트는 생략할 수 있다. UI 배치·상태 수정은 해당 콜백/컴포넌트 검사를 수행한다. 생성기 하나의 수정은 해당 생성기와 직접 연결된 계약 검사로 한정한다.
- 공용 코드 수정도 실제 소비 경로를 기준으로 관련 테스트를 선택한다. 전체 회귀는 광범위한 구조·의존성·공용 계약 변경, 영향 범위가 불명확한 실패, 또는 사용자의 명시적 전체 검사 요청에 근거가 있을 때만 실행한다. 전수 검사 목표가 있다는 이유로 매 수정마다 전체 회귀를 실행하지 않는다.
- 필요한 검사가 통과하면 새 변경·실패·해결되지 않은 위험이 없는 한 같은 검사를 반복하거나 범위를 확대하지 않는다. 검증을 위해 저위험 구현을 그대로 반복하는 테스트를 추가하지 않는다. 실행한 범위와 생략한 검증의 한계를 정확히 보고한다.
- 기존 회귀 실행기는 성공 시 통과·실패·오류·건너뜀 수, 종료 코드, 소요 시간과 결과 경로만 짧게 출력한다. 성공 로그·경고·개별 테스트 목록은 콘솔에 나열하지 않는다.
- 실패 시 실패·오류 테스트 식별자와 해당 오류만 제한된 길이로 출력한다. 전체 로그·실행기 오류·heartbeat·JUnit·종료 코드는 파일에 보존한다. 보고서 누락·손상은 집계 불가로 명시하고 원래 종료 코드를 유지한다. 상세 진단은 저장 로그에서 필요한 부분만 읽는다.
- 회귀검사는 자동화 스크립트를 통해 실행한다. 스크립트가 검사 실행·로그 저장·종료 코드 보존·최종 결과 요약을 담당한다.
- 에이전트는 회귀검사 실행 중 진행률·프로세스·세션·로그를 반복 조회하거나 모니터링하지 않는다. 진행 상황 보고를 위한 polling·tail·대기 루프도 만들지 않는다.
- 실행 후에는 다른 작업을 진행한다. 자동화의 완료 통지가 도착하거나 사용자가 결과 확인을 요청하면 저장된 최종 결과를 확인한다. 결과가 없다는 이유로 실행 상태를 추적하거나 같은 검사를 다시 시작하지 않는다.
- 단계별 로그와 heartbeat가 필요한 경우 자동화 스크립트가 파일에 기록하며, 에이전트의 실시간 모니터링으로 대신하지 않는다.

## Shared Map Renderer Ownership
- 모든 검수 화면·캡처는 8770 워크플로우의 공용 경로로 통일한다. 명령 게이트웨이와 8770이 소유하는 내부 UI 프로세스는 별도 검수 진입점이 아니다. 8788 등 별도 포트의 임시 검수 서버·독립 게시 경로를 만들지 않는다. 8770이 중단되어 있으면 정식 실행 경로를 확인하며 별도 서버로 우회하지 않는다.
- 마을맵·필드맵 검수는 하나의 공용 기능 체계로 관리한다. 신규 기능·버그 수정 시 양쪽 소비 경로를 확인하고 반복되는 UI·명령·상태 처리·수명 정리를 공용 구현에 반영한다. 페이지별 복사본이나 맵 종류별 동일 기능의 별도 구현을 추가하지 않는다. 종류별 차이는 데이터·옵션·명시적인 어댑터로 한정하고, 공용화할 수 없는 예외는 이유와 소유 위치를 문서화한다.
- 공용 검수 기능의 소유 파일은 [맵 검수 공용 기능 경계](workflow/README.md#맵-검수-공용-기능-경계)를 따른다. 마을·필드별 요청이라도 먼저 기존 공용 소비 경로를 확인하고, 옵션·데이터 차이로 처리할 수 있는 기능은 별도 페이지 구현으로 분리하지 않는다.
- 마을·필드 맵 검수의 반복 기능(화면 맞춤·회전·확대·이동·표시 옵션·상태 갱신)은 공용 검수 UI와 브라우저 어댑터에서 관리한다. 맵별 페이지에 복제하지 않으며 지형·건물별 경계 계산과 렌더러 입력 차이만 분기한다. 공용 기능 변경 시 마을·필드 양쪽의 동작을 검증한다.
- 필드·마을·전투 공용 렌더링과 번들 생성의 원본은 `slime-engine`이다. `slime-frontend`는 타일과 시트 선택, 번역, 카탈로그 등 게임별 어댑터를 소유한다.
- 필드와 전투는 같은 engine_version을 사용한다. manifest에서 어댑터 버전과 SHA-256을 검증한다. 크기 상수는 채택한 필드 manifest의 metrics를 소비한다.
- `gui/ui/map/vendor/field-renderer/`와 `gui/ui/battle/vendor/battle-renderer/`는 버전 고정 배포본이다. 번들을 직접 편집하지 않는다. 설치는 `workflow/renderer_release.py`로 양쪽을 함께 검증한다.
- 워크플로우는 맵·에셋 조회, 검수 UI, 카메라 조작, 선택·캡처, 렌더 객체 수명 연결을 담당한다. 렌더링 규칙과 상수를 복제하지 않는다.
- 맵·타일 관리 원본은 계속 `slime-assets`다. 렌더러 소유권 변경을 이유로 원본 에셋이나 맵을 프론트엔드·워크플로우에 복제하지 않는다. 검수 실행 시 다른 저장소 소스를 직접 import하거나 빌드하는 런타임 의존성을 만들지 않는다.

- 워크플로우 vendor에는 최신 채택 배포본 하나만 유지한다. 소비 버전은 해당 `manifest.yaml`에서 읽고 게시 시 버전 URL로 변환한다. 과거 배포본은 Git 이력으로 보존한다. 번들에 포함된 `field-surface`는 별도 vendor 사본을 유지하지 않는다.

## ROCm Common Operating Standard
- ROCm 생성기 작성·이식·수정 전 [SDPA 수치 사례](docs/rocm-nan-cases.md)와 [TLB 재매핑 비교](docs/rocm-driver-kernel-comparison-2026-11-19.md)를 확인한다. 색 얼룩·노이즈 등 유한 출력의 손상도 검사하고, 동일 Q/K/V의 SDPA 오차와 메모리 주소 재사용 오류를 분리해 진단한다. 우회는 재현된 경로에 한정한다.
- 모든 현행·신규 ROCm 생성기의 준비·실행·변경·장애 조사는 [ROCm 공통 운영·재발 방지 규칙](docs/rocm-inference.md#공통-운영재발-방지-규칙)을 따른다. 환경·입력 기록, 적용 가능한 주요 경계의 비유한 값 실패 처리, 최초 발생 경계 진단, 경로 한정 변경과 대표 실행·반복 검증을 포함한다.
- 이 기준은 기존 생성기의 구현 완료 선언이 아니다. 생성기 변경 시 적용 여부와 미구현 사항을 확인·기록하며, 실행 성공·유한값·품질·원인 해결을 구분한다. 모델별 예외와 미검증 범위는 명시한다.

## ROCm Numerical Case Records
- NaN·무한대 조사와 해결책은 [ROCm NaN 사례집](docs/rocm-nan-cases.md)에 Git 근거·실제 관측·적용 범위·회귀 검증·미해결 사항을 구분해 갱신한다. 보호 검사나 짧은 성공을 근본 원인 해결로 기록하지 않는다.

## ROCm 드라이버 변경 시 재매핑 점검
- GPU 드라이버·커널·ROCm/HSA를 설치하거나 변경할 때는 사용 전후 환경과 버전을 기록하고 [ROCm 드라이버 점검 원칙](docs/rocm-inference.md#드라이버-설치와-갱신-후-점검)을 따른다. 실제 변경을 하기 전 복구 가능한 부팅 경로와 사용자 작업 상태를 확인한다.
- GPU가 유휴 상태일 때 `tools/rocm_diagnostics/check_vmm_remap.py`의 동일 주소 재사용·별도 주소 대조를 실행한다. 실패 또는 진단 불가는 통과가 아니며 결과를 보존한다. 통과만으로 모든 모델·입력의 안전을 보장하지 않는다.

## 캐릭터 스토리 삽화판

내장 이미지 생성 도구를 포함해 [삽화 준비와 검수](docs/story-illustration-rules.md#다음-삽화-준비)와 [장면별 검수](docs/story-image-review.md)를 적용한다.

삽화판 원장은 기존 JSON·YAML·MD에 집중한다. 정보별 원본을 하나만 두고 관리도구와 테스트는 해당 원본을 읽는다. 작업 대기열·검수 집계·이전 이력을 별도 CSV로 생성하거나 보관하지 않는다.

과거 검수·이관 기록은 원장으로 사용하지 않는다. 현재 등록은 에셋 원장, 서버 채택은 잠금 목록, 재생은 현행 대본과 도달 경로, 제작 지시는 소유 에피소드에서 확인한다. 이전 판정은 비공개 Git의 당시 커밋과 ID로 조회한다.
