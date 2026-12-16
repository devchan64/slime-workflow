# 공식 Hermes 설치·운영 전환

> **2026-12-16 운영 결정** — 8770 웹 GUI에서 공식 Hermes Desktop의 `ws_slime` 공유 대화만 운영한다. 기존 SLIME 대화는 운영을 종료하고 원본 기록을 보존한다.

## 8770 공유 대화와 이전 기록

기준 커밋 `1f9f80da`에서 사용하던 SLIME 대화 화면은 종료했다. 기존 웹 주소로 접속해도 `ws_slime` 공유 대화가 열린다. 이전 세션 ID로 Desktop 대화를 만들거나 이력을 복사하지 않는다. 웹 입력창에서 **메뉴 → 대화 모델**을 열면 기본 로컬 Qwen과 OpenAI를 선택할 수 있다. OpenAI로 보내려면 외부 전송에 동의해야 한다.

- 이전 App 전용 GUI 모듈 36개와 관련 스타일, `@assistant-ui/react` 의존성을 제거했다. 공용 관리 화면과 GPU 보기, 도구 탐색은 유지한다.
- 8771 게이트웨이와 CLI가 공유하는 등록 목록 및 서비스에서 이전 대화 생성·전송·수정 등 11개 명령을 제거했다. 거부할 명령명은 `workflow/common/management_gateway.py`의 `RETIRED_HERMES_CHAT_COMMANDS`에 남겨 둔다. MCP에서도 이전 세션 생성과 전송 도구를 제거했다. 기존 MCP 연결에는 재연결 후 반영된다.
- 보관 이력 조회, 접수된 작업 처리·취소, 미전달 지시 복구와 미접수 요청 철회는 유지한다. 대기열 처리기가 기존 세션 저장소와 메시지 처리 함수를 사용한다. MiniMax 폼은 기존 제안의 참조 이미지 읽기 함수를 계속 사용한다. 공식 설정과 스킬, GPU 예약 순서, 대화 원본은 전환 대상에서 제외했다.
- 2026-12-16에 GUI 빌드, 선별 단위 테스트, 새 대화·이어쓰기와 모델 선택 계약을 확인했다. 8770에서 공유 목록과 본문, 보관 목록을 읽고 이전 생성·전송 요청의 HTTP 400 응답을 확인했다. 화면 검수와 실모델 대화, 실제 GPU 추론은 검증 범위에서 제외했다.

## 공식 설치 후 설정 스크립트

공식 Hermes v1.0.4 설치가 끝난 뒤 `slime-workflow` 루트에서 실행한다. 설치·업데이트는 기존 `./scripts/workflow.sh setup --scope hermes-official`에서 별도로 수행한다.

```bash
./scripts/configure-hermes.py --plan
./scripts/configure-hermes.py --apply
```

인자를 생략하면 계획만 확인한다. [설정 스크립트](../scripts/configure-hermes.py)는 공식 기본 프로필 `~/.hermes`에만 적용한다.

- 기본 모델은 로컬 `qwen3.8-27b-local`로 지정하고 8771의 기존 GPU 대기열 경로를 사용한다. `SLIME_QWEN_API_KEY`가 없을 때만 무작위 키를 만든다. 기존 키는 출력하거나 교체하지 않는다. OpenAI를 사용하려면 `~/.hermes/.env`에 `OPENAI_API_KEY`를 직접 설정한다.
- 한국어 언어팩을 복사하고 표시 언어를 `ko`로 지정한다. Git에서 관리하는 스킬 폴더를 기존 `skills.external_dirs` 목록에 추가한다. 다른 한국어 번역 파일이 이미 있으면 덮어쓰지 않고 중단한다.
- 공식 프로젝트 API로 저장소 상위 폴더를 `ws_slime` 프로젝트로 등록한다. 이미 연결된 동일 프로젝트는 재사용한다. 다른 프로젝트가 활성 상태라면 유지한다. 이름이나 기본 경로가 겹치면 기존 등록을 먼저 확인한다.
- MCP가 필요하면 `./scripts/workflow.sh setup --scope hermes-mcp`로 준비하고 위 명령 각각에 `--mcp`를 붙인다. `slime-hermes`가 없을 때만 추가한다. 기존 MCP 설정은 보존한다.
- 기존 `config.yaml`과 `.env`는 본인 소유이고 권한이 `600`이어야 한다. 변경되는 기존 파일은 `~/.hermes/slime-config-backups/slime-*`에 백업한다. 원복할 때는 출력된 백업과 비교해 변경된 설정만 복구하고, 새로 생성된 파일이나 프로젝트는 확인 후 별도로 정리한다. 백업에는 비밀값이 있을 수 있으므로 공유하지 않는다.
- 스크립트는 모델 요청이나 서비스 재시작을 수행하지 않는다. 새 프로필 설정이 반영되지 않으면 진행 중인 대화가 끝난 뒤 `hermes gateway restart`를 실행하고 Desktop을 다시 연다.

