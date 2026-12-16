# 공식 Hermes 설치·운영 전환

## SLIME 대화 운영 방법

2026-12-16 기준으로 SLIME 게이트웨이는 대화 요청마다 공식 Hermes v1.0.4 (`3158e0779add`)의 코드와 공식 패키지 관리자가 선택한 Python 환경을 읽기 전용으로 연결한다. 기존 대화 처리기가 대기열과 이력을 관리하고, 격리된 `hermes chat --oneshot`이 한 턴씩 실행된다. 유휴 상태에는 별도 Hermes 서버를 띄우지 않는다.

1. 저장소 루트에서 `hermes --version`과 `./scripts/workflow.sh doctor`로 설치 및 모델 상태를 확인한다. 호환 버전과 다르면 실행을 중단한다.
2. 게이트웨이가 꺼져 있으면 `./scripts/workflow.sh gateway`로 기동한다. 개발 중에는 `./scripts/workflow.sh gateway --watch`로 변경을 반영할 수 있다. 실행 중인 관리 스택이 있으면 기존 기동 방식을 유지한다.
3. Hermes 화면에서 새 대화 또는 기존 대화를 열고 **Qwen 3.8 (로컬)** 로 전송한다. 기본 모델은 `qwen3.8-27b`다. 공용 GPU 예약을 받은 작업자만 모델에 접근한다. Qwen 오류가 발생해도 OpenAI로 자동 전환하지 않는다.
4. 외부 API를 쓰려면 소유자 전용 `slime-workflow/.env`에 `OPENAI_API_KEY`를 설정하고 **OpenAI GPT-6.2 Sol**을 선택한다. 요청마다 API 비용이 발생할 수 있다. 이전 대화·요약·내부 스킬·저장소 지침은 자동 첨부하지 않는다. 현재 입력과 작업 중 도구로 조회한 자료는 전송될 수 있다. 이전 문맥을 이어가려면 다시 Qwen을 선택한다. 수동 대화 정리는 마지막 응답 모델에 관계없이 로컬 Qwen을 사용하며 GPU 대기열에서 실행될 수 있다.
5. 게이트웨이를 재시작할 때 기존 실행기를 먼저 종료하고 같은 방식으로 다시 기동한다. 처리 중 연결이 끊기면 이력부터 확인하고 중복 접수하지 않는다. GPU 작업과 대화 파일은 그대로 둔다.

### 설정과 원복

- [초기 설정 예시](../workflow/domains/hermes_agent/official_defaults/config.example.yaml)와 [공식 스킬](../workflow/domains/hermes_agent/official_skills/)을 Git에서 관리한다. 로컬 대화는 작업별 임시 홈에서 `slime-workflow`를 기본 로드한다. 공식 홈 전체나 키를 격리 환경에 복사하지 않는다.
- SLIME은 작업별 주소를 전달한다. 독립 CLI의 `~/.hermes/config.yaml`에 있는 포트 0은 비활성 값이며 `hermes` 단독 실행으로 SLIME 대기열에 연결되지 않는다.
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