## Desktop·CLI의 기본 프로필

공식 Hermes v1.0.4의 로컬 `default` 프로필을 사용한다. Desktop 로그에서 `conn=local profile=default`를 확인했다. 이 호스트의 공식 게이트웨이는 사용자 systemd 서비스 `hermes-gateway.service`가 관리한다. SLIME은 이 서비스를 새로 실행하지 않는다. 기존 SLIME 대화 목록은 계속 아래의 격리 경로를 쓴다. 같은 모델을 사용하는 것만으로 대화가 공유되지는 않는다.

1. SLIME 관리 게이트웨이(127.0.0.1의 8771 포트)를 먼저 확인한다. 꺼져 있을 때만 `./scripts/workflow.sh gateway`로 기동한다. `hermes gateway status`로 공식 게이트웨이를 확인하고 실행 중이면 그대로 사용한다.
2. 새 설치에서는 [설정 예시](../workflow/domains/hermes_agent/official_defaults/config.example.yaml)의 model과 skills 항목을 `~/.hermes/config.yaml`에 병합한다. `~/.hermes/.env`는 소유자만 읽고 쓰게 하고 `SLIME_QWEN_API_KEY`에 무작위 32바이트의 소문자 16진수 64자를 한 번만 저장한다. 키를 Git이나 명령 인자에 넣지 않는다.
3. Desktop에서 Local 및 default를 선택한다. 기본 `custom / qwen3.8-27b-local`은 SLIME 관리 게이트웨이의 인증된 모델 경로에서 공용 GPU 예약을 기다린다. 기존 대화의 `hermes-local`과 새 이름은 같은 Qwen 3.8 27B를 사용한다. 주소의 `/hermes-local/v1`은 그대로 둔다. 대기 중에는 동일 요청을 다시 제출하지 않는다. 외부 fallback을 설정하지 않는다.
4. 외부 사용 시에만 공식 프로필의 `.env`에 `OPENAI_API_KEY`를 설정한다. 별도 **새 대화**에서 OpenAI 공급자와 `gpt-6.2-sol`을 명시적으로 선택한다. 공식 앱은 시스템 문맥과 도구 정보도 전송할 수 있다. 기존 이력을 외부에 보내지 않으려면 기존 대화에서 OpenAI로 변경하지 않는다. 복귀 시 새 대화에서 `custom / qwen3.8-27b-local`과 로컬 주소를 확인한다.
5. 원복할 때는 요청 종료 후 `~/.hermes/slime-config-backups/desktop-local-v1/`의 백업과 현재 파일을 비교해 model 블록을 이전 값으로 되돌리고 이번에 추가한 `SLIME_QWEN_API_KEY`만 제거한다. 이후 변경한 설정과 대화 DB는 유지한다. 이 호스트의 이전 주소는 포트 0이어서 독립 로컬 추론이 비활성화된다.

### 2026-12-16 화면 없는 검증

- 공식 게이트웨이에 Desktop과 같은 `source=gui`로 새 테스트 세션을 만들었다. 14시 51분 기존 5건 뒤에 GPU 예약 1건을 넣었고 15시 56분 Qwen 3.8 27B가 `SLIME-READY`로 답했다. 예약은 유휴 상태에서 자동 반환됐다.
- SLIME 관리 게이트웨이 재시작과 연결 재시도가 있었다. 모델 서버에서 시험 입력 처리 2회가 중단된 뒤 1회가 완료됐다. 연결 종료를 확인해 오래된 요청의 추론 시작을 막는 검사를 추가했다. 수정 후 선별 단위 테스트 38개가 통과했다. 장시간 실기 재시험은 하지 않았다.
- 공식 live 목록과 `hermes sessions list --all`에서 테스트 대화를 확인했다. 세션을 다시 열어 질문과 답변 각 1건을 확인했다. SLIME 일반 4개와 보관 72개 원본의 합산 해시는 같았다. 일반 메시지 155개를 조회했고, 보관 목록의 모든 페이지를 읽어 각 대화의 메시지 수와 보관 원본의 이력 총 99건이 일치함을 확인했다. 보관 해제나 기존 대화에 대한 전송은 하지 않았다.
- 이후 SLIME의 Python 3.14 환경에서 공식 클라이언트로 같은 세션을 열었다. 이전 답을 포함하지 않은 후속 질문에 Qwen이 `SLIME-READY 2`로 응답했다. 공식 Python 환경에서 다시 조회해 기존 두 메시지의 해시 일치, 전체 질문 2건·답변 2건과 접수 결과 일치를 확인했다. 모델 서버 기록은 입력 1건, 중단 0건이었다. 화면이나 SLIME 관리 명령을 거치지 않은 로컬 호환성 시험이다.
- 공식 공급자 설정에서 OpenAI 주소와 키를 확인한 뒤 별도 Responses API 요청으로 단문만 보내 `OK`를 받았다. 이후 로컬 주소와 인증 키 선택을 확인했다. Desktop 창에서의 모델 전환과 화면 표시는 검증하지 않았다.
- 8770에서 Qwen으로 `WS-CHECK-54`를 받은 뒤 유휴 상태인 공식 기본 게이트웨이를 재시작했다. 단일 서비스와 같은 프로필·모델·스킬 12개·MCP 설정을 확인했다. CLI 목록과 8770에서 같은 세션을 확인하고, 설치된 Desktop의 `CanonicalDesktopProtocol`로 공식 WebSocket에 연결해 대화를 재개했다. 이전 답을 입력하지 않고 숫자를 하나 올리도록 하자 `WS-CHECK-55`가 돌아왔다. Desktop 통신 경로와 8770에서 같은 세션의 메시지 4건을 확인했고 첫 2건의 해시는 동일했다. GPU 예약은 자동 반환됐다.
- 재시작 직후까지 기존 SLIME 대화 76개 파일의 합산 해시는 동일했다. 이후 일반 대화 4개가 보관 상태로 바뀌었다. 보관 주체는 확인하지 못했다. 76개 모두 읽혔고 해당 4개의 저장 메시지 135건과 조회 시 합치는 취소 요청 20건은 기존 표시 건수와 대화별로 일치했다. 기존 보관 대화 72개의 저장 메시지는 99건이었다. 임의로 복원하지 않았다.
- 설정 스크립트는 격리된 프로필에서 적용 및 반복 실행을 검증했다. 운영 프로필의 `--plan --mcp` 결과는 변경 사항이 없었다. 설정·프로젝트 대화·모델 연결·GPU 예약 관련 선별 테스트 55개가 통과했다.

공식 모드의 SLIME 대화도 프로필 키를 읽도록 변경한 뒤 OpenAI 준비 검사와 선별 테스트 40개가 통과했다. 설치된 Hermes로 Git의 설정 예시를 불러와 로컬 → OpenAI → 로컬 순서로 서로 다른 시험 키와 주소가 선택됨을 확인했다. 이 검사는 외부 요청을 보내지 않는다. 기존 저장소의 `.env`는 삭제하지 않았다.

## Desktop 한국어 표시

[한국어 언어팩](../workflow/domains/hermes_agent/official_defaults/locales/ko.desktop.yaml)은 Dante Labs의 MIT 라이선스 번역을 v1.0.4에 맞춰 보완했다. 기존 사용자 번역이 있으면 먼저 백업한다. 저장소 루트에서 다음을 실행한 뒤 공식 게이트웨이가 유휴 상태일 때 재시작하고 Desktop을 다시 연다.

```bash
mkdir -p ~/.hermes/locales
install -m 600 workflow/domains/hermes_agent/official_defaults/locales/ko.desktop.yaml ~/.hermes/locales/ko.desktop.yaml
hermes config set display.language ko
```

## ws_slime 공유 대화

1. 공식 Desktop에서 Local → default → `ws_slime`을 선택한다. 프로젝트 기본 폴더는 `$HOME/ws_slime`이다. 다른 계정에서 처음 설정할 때만 해당 위치에 맞춰 `hermes project create ws_slime "$HOME/ws_slime"`으로 등록한다. 기존 프로젝트는 재사용한다.
2. [8770 Hermes](http://127.0.0.1:8770/management/frame/hermes-agent/)를 열면 바로 공유 대화 목록이 나온다. **새 대화**에서 첫 메시지를 보내면 공식 프로젝트에 대화가 생성된다. Desktop에서 시작한 대화도 같은 목록에서 선택한다. 최근 변경은 새로고침으로 즉시 확인할 수 있다.
3. 이 경로는 공식 로컬 에이전트 권한으로 동작한다. 기존 SLIME 격리 대화와 실행 권한이 다르다. 하단 **메뉴 → 대화 모델**에서 로컬 Qwen과 OpenAI GPT-6.2 Sol을 선택한다. 기존 대화는 공식 게이트웨이의 세션 모델을 변경하며, OpenAI 전송 시 대화 문맥도 전달될 수 있다. 변경과 메시지 전송은 별도 동작이다. 도구 승인은 Desktop에서 처리한다.
4. 기존 `?project=slime`과 `?session=…` 링크도 공유 화면을 연다. 이전 세션 ID는 공식 대화에 사용하지 않는다. 공식 DB와 SLIME 원본 사이에 복제하거나 병합하는 작업은 없다. Webapp(9120)을 켤 필요가 없다.
5. Linux에서 같은 사용자로 8770과 8771을 실행한다. 8770이 브라우저의 원래 연결 포트를 전달하고 8771이 양쪽 루프백 연결의 소유자를 검사한다. SLIME Python 3.14의 별도 인터프리터에서 공식 클라이언트 모듈을 불러와 동명 패키지 충돌을 피한다. `projects.project_sessions`, `session.create`, `session.resume`, `prompt.submit`을 기존 공식 게이트웨이에서 사용한다. 게이트웨이 자격 증명을 웹에 전달하지 않는다.
6. 기존 SLIME 대화 생성·전송·복원·삭제 요청은 관리 게이트웨이에서 거부한다. 이력 조회와 이미 접수한 작업의 처리는 유지한다. 이전 운영 방식으로 원복하려면 GUI와 관리 게이트웨이의 전환 변경을 함께 되돌린 뒤 GUI를 다시 빌드하고 유휴 상태에서 관리 게이트웨이를 재시작한다.

### 8770 양방향 검증

2026-12-16에 8770의 실제 관리 명령으로 프로젝트 대화를 시작했다. Qwen이 `WS-PROJECT-37`을 반환했고 Desktop과 같은 공식 RPC로 이전 답에 기호를 붙이도록 요청하자 `WS-PROJECT-37+`가 돌아왔다. 8770에서 동일 ID의 질문·답변 4건을 조회했다. 반대 방향은 앞서 Desktop 프로토콜로 생성한 별도 테스트 대화에서 8770으로 후속 질문을 보내 `SLIME-READY 3`을 받았다. 공식 RPC로 앞선 4건과 후속 2건의 순서 및 ID를 확인했다. 이전 SLIME 대화 파일 해시도 동일했다. 실제 Desktop 창이나 브라우저 조작은 하지 않았다. 8770 페이지와 배포된 JS·CSS는 HTTP로 확인했다.

## 기존 SLIME 대화 운영 기록 (운영 종료)

2026-12-16 기준으로 SLIME 게이트웨이는 대화 요청마다 공식 Hermes v1.0.4 (`3158e0779add`)의 코드와 공식 패키지 관리자가 선택한 Python 환경을 읽기 전용으로 연결한다. 기존 대화 처리기가 대기열과 이력을 관리하고, 격리된 `hermes chat --oneshot`이 한 턴씩 실행된다. 유휴 상태에는 별도 Hermes 서버를 띄우지 않는다.

1. 저장소 루트에서 `hermes --version`과 `./scripts/workflow.sh doctor`로 설치 및 모델 상태를 확인한다. 호환 버전과 다르면 실행을 중단한다.
2. 게이트웨이가 꺼져 있으면 `./scripts/workflow.sh gateway`로 기동한다. 개발 중에는 `./scripts/workflow.sh gateway --watch`로 변경을 반영할 수 있다. 실행 중인 관리 스택이 있으면 기존 기동 방식을 유지한다.
3. Hermes 화면에서 새 대화 또는 기존 대화를 열고 **Qwen 3.8 (로컬)** 로 전송한다. 기본 모델은 `qwen3.8-27b`다. 공용 GPU 예약을 받은 작업자만 모델에 접근한다. Qwen 오류가 발생해도 OpenAI로 자동 전환하지 않는다.
4. 외부 API를 쓰려면 소유자 전용 `~/.hermes/.env`(legacy 모드만 `slime-workflow/.env`)에 `OPENAI_API_KEY`를 설정하고 **OpenAI GPT-6.2 Sol**을 선택한다. 요청마다 API 비용이 발생할 수 있다. 이전 대화·요약·내부 스킬·저장소 지침은 자동 첨부하지 않는다. 현재 입력과 작업 중 도구로 조회한 자료는 전송될 수 있다. 이전 문맥을 이어가려면 다시 Qwen을 선택한다. 수동 대화 정리는 마지막 응답 모델에 관계없이 로컬 Qwen을 사용하며 GPU 대기열에서 실행될 수 있다.
5. 게이트웨이를 재시작할 때 기존 실행기를 먼저 종료하고 같은 방식으로 다시 기동한다. 처리 중 연결이 끊기면 이력부터 확인하고 중복 접수하지 않는다. GPU 작업과 대화 파일은 그대로 둔다.

### 설정과 원복

- [초기 설정 예시](../workflow/domains/hermes_agent/official_defaults/config.example.yaml)와 [공식 스킬](../workflow/domains/hermes_agent/official_skills/)을 Git에서 관리한다. 로컬 대화는 작업별 임시 홈에서 `slime-workflow`를 기본 로드한다. 공식 홈 전체나 키를 격리 환경에 복사하지 않는다.
- 기존 SLIME 격리 작업은 작업별 주소를 전달한다. 공식 프로필의 고정 주소는 Desktop·CLI용이다.
- 세션은 `.local/hermes-agent/sessions`, 작업은 `.tmp/test/hermes-agent/jobs`, 대기열은 `.tmp/gpu-queue`를 그대로 사용한다. 운영 데이터와 키는 Git에서 제외한다.
- 원복 시 이전 v0.23.1 설치를 보존한 상태에서 게이트웨이를 종료하고 `SLIME_HERMES_RUNTIME=legacy ./scripts/workflow.sh gateway`로 기동한다. 환경 변수를 해제하고 재시작하면 공식 버전으로 돌아온다. 처리 중인 작업의 실행 환경은 바뀌지 않는다.

### 검증 기록

게이트웨이 자동 재시작 전후 일반 대화 4개와 보관 대화 72개의 파일 해시가 같았다. 일반 대화의 이력 155개를 페이지 끝까지 조회했고 재시작 후 대화 처리 스레드는 1개였다. 공식 Hermes와 모의 모델로 기본 스킬, 후속 질문, 문맥 압축과 추가 요약을 확인했다. OpenAI의 실제 단문 응답은 최초 격리 시험에서 확인했고 최종 외부 전송 제외 설정은 로컬 요청 검사로 확인했다. 격리된 서비스 테스트로 OpenAI 작업 파일에 과거 대화가 없는지, Qwen 복귀 시 두 모델의 앞선 문답이 복원되는지, 중복 요청이 다시 실행되지 않는지 확인했다.

2026-12-16 14시 42분(KST)에 공용 GPU 대기열에서 격리한 테스트 1건(`local-fiv2p0i_`)이 완료됐다. 기존 6건 뒤에 등록한 뒤 사용자 승인으로 테스트만 1순위로 이동했다. 실행 중이던 이미지 작업이 끝난 뒤 Qwen3.8-27B의 66개 레이어 모두 GPU에 적재됐다. 공식 Hermes가 로컬 중계 소켓을 통해 `OK`를 반환했다. Hermes 실행 시간은 52.856초, 대기 제외 전체 작업 시간은 약 83초, 종료 코드는 0이었다. 테스트가 종료되자 기존 대기열의 첫 작업이 실행됐고 나머지 5건의 상대 순서와 대화 원본 해시는 유지됐다.

실제 모델 응답은 OpenAI와 Qwen을 각각 격리해 확인했다. 같은 대화에서의 모델 전환은 격리된 서비스 테스트로 검증했으며 운영 대화에는 시험 메시지를 추가하지 않았다.

## 설치와 업데이트

`setup --scope hermes-official`은 공식 설치본 기준 리비전 `3158e0779add50282a6fa69e16e4eb2a26a9a623`의 설치기를 공식 기본 사용자 경로에 실행한다. 이 기준은 기존 SLIME 작업자의 v0.23.1 리비전과 독립적이다. 같은 리비전의 기존 공식 설치는 소스 작업 트리·설치 완료 기록·실행 명령 버전을 확인하고 변경하지 않는다. 공식 업데이트는 계획 조회까지 지원한다.

```bash
./scripts/workflow.sh setup --scope hermes-official --plan
./scripts/workflow.sh setup --scope hermes-official
./scripts/workflow.sh setup --scope hermes-official --update --plan
```

설치 계획 조회는 설치하지 않는다. 업데이트 계획 조회는 현재 고정 공식 설치를 검증한 다음 공식 `hermes update --plan`을 호출해 공식 프로세스와 재시작 계획을 표시한다. 공식 실행기의 설치 잠금이 사용될 수 있다. 이 계획은 SLIME의 대화·GPU 작업이나 다른 프로세스의 안전을 보증하지 않으며, 실제 업데이트 적용은 아직 지원하지 않는다. `--plan` 없이 공식 `--update`를 요청하면 거절한다.

설치는 공식 기본 경로인 `~/.hermes/hermes-agent`와 `~/.hermes` 운영 홈을 사용하며 공식 설치기가 `~/.local/bin`, `~/.bashrc`와 `~/.profile`을 변경할 수 있다. 공식 설치기를 고정 커밋 URL에서 내려받아 SHA-256을 확인하고, 일반 사용자로만 실행한다. 고정 커밋과 `--non-interactive`만 명시하며 기존 설치가 있으면 검증만 하고 미완료·다른 버전은 자동 변경하지 않는다. 공식 설치기는 필요한 시스템 의존성 설치를 시도할 수 있다. 실패 시 로그와 해당 디렉터리를 확인하고, 사용자가 직접 복구 방법을 결정해야 한다.

공식 설치기가 사용자 셸의 PATH를 관리한다. 적용 대상은 `--plan`으로 확인할 수 있다. 이전 `--register-bashrc` 옵션은 호환용이며 별도의 함수를 추가하지 않는다. 현재 터미널에는 `source ~/.bashrc`로 반영한다.
