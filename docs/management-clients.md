# 워크플로우 GUI·CLI 클라이언트

문서 버전: main

> [자료 버전 규칙](../AGENTS.md#자료-버전-규칙)에 따라 신규 채택본은 `main`, 리비전은 `r1`부터 표기한다. 기존 `v1` 채택본도 수정 저장·재채택 시 `main`으로 전환한다. 새 검수 회차는 `v1-rN`과 `rN` 중 가장 큰 번호에서 이어간다.

## 원장 편집과 재시작

에이전트는 [공통 원장 편집 스킬](../skills/shared/slime-ledger-edit/SKILL.md)에서 DB별 편집 경로와 중지 여부를 확인한다. 저장 전 작업 ID를 만들고 [기록 도구](../skills/shared/slime-ledger-edit/scripts/trace_edit.py)로 리비전·수정일과 해시를 기록한다. 아래 예시는 작업공간 루트에서 실행한다. 실제 조회한 리비전과 시각, 요청 ID를 사용한다.

```bash
trace=slime-workflow/skills/shared/slime-ledger-edit/scripts/trace_edit.py
log=$(python3 "$trace" asset before "$ledger_path" "$record_id" --revision "$revision" --db-updated-at "$updated_at")
work_id=$(basename "$log" .jsonl)
python3 "$trace" asset submitted "$ledger_path" "$record_id" --work-id "$work_id" --request-id "$request_id"
python3 "$trace" asset restart "$ledger_path" "$record_id" --work-id "$work_id" --revision "$new_revision" --db-updated-at "$new_updated_at"
```

콘텐츠에는 `content`를 사용한다. 기록은 소유 저장소별 `.local/ledger-edits/<작업 ID>.jsonl`에 남는다. 재시작으로 응답이 끊기면 기록된 요청과 실제 반영 여부를 확인하고 `verified`, `pending`, `conflict`를 구분해 추가한다. 이 도구는 DB 저장이나 원장 발행을 실행하지 않는다.

## GPU 작업 접수 시 태그

에이전트가 GPU 생성 작업을 접수할 때 해당 서비스에 생성 이력 태그 입력이 있으면 작업을 구분할 수 있도록 태그를 작성한다. 사용자가 지정한 값을 우선하고, 지정하지 않았다면 확인된 대상·동작·프레임 등으로 `미레·조사봉 공격·01`처럼 간결하게 작성한다. 확인되지 않은 프레임 번호나 내용을 추정하지 않는다. 재접수는 기존 태그를 보존하되 작업 목적이 바뀌면 수정하고, 접수 후 저장된 태그와 작업 ID를 확인한다. 서비스에서 태그를 지원하지 않으면 임의 필드를 보내지 않고 미지원 사실을 보고한다. 태그는 검색용 이력 정보이며 모델 프롬프트나 생성기 식별자가 아니다. 이는 에이전트의 접수 지침이며 UI에서 사용자가 태그를 반드시 입력해야 한다는 뜻은 아니다.

## 보관 이력

CLI와 MCP는 현행 서비스만 등록한다. 스프라이트 시트·앵커 편집 이력은 유지한다. 명령 목록 변경은 저장된 파일을 삭제하지 않는다.

- CLI 서비스는 `python3 tools/manager.py command --help`, 모델은 `python3 tools/manager.py model list`로 확인한다.
- MCP는 `list_management_gateway_commands`에서 서비스와 허용 명령을 조회한다. MiniMax 이미지 제안 검증에는 `read_hermes_image_proposal`을 사용한다.
- 이미지 제작은 [MiniMax H3 생성기](catalog/generator-catalog.md), 건물 배치와 앵커 검수는 건물 에셋 관리를 사용한다.

## 프롬프트 번역 계획

**구현 및 실제 모델 검증 진행 중.** 텍스트 기반 분류의 프롬프트 번역 화면과 `prompt-translation` 게이트웨이는 한국어 원문을 영어 또는 중국어 간체로 번역하는 작업을 공용 GPU 대기열에 접수한다. 결과는 화면에서 확인·수정하여 생성기에 직접 복사한다. 기본 모델은 [TranslateGemma 4B](https://huggingface.co/google/translategemma-4b-it)이며, [공개 비교](https://huggingface.co/ThakiCloud/K-MT-7B-v0.1)의 한국어→영어 FLORES 1,012문장 COMET-22는 0.8742다. 이는 프로젝트 프롬프트의 정확성을 보장하지 않는다. Gemma 약관·접근 조건을 확인하고 사용한다. ROCm BF16으로 실행하며 외부 번역 API는 사용하지 않는다.

모델 준비: Hugging Face에서 모델 접근 조건에 동의하고 해당 계정으로 로컬 인증한 뒤 **모델 관리 → TranslateGemma 4B → 모델 다운로드**를 실행한다. GUI와 CLI의 `prompt-translation prepare`는 동일한 독립 준비 프로세스를 사용한다. 공식 리비전 `10042cb0e6e7fdce748996a71dc3dc432a4e0c89`의 파일과 해시 목록을 `.model/models/translategemma-4b/`에 기록한다 (기존 설치의 `.model/prompt-translation/`도 인식한다). 이는 다운로드 후 변경을 감지하는 로컬 해시이며 공급자가 별도 서명한 해시 검증은 아니다. 추론은 네트워크 없이 해당 파일을 재검증하여 실행한다. 번역과 의미 검토의 공용 GPU 메모리 예약은 최소 16384 MiB이며 실제 피크는 별도 검증해야 한다. 가중치와 작업 기록은 Git에 등록하지 않는다.

CLI는 `python tools/manager.py command prompt-translation translation-submit --payload-file <JSON>`을 사용하며 입력 형식은 `{"text":"한국어 원문","target_language":"en"}` 또는 목표 언어 `zh-CN`이다. 작가 AI 색인의 용어 후보는 `python tools/manager.py command prompt-translation translation-rag --payload-file <JSON>`에 `{"text":"검색할 원문"}`을 전달해 조회한다. `translation-status`·`translation-cancel`은 `{"id":"작업 ID"}`, `translation-history`는 `{}`를 파일로 전달한다. GUI와 CLI는 `.tmp/test/prompt-translation/`의 같은 작업을 조회한다. 작업 상태는 수동 새로고침한다. 원문과 결과는 로컬 작업 폴더에 저장되므로 해당 경로의 접근 권한과 보존 정책을 운영자가 관리한다.

번역은 입력 원문을 그대로 모델에 전달한다. `generators/prompt_translation/glossary.yaml`의 승인 용어는 출처 원본과 대조하고, 해당 원문이 있는 경우 결과의 지정 표기 존재 여부를 비교한다. 번역 화면의 확인할 용어 또는 CLI의 `glossary` 입력은 해당 요청에서 사용자가 확인한 비교 항목이며 승인 용어와 충돌하면 거절한다. 입력과 결과는 자동 치환하지 않는다. 용어 표시 일치는 문맥 정확성을 보장하지 않는다. 승인 용어 중 중국어 표기가 없는 항목은 해당 언어의 승인어로 추정하지 않는다.

번역 직후 규칙 기반으로 `숫자열×숫자행` 배치를 영어·중국어의 인식 가능한 행·열 수량과 대조한다. 역전이 확인되면 표시하고, 표현을 인식하지 못하거나 배치가 여러 개라 판별이 모호하면 확인 필요로 표시한다. `모든 방향`, `눈 크기·간격`, `투명 배경`, `4프레임`, `양발 접지`, `얼굴 참조` 조건과 머리 크기·다리 길이 변경 금지, 문자·격자선 금지, 과장 금지를 정해진 표현으로 점검한다. 일부 조건문 표지와 다른 부정문은 자동 판단하지 않고 확인 필요로 표시한다. 같은 문장에 대상과 부정 표현이 있어도 부정이 해당 대상에 적용되는지는 반드시 사람이 검토해야 한다. 다른 표현·조건·부정 범위·문맥을 완전히 이해하지 못하며 표현 발견은 의미 보존의 보증이 아니다. 과거 작업은 검사되지 않음으로 표시한다. 결과는 자동 수정하지 않는다.

부정문이 인식되면 TranslateGemma를 메모리에서 내린 뒤 같은 GPU 작업 안에서 작가 AI Qwen 3.8을 실행하여 각 부정문과 번역 전체의 적용 범위·조건·예외를 비교한다. 결과는 유지·상충·누락 가능성 또는 불확실과 번역 원문의 연속된 근거 구절을 표시하며 모두 수동 확인 대상이다. 모델 응답의 개수·식별자·근거가 유효하지 않거나 환경·메모리·실행 시간이 부족하면 검토 미완료를 표시하고 번역 결과는 보존한다. 작가 AI 모델 및 ROCm 실행 환경 준비가 필요하다. 두 모델은 순차 실행하고 공용 대기열의 최소 예약은 32768 MiB다. 부정문 감지는 정해진 한국어 표현에 한정되며 모델 판단은 오류와 지시문 영향 가능성이 있어 의미 정확성을 보장하지 않는다. Qwen 3.8 전환 후 실제 GPU 품질 검증은 대기열 실행 결과 확인 전이다.

번역 화면의 작가 AI 색인 검색은 기존 RAG의 최신성 검증을 거쳐 원문 단어와 일치한 문서 청크와 경로를 최대 5건 표시한다. GPU 임베딩 추론을 추가하지 않는 어휘 검색이며 자동 번역어 추출·승인을 하지 않는다. 색인이 없거나 변경되어 오래되면 오류와 갱신 필요를 표시한다. 검색 문서는 비공개 자료일 수 있으므로 외부 전송하지 않는다.

2026-11-15 실제 화풍 프롬프트 검증: `prompts/common/art-style-v1.5.0.yaml`의 `prompt_ko` 원문 그대로 영어와 중국어 각 1건을 ROCm GPU 대기열에서 실행했다. 영어는 `셀 음영`을 `cell shading`으로, 중국어는 대응 용어 없이 음영으로 번역했으며, 시험용 확인 표기 `cel shading`과 `赛璐璐阴影`에 대해 각각 불일치를 표시했다. 중국어 표기는 시험용이며 승인 용어가 아니다. 양쪽 모두 문단의 대략적인 의미를 전달했으나 영문 원문과 완전히 동일하지 않으며 이 소규모 검증은 일반 품질을 보증하지 않는다.

2026-11-15 부정·조건 확장 검증: 캐릭터 외관과 좌하 방향 스탠딩 프롬프트를 영어·중국어로 각각 다시 실행했다. 두 스탠딩 번역에서 행·열 역전을 표시하고 머리 크기·다리 길이 변경 금지와 문자·격자선 금지의 대상 및 부정어를 발견했다. 영어의 `transparent standing sheet`는 투명 배경 규칙이 인식하지 못해 확인 필요가 나왔으며, 이는 자동 검사의 한계다. 캐릭터 영어는 참조가 제공될 때의 조건과 눈 크기·간격을 확인 필요로 표시했고 중국어는 모든 방향 조건을 확인 필요로 표시했다. 대상과 부정어 발견만으로 부정 범위나 의미가 정확하다는 판정은 할 수 없다.

2026-11-15 조건 점검 재검증: 캐릭터 외관과 좌하 방향 스탠딩 실제 프롬프트를 각 영어·중국어로 공용 GPU 대기열에서 다시 번역했다. 두 스탠딩 결과의 `4열×1행 → 1열×4행` 역전을 모두 표시했다. 캐릭터 영어의 눈 크기·간격, 중국어의 모든 방향 조건은 대응 표현 확인 필요로 표시했다. 반대 언어의 각 조건은 표현이 발견됐으며 이는 의미 보존 판정이 아니다. 실제 워크플로우에서 조건 경고 표시도 확인했다.

2026-11-15 추가 검증: `prompts/common/character-appearance-v1.2.0.yaml`의 한국어와 `prompts/character-garam-standing-v4.yaml`의 `prompt_template`에 좌하 방향 지시를 결합한 실제 입력을 각 영어·중국어로 번역했다. 캐릭터 영어는 `묶음 형태의 머리카락`을 `hair styled in a bun`으로 잘못 구체화하고 눈 크기·간격 조건을 누락했다. 중국어는 표현력 있는 눈에 원문에 없는 큰 눈을 추가하고 모든 방향 유지 조건을 누락했다. 스탠딩 시트는 두 언어 모두 원문의 `4열×1행`을 4행 1열로 뒤집었다. 영어는 `4 columns and 1 row`, 중국어는 `4列1行`으로 직접 수정해야 한다. 다섯 등신 표현도 수동 검토가 필요하다. 화풍 및 캐릭터 공통 프롬프트의 병기된 영어 원문을 근거로 `cel shading`, `grouped hair locks`, `eye size and spacing`을 영어 비교 항목에 추가했다. 기존 기록에는 당시 용어집이 고정되므로 소급 반영하지 않으며, 결과를 다시 비교해 세 불일치가 검출됨을 확인했다. 중국어 기준어는 승인 근거가 없어 추가하지 않았다. 검사 결과는 문자열 비교이므로 행·열 역전이나 조건 누락을 모두 잡지 못한다. 세 실제 프롬프트 표본은 전체 품질을 대표하지 않는다.

2026-11-15 실행 확인: 고정 리비전 파일을 모델 관리에서 다운로드한 뒤 ROCm BF16 공용 GPU 대기열로 영어·중국어 간체 각 2건을 완료했다. 중국어의 사용자 입력 `zh-CN`은 모델 템플릿이 지원하는 `zh-Hans`로 전달한다. 성공 4건의 GPU 프로세스 관측 피크는 8,449~8,451 MiB이며 표본 수가 적어 최대 사용량을 보장하지 않는다. 두 문장의 좌우·부정어·수량은 유지됐으나 중국어에서 `orthographic view`가 조감도로, 슬라임이 점액으로 번역됐다. 영어 고유명사도 표준 표기와 다를 수 있다. 생성 전 직접 확인·수정하며, 이 검사는 일반 품질 보증이나 전문 용어 보존 검증 완료를 뜻하지 않는다.

2026-11-15 확인: [공식 모델 카드](https://huggingface.co/google/translategemma-4b-it)는 [Gemma 이용약관](https://ai.google.dev/gemma/terms)을 적용하며 Hugging Face에서 파일을 받으려면 계정으로 약관을 검토·동의해야 한다. 제3자 배포 또는 호스팅에는 약관 전달·이용 제한 고지 등의 조건을 확인해야 한다. 공식 입력은 원문과 `source_lang_code`·`target_lang_code`를 포함한 전용 채팅 템플릿이며 입력 문맥은 2K 토큰이다. 확인한 격리 실행 환경은 `.venv`의 Transformers 5.23.0, Kimodo ROCm 환경의 PyTorch 2.13.0+rocm10.0.0·Transformers 5.1.0이다. 격리 환경에서 GPU 장치가 보이지 않고 모델 파일도 확인되지 않아 실제 추론·지원 언어 코드·메모리와 품질은 미검증이다. 이 확인만으로 호스트 GPU 부재나 모델 사용 준비 완료를 뜻하지 않는다.

- GUI와 CLI는 공용 명령 게이트웨이를 통해 번역 작업을 접수하고 동일한 요청·상태·결과를 조회한다. 번역 모델은 서비스 측의 제한된 목록에서 관리하며 요청에는 원문·목표 언어·선택 모델 식별자를 전달한다. 모델의 버전과 실행에 필요한 자원도 관리한다.
- 번역 요청은 대기열을 거쳐 별도 작업 프로세스에서 실행한다. 생성 작업과 GPU를 공유하는 경우 기존 공용 GPU 대기열과 메모리 예약·실행 잠금을 공유하고 실행 중인 작업을 선점하지 않는다. CPU 또는 별도 장치를 사용할 때의 대기열 구성은 모델 선정 후 결정한다.
- 대기·실행·완료·실패 상태와 실패 사유를 표시한다. 연결이 끊겨도 작업과 기록을 유지하고, 응답이 불명확하면 중복 접수 전에 상태를 확인한다. 원문과 번역 결과의 저장·보존 기간 및 외부 전송 여부는 구현 전에 명시한다.
- 요청 당시 원문, 목표 언어, 실제 사용 모델과 버전, 번역 결과를 작업 기록에 구분해 보존한다. 생성 시에는 적용한 번역문과 최종 모델 입력을 구분해 기록한다. 기존 생성 이력과 재개 계약은 유지한다.
- 일반 번역 화면의 결과는 사용자가 확인·수정한 뒤 명시적으로 프롬프트에 적용하며 생성을 자동 접수하지 않는다.
- 번역문을 적용한 뒤 생성기별 기본 문구·옵션을 조합하고 실제 모델 입력을 검증한다. 중국어에 공백 기준 단어 수 제한이 적합한지는 해당 모델의 입력 제한과 함께 확인한다. 고유명사·수치·부정어 보존, GUI/CLI 계약, 대기열 자원 경합과 오래된 결과 적용 방지를 검증한다.

## 공용 대기열 우선 실행

`python tools/manager.py command kimodo prioritize <생성-ID>`로 선택한 Kimodo GPU 대기 작업을 맨 앞으로 이동한다. 재개를 지원하는 다른 서비스도 같은 `prioritize` 계약을 사용한다. GUI의 공용 생성이력 `우선 실행`과 같은 명령이며 실행 중 작업은 선점하지 않는다. 대기 티켓 등록 전·실행 예약 후·중지 요청 상태는 거절한다. 요청 서비스와 대기 작업의 원 서비스가 일치해야 하며, 공용 GPU 서비스에서는 허용된 작업 폴더로 소유자를 확인할 수 없는 경우 거절한다. GPU 메모리 조건은 그대로 적용된다. 미전환 독립 화면은 별도 연결이 필요하다.

## 독립 실행

Hermes 설치는 `./scripts/workflow.sh setup --scope hermes-agent`로 고정 소스와 독립 Python 환경을 함께 준비한다. `--update --plan`은 업데이트 후보 위치를 표시하고, `--update`는 고정 리비전을 별도 디렉터리에 준비·검증한다. 업데이트 후보는 아직 운영 실행본에 적용되지 않으며 서비스 재시작도 수행하지 않는다. 상세 절차와 실패 시 주의사항은 [Hermes 준비 안내](../generators/hermes_agent/README.md#구성과-준비)를 따른다.

워크플로우는 GUI 서버, 명령 게이트웨이·작업 서비스, 별도 GPU 대기·실행 프로세스로 나눈다. GUI와 CLI는 같은 HTTP 명령 계약을 사용한다.

```text
통합 CLI → HTTP 클라이언트 ────────────┘                         └→ 기존 공용 기록 저장소
```

서로 다른 터미널에서 실행한다. GPU 작업을 접수할 게이트웨이는 GPU 접근이 가능한 샌드박스 밖에서 시작한다.

```bash
# 최초 또는 의존성 변경 시 준비 (서버 시작과 분리)
./scripts/workflow.sh setup

# 터미널 1: 게이트웨이·작업 서비스 (GUI 없이 CLI 사용 가능)
./scripts/workflow.sh gateway

./scripts/workflow.sh gui --watch

```

- 기본 주소는 GUI `http://127.0.0.1:8770`, 게이트웨이 `http://127.0.0.1:8771`이다. GUI 포트와 게이트웨이 포트를 같게 지정할 수 없다.
- GUI와 게이트웨이는 `localhost`와 `127.0.0.1` 접속을 모두 허용한다. POST 요청의 Origin은 접속한 Host 및 포트와 일치해야 하므로 두 이름을 섞어 사용하지 않는다.
- 게이트웨이 포트를 바꾸면 `scripts/workflow.sh gateway --port 9871`, GUI `scripts/workflow.sh gui --gateway-url http://127.0.0.1:9871`, CLI `<서비스> --server-url http://127.0.0.1:9871 <명령>`을 사용한다. GUI·CLI 기본 접속 주소는 `SLIME_MANAGEMENT_GATEWAY_URL`로 지정할 수도 있다.
- `GET /management/health`는 게이트웨이 역할·PID·응답 상태를 반환한다. GUI 주소에서도 같은 경로로 중계 상태를 확인할 수 있다. GPU 가용성은 별도 상태 조회로 확인한다.
- GUI `--watch`에서 프론트엔드 저장소만 변경되면 8770 서버를 유지한 채 별도 프로세스에서 새 화면을 빌드한다. 성공하면 관리 대상 파일을 교체하고 실패하면 기존 화면을 유지한다. 감시자 자체가 변경됐을 때는 GUI 감시자를 한 번 다시 시작해야 한다.
- 원본 시트 갱신은 편집기와 CLI에서 90초, GUI 중계에서 95초까지 기다린다. 편집기는 응답 유실 시 같은 `requestId`와 `path`, `statusOnly: true`로 `sheet-update` 완료 기록만 조회한다. `unknown`, `pending`, `unconfirmed`는 성공을 뜻하지 않는다. 게이트웨이 표준 오류의 `sheet-update request=`로 요청을 찾아 `wait_ms`(잠금 대기)와 `elapsed_ms`(서버 전체 처리)를 비교한다.
- GUI `--watch`는 게이트웨이·작업 서비스 코드를 감시하지 않는다. `scripts/workflow.sh gateway --watch` 또는 `python3 workflow/gateway_server.py --watch`로 실행하면 게이트웨이 코드 변경도 해당 프로세스만 자동 재시작한다. 일반 실행에서는 명시적으로 재시작한다. 기존 GPU 대기·실행기는 별도 프로세스와 기록을 유지한다. 접수 중 연결이 끊기면 자동 재전송하지 않으므로 이력을 확인한 뒤 다시 요청한다.
- `--writer-agent-config`는 `gateway_server.py`의 옵션으로 이동했다. 작가 작업은 공용 GPU 대기열에서 실행하며 게이트웨이와 GUI 재시작 후에도 유지된다.
- 게이트웨이 서비스 초기화 실패도 `.tmp/gateway-server-logs/`에 원인과 함께 기록한다. 정상 실행은 같은 경로에 로그를 저장하고 5초 heartbeat를 출력한다. GUI 로그·생성 ID·대기열·요청·결과·이력 경로는 유지한다.
- 이전 PID 네임스페이스에서 종료된 대기 실행기는 작업 잠금이 비어 있고 상태가 `queued`이며 활성 예약이 없을 때 기존 티켓 이름과 순서를 유지해 복구한다. 경로·부팅 식별값·티켓 내용이 일치하지 않거나 잠금을 확인할 수 없으면 기록을 유지하고 대기한다. 기존 중지 요청은 실행하지 않고 중지 상태로 반영하며 원본 티켓을 `.tmp/gpu-queue/recovered/`에 보관한다. 실행 중이던 작업이나 확인되지 않은 작업을 자동 재접수하지 않는다.

### 게이트웨이 변경 감시

명령 등록·작업 서비스와 요청·이력 경로는 그대로 유지한다. 작가 작업을 포함한 별도 세션의 GPU 대기·실행기는 재시작하지 않는다. 재시작 중 짧은 API 연결 중단이 있으며 접수 응답이 끊긴 경우 자동 재전송하지 말고 이력을 먼저 확인한다.

감시 로그는 `.tmp/management-launcher-logs/*-gateway-watch-*.log`에 저장한다. 5초 heartbeat·변경에 따른 재시작·실패 원인을 기록한다. 시작 또는 실행 실패는 감시 명령을 종료하며 무한 재시도하지 않는다. `Ctrl+C`·SIGTERM은 감시기와 그 게이트웨이를 함께 종료한다.

### 실행 스크립트 계약

| 스크립트 | 역할 |
| --- | --- |
| `scripts/workflow.sh setup` | `.venv` 준비와 공용 의존성 설치 |
| `scripts/workflow.sh gui` | GUI 시작; `--watch`, `--root`, `--frontend-repo` 등 기존 옵션 전달 |
| `scripts/workflow.sh gateway` | 명령 게이트웨이 시작; `--watch`, `--port` 등 옵션 전달 |

시작·명령·출력·5초 heartbeat와 실패 traceback은 `.tmp/management-launcher-logs/`에 누적한다. 실패 시 명령과 최근 로그를 출력하고 종료 코드를 반환한다. `Ctrl+C` 또는 SIGTERM은 해당 실행기가 시작한 서버 프로세스 그룹에만 전달한다. GUI와 게이트웨이는 별도 그룹이며 독립 세션으로 시작한 GPU 작업·대기열은 정리 대상이 아니다. 부모 종료 뒤 같은 그룹에 남아 SIGTERM을 무시하는 자식은 강제 종료한다. 다른 실행기가 시작한 그룹과 독립 세션은 건드리지 않는다. 검증이나 재시작을 위해 기존 서버의 포트 점유 프로세스를 강제로 종료하지 않는다.

기존 단일 서버에서 전환할 때 새 게이트웨이를 먼저 시작하고 GUI를 새 명령으로 다시 시작한다. 검증을 위해 실행 중인 생성 작업을 취소하지 않는다. 롤백은 이전 코드의 단일 서버로 복귀하며 기록을 이동하거나 초기화하지 않는다. 로컬 프로세스가 하나 추가되지만 AWS 배포·고정 비용 리소스는 변경하지 않는다.

## command와 help

저장소 루트에서 실행한다. `help`는 명령·옵션을 확인하고 실제 작업은 `command`로 접수한다.

```bash
python3 tools/manager.py help
```

## 공용 기록

보관 영상 기록의 `status`는 생성 작업의 종료 상태를 보존한다. 완료 후 결과 파일이 누락되거나 결과 경로 검증이 실패하면 `result_error`에 원인을 제공하고 `video`·`download`·`image` URL은 제공하지 않는다. 이 상태에서도 이력과 작업 상태를 조회할 수 있다. 결과 오류를 생성 작업의 실패나 정상 다운로드 가능 상태로 해석하지 않는다. GUI는 결과 조회 영역에 원인을 표시하며, CLI는 같은 상태 응답의 `result_error`를 확인한다. 파일 복구 후 상태를 다시 조회하면 결과 경로를 재검증한다.

GUI와 CLI는 서비스별 동일한 작업·이력을 조회하며 서로 다른 저장소를 만들지 않는다.

| 서비스 | 작업 기록 | 이력 인덱스 |
| --- | --- | --- |

입력·상태·로그·결과와 시도별 산출물은 서비스의 기존 구조를 유지한다.

## 통합 명령 게이트웨이

`management_gateway.py`가 생성기와 편집 명령의 등록 및 HTTP 경로를 관리한다.

```text
GUI 기존 API → 명령 경로 변환 ─┐
                             ├→ 통합 명령 게이트웨이 → 생성기 서비스 → 공용 기록
CLI command → 명령 봉투 ──────┘
```

브라우저 요청마다 CLI 프로세스나 셸을 실행하는 방식이 아니라, 통합 CLI와 명령 계약·디스패처를 공유하는 구조다. 생성 원본·이미지·정적 UI 자산은 기존 파일 조회 경로로 제공한다. `command`와 `help`의 기존 사용법은 유지한다. 서비스의 실제 지원 범위는 게이트웨이 등록과 `help`를 기준으로 확인한다. 등록 이름이나 호환 경로가 남아 있다는 이유만으로 폐기된 생성 기능을 지원한다고 판단하지 않는다.

게이트웨이는 Host·Origin·JSON 형식·최대 요청 크기·중복 필드·허용 서비스/명령·생성 ID를 확인한 뒤 기존 입력 검증기로 전달한다. 작업에 임의 실행 파일이나 셸 문자열을 전달할 수 없다.

## CLI·게이트웨이 일체화

`tools/manager.py`는 `management_gateway.execute_gateway_cli()`를 호출하는 진입점만 가진다. 서비스·명령 등록, 최상위 `command`/`help` 파싱, 로컬 실행 디스패치와 HTTP 명령 전송은 모두 게이트웨이에 둔다. 생성기별 CLI 실행 모듈은 제거했다. 옵션 파싱·입력 파일 처리·진행 대기·취소도 게이트웨이에 통합하며 GUI와 CLI는 `execute_management_command`를 사용한다. 게이트웨이 명령 전체의 CLI 도움말 진입을 테스트한다.

기존 GUI 주소·이력 경로·관리 서버 필요 여부는 유지한다.

### 단일 실행 구현

`execute_gateway_arguments`가 등록된 명령의 인자를 해석하고 `execute_management_command`가 로컬 서비스·HTTP 전송·GUI 서비스 어댑터를 선택한다. CLI는 상태·로그 파일을 직접 읽지 않고 명령 서비스를 통해 조회한다. 생성 완료 대기와 Ctrl+C 취소도 생성기별로 중복 구현하지 않는다.

`character-animation` 이름은 기존 스프라이트·앵커 편집 명령의 호환 서비스로 남는다. 아래 편집 명령을 생성·재개 기능과 혼동하지 않는다. 과거 생성 결과 조회용 코드가 남아 있어도 삭제된 작업·이력을 자동 복원하거나 신규 실행하지 않는다.

## 스프라이트 정규화 편집기 사용 이력

가람의 현행 대기 시트는 `slime-assets/assets/characters/garam/animations/light-leather/idle/idle-26frames-v1.png`다. 시트 크기는 1536×512이며 좌표맵은 256×256 셀 12개를 6fps로 재생한다. 프레임 수는 파일명 대신 원장의 클립을 기준으로 확인한다. 현행 편집은 [스프라이트 시트 편집기](tools/sprite-sheet-editor/README.md)를 따른다. 아래 수치와 메뉴는 폐기된 정규화 편집기의 기록이다.

관리 메뉴 `?tool=sprite-editor&category=animation-tool`에서 프론트 등록 애니메이션을 선택해 불러온다. 생성 결과 ID 직접 입력 UI는 제거했다. 프론트 원본은 검수 빌드가 만든 `sprite-assets.json`과 이미지 사본만 사용한다. 가람 대기가 등록되어 있으면 자동 선택한다. 여러 결과 병합은 지원하지 않는다.

당시 대기 v6는 384×384 셀·4방향×4프레임·4 FPS로 열린다. 편집본 확대, 4방향 동기 재생, 이전/다음·타임라인·0.5/1/2배속, 투명 체크/흰색/어두운 배경과 전체 시트 검수를 제공한다. 첫 로딩은 원본 캔버스 배치를 유지하며 자동으로 높이를 바꾸지 않는다. 가이드는 alpha 128 이상 영역의 머리·바닥에서 시작하며 불투명 배경의 이미지에는 몸체 검출값으로 사용할 수 없다. 필요하면 직접 지정한다.

편집 작업대는 기본 200%로 표시하며 화면 확대 100/150/200/300/400%와 너비 맞춤을 지원한다. 확대는 화면 표시만 바꾸며 출력 셀 크기에 영향을 주지 않는다. 확대 영역 안에서 스크롤하고 드래그로 배치를 조정한다. 중복 원본 확대 영역 없이 편집본만 표시하며 전체 방향 검수는 접이식 영역에 둔다. 가이드는 대비 외곽선·머리/중심/바닥 라벨·기준점 원형 십자로 표시한다.

중심·바닥·머리 가이드와 기준점, 배치·배율을 편집한다. 정렬·높이 맞춤은 선택/현재 방향/전체 범위의 **각 프레임 가이드**로 계산한다. 현재 설정 복사는 별도 버튼이다. 출력 크기 변경은 배치·배율을 같은 비율로 바꾸며 실행 취소로 복원할 수 있다. PNG에는 배경 체크·가이드·겹침 표시를 포함하지 않는다.

`프로젝트 저장`은 `.local/sprite-editor/<원본 ID 해시>/`에 버전별 JSON을 누적한다. v2 문서는 프레임 설정과 `output.cellSize`(128/256/384/512), `output.targetHeight`를 보존한다. 기존 v1 문서는 계속 조회·저장할 수 있으며 GUI가 512px 기준 배치를 유지해 v2로 읽는다. 원본 버전이 바뀌면 이전 저장본을 보존하고 새 편집으로 연다. 사용자가 저장하지 않은 편집은 재접속 시 복원되지 않는다.

현재 방향 PNG는 한 행, 전체 방향 PNG는 전방 좌측→전방 우측→후방 좌측→후방 우측의 행과 시간순 열로 내보낸다. 당시 대기 v6의 전체 내보내기는 1536×1536(4×4)이며 각 행의 원본 프레임은 1→5→9→13이다. 최대 128프레임이며 메모리 상한을 넘는 시트는 명확한 오류로 거절한다. 정규화 JSON에 프레임 변환·출력 크기·배치·FPS가 포함된다. 프론트 원본은 덮어쓰지 않는다.

GUI와 CLI는 같은 명령·저장소를 사용한다.

```sh
python3 tools/manager.py character-animation sprite-source asset:character.default.white-shirt.idle
python3 tools/manager.py character-animation sprite-load asset:character.default.white-shirt.idle
python3 tools/manager.py character-animation sprite-save asset:character.default.white-shirt.idle --document-file project.json
```

`--document-file`에는 내보낸 JSON의 `project` 객체를 전달한다.

### 로컬 GPU 대기·중지·재개

- 공용 GPU 작업은 `gpu_job_queue.py` 실행기를 사용한다. 클라이언트 연결과 무관한 별도 프로세스가 `.tmp/gpu-queue/`의 접수 순서와 실행 잠금을 관리한다.
- 실제 예약량은 서비스·실행 프로필과 관측 이력을 함께 확인한다. 이는 실측 최대치가 아닌 보수적 실행 입장 기준이며 실제 모델의 최대 사용량을 보장하지 않는다. 기준은 공용 `GPU_MEMORY_REQUIREMENTS`에서 조정한다. 유효 실측 이력이 있으면 최근 20회 중 성공한 작업의 최고 사용량을 예약한다. 현재 여유량에서 실행 중 작업의 미사용 예약분을 뺀 값으로 입장을 판단하며, 고정 안전 여유분은 추가 차감하지 않는다. 공용 대기열은 예약량이 들어가는 작업을 허용하고 각 작업자의 실행 잠금도 유지한다.
- 메모리가 부족하거나 앞선 작업이 실행 중이면 `queued` 상태에 대기 순서·여유/필요 메모리를 저장한다. GPU 조회 실패 또는 전체 메모리 부족은 사유를 기록하고 실패한다. CPU로 우회하지 않는다.
- 생성 이력에서 대기·실행 작업을 중지하고 취소·실패 작업을 재개한다. 중지는 비동기 요청이며 실제 프로세스 종료 후 `cancelled`가 된다. 이력 새로고침으로 확인할 수 있다.
- 같은 ID·저장 입력·참조 사본·누적 로그를 사용한다.
- 통합 CLI의 중지·재개·상태 명령 지원 범위는 각 현행 서비스의 계약을 따른다.
- 대기·실행 중인 타일 작업은 파일 초기화 대상에서 제외한다. 서버 재시작은 별도 실행 중 작업을 중단하지 않으며, 운영체제 종료 뒤에는 자동으로 재실행하지 않는다.

### 스프라이트 팔레트 축소와 생성 이력

[팔레트 도구](/management/frame/sprite-palette-tool/)에서 마스크 보정 후 **프레임 축소**에 프레임 한 칸의 목표 너비·높이를 입력한다. 3열 2행에 256×256을 지정하면 768×512 투명 시트가 된다. 비율을 유지하며 남는 부분은 투명하게 처리한다. **축소 후 팔레트 재최적화**는 불투명 픽셀 표본을 전체 프레임에서 최대 10만 개 모아 입력 색 수 이내의 공통 팔레트를 만든다. 끄면 입력 팔레트를 유지한다. **축소 후 고립 픽셀 제거**는 상하좌우가 모두 불투명하고 중심과 색이 다른 경우에 주변에서 반복된 색과 채널 차이가 각각 10 이하인 점만 보정한다.

**축소 생성 및 이력 저장**을 누르면 로컬 관리 서버의 `.local/generation-history/sprite-palette-tool/<생성 ID>/`에 원본 `source.png`, 수동 마스크와 머리카락 보정까지 적용한 `before.png`, 축소된 `result.png`, 설정과 두 팔레트가 든 `result.json`을 함께 저장한다. 이력의 **축소 전 시트 선택**은 기존 결과를 유지한 채 같은 보정본에서 다른 크기로 다시 생성할 때 쓴다. 보정본은 합성된 PNG이며 개별 완드 선택과 실행 취소 기록은 저장하지 않는다. 원본 크기 다운로드만으로는 새 이력이 생기지 않는다.

```sh
python3 tools/manager.py command character-animation palette-history --payload-file list.json
python3 tools/manager.py command character-animation palette-load --payload-file load.json
python3 tools/manager.py command character-animation palette-save --payload-file save.json
```

목록 입력은 `{}`, 파일 조회는 `{"id":"생성 ID","image":"before"}`로 지정한다. 조회 결과의 `png`는 Base64다. 저장 입력은 PNG의 순수 Base64 문자열 `source`, `before`, `result`와 `settings` 객체다. 설정에는 파일명 `name`, 열·행 `columns`·`rows`, 목표 프레임 크기 `width`·`height`, 불리언 `optimize`·`cleanup`, # 없는 6자리 HEX 배열 `sourcePalette`·`palette`, 원본 처리 설정 객체 `processing`을 담는다. HTTP 요청 본문 전체 한도는 90,000,000바이트다.

#### 다음 에셋 선별

1. 요청한 서비스·캐릭터·동작과 기준 영상을 확인한다. “다음”은 기준 영상 이후의 완료 건을 생성 순으로 조회한다. 같은 시각에 접수된 건은 서비스의 이력 순서를 확인한다. 마지막 페이지까지 확인하고 순서를 판별할 수 없으면 후보를 구분해 보고한다.
2. 원본 서비스와 전체 작업 ID를 기록한다. 팔레트 이력의 `settings.processing.sourceJob`을 대조하고 압축본에 `parentJob`이 있으면 부모 팔레트까지 확인한다. 작업 폴더가 없거나 별표가 해제되어 있어도 이미 제작한 영상일 수 있다.
3. `ledger/baselines/`, `baseline/`의 매니페스트와 `slime-assets/ledger/actors/`에서 원본 및 팔레트 ID를 확인한다. ID가 없는 예전 자료는 제작 기록과 원본 프레임, 등록 시트, 게임의 활성 동작 연결을 대조한다. 캐릭터 이름만으로 같은 작업이라고 판단하지 않는다. 야외와 전투, 복장과 무기를 구분한다.
4. 시트 준비 완료, 채택 대기, 등록 완료, 대체된 구본, 폐기 및 검수 탈락 건은 신규 후보에서 제외한다. 사용자가 동작 자체를 폐기했다면 다른 버전도 제외한다. 출처가 불명확하면 미확인으로 남긴다. 명시적인 재작업 요청은 해당 원본에 한해 진행한다.
5. 확인된 신규 후보가 없으면 조회한 서비스와 범위, 미확인 건을 보고하고 종료한다. 이전 실험 영상이나 등록본을 임의로 다시 가공하지 않는다. 영상 생성 완료, 시트 준비, 에셋 등록, 게임 연결은 각각 따로 확인한다.

#### 에셋 시트 준비와 6fps 루프 검수

제작용 베이스라인은 `baseline/README.md`에 따라 영상 생성 24fps, 시트 재생 12fps를 적용한다.

몬스터 스프라이트 최적화는 등록 체급에 따라 프레임 한 칸의 세로 상한을 소형 128px, 중형 256px, 대형 384px, 초대형 512px로 정한다. 캐릭터는 256px을 유지한다. 기본 여백은 상하좌우 각각 2px로 상한에 포함한다. 전체 프레임에 같은 배율을 적용하고 작은 원본은 확대하지 않는다. 베이스라인과 게임 표시 높이는 유지한다.

게임용 시트와 검수 GIF는 원본에서 직접 6fps로 만든다. 12fps 중간본·비교본·GIF와 해당 생성 이력을 만들지 않는다. 기존 이력과 원본 FPS는 유지한다. 단발 동작은 루프 개선과 압축을 건너뛰고 타점과 복귀를 보존한다.

1. **원본 확인** — 영상 생성 ID에서 완료된 실행의 FPS와 프레임별 SHA-256을 확인한다. 0부터 시작하는 원본 번호를 기록한다. 팔레트 생성 ID로 GIF만 만들 때는 해당 이력의 `result.png`와 `result.json`을 읽고 마스크와 색을 다시 계산하지 않는다.
2. **루프 구간 선택과 개선** — 걷기는 같은 발이 같은 방향으로 다시 닿을 때까지 양발의 들림·보폭·체중 이동을 확인한다. 제자리 흔들림만 남으면 문제 구간과 재생성 방향을 보고한다. 대기와 전투 준비는 발을 고정하고 호흡·눈 깜박임·무기 움직임을 살린다. 24fps 원본에서 6fps로 추출할 때 1배속은 4장 간격, 1.5배속은 6장 간격으로 시작한다. 마지막에 첫 장을 중복 삽입하지 않는다. 구간과 간격을 조정한 뒤에도 경계가 튀면 원본의 겹치는 구간을 양방향 광학 흐름으로 정렬해 연결한다. 눈·손·발이 이중으로 보이면 구간을 다시 고른다.
3. **축소 전 보정** — 베이스라인은 크롭과 여백 최적화를 생략한다. 팔레트 에셋은 CNN-S 100%와 자동 64색을 시작점으로 삼는다. 검은 배경과 흰 배경에서 머리카락, 눈, 몸과 팔 사이, 발바닥을 확인한다. 바닥 그림자를 제거할 때는 신발 밑창도 확인한다. **생성 이력 → 상세 보기 → 마스크 수정**을 누르면 편집기가 펼쳐진다. 확대 후 칠하기로 배경을 지우고 지우개로 색을 복원한다. 완드는 선택 후 **선택 제거** 또는 **선택 복원**을 누른다.
4. **저장** — **축소 및 저장으로 이동**에서 현재 편집 결과와 목표 셀 크기를 확인한다. 축소 후 팔레트를 재최적화하고 고립 픽셀을 제거한다. 밝고 어두운 배경에서 모든 셀을 확대해 머리카락의 흰점과 테두리 잔색을 국소 보정한다. 눈·피부·장비·검날과 투명 윤곽은 보존한다. **축소 생성 및 이력 저장**으로 새 이력을 만든다. 배치 생성은 아래 자동 등록 절차를 사용한다. `settings.processing`에 `sourceJob`, `sourceIndices`, `fps`, `loop`, 반복 동작은 `loopCorrection`에 구간 선택과 보정 내역을 남긴다.
5. **루프 압축 검토** — 반복 동작은 별도 요청 없이 개선본과 움직임이 적은 셀을 덜어낸 후보를 각각 6fps로 두 주기 이상 비교한다. 삭제 지점과 마지막→첫 프레임의 속도를 주기 내부와 비교한다. 방향 전환·발 접지·호흡·무기 궤적이 어색해지면 개선본을 권한다. 목표 프레임 수를 미리 고정하지 않는다. 한 주기의 재생 시간은 유효 셀 수를 6으로 나눈 초 단위로 계산한다. 전후 프레임 수와 재생 시간, 제외한 셀 번호(1부터), 추천 근거를 보고한다. 사용자가 압축본을 선택하면 원본 번호와 동작 이벤트 위치를 새 순서에 맞춰 검증한다.
6. **검수와 인도** — 최종 PNG를 행 우선으로 읽고 유효 셀만 재생한다. GIF는 10ms 단위이므로 6fps에서는 170·160·170ms를 반복한다. 누적 반올림으로 마지막 지연을 정하고 반복 동작만 무한 재생하고 투명 영역의 잔상을 확인한다. GIF를 다시 디코딩해 셀 순서, 색상, 투명도와 총시간을 검증한다. 인코더가 다른 PNG는 디코딩한 RGBA로 비교하고 등록할 파일 자체의 SHA-256은 별도로 남긴다. 생성 이력 ID, 투명 시트, 투명 GIF와 검은 배경 검수 GIF를 전달한다. 게임 등록과 기존 시트 폐기는 별도 요청에 따른다.

**대기·걷기·휴식 전환 검수** — [편집기 안내](tools/sprite-sheet-editor/README.md#대기걷기휴식-전환-검수)를 따라 같은 표시 높이에서 비교한다. 프레임의 발밑 위치는 `(불투명 영역 하단 경계 Y − anchorY) × 표시 높이 / 신체 기준 높이`로 계산한다. 걷기 첫 장과 대기 자세를 비교하고 각 걷기 프레임에서 대기로 복귀할 때도 확인한다. 휴식 진입과 일어선 직후 정지·이동도 양방향으로 확인한다. 편집기 180px와 게임 표시 높이에서 몸통 중심, 높이와 발밑 차이를 보정 전후로 기록한다. 검수 요청만으로 게임 원장을 변경하지 않는다.

**보행 주기와 압축 판단** — 원본에서 같은 발의 연속 착지 사이에 반대 발의 착지가 있는지 본다. 예를 들어 24fps 영상에서 한 주기가 24장이면 6fps에서 6장, 1초다. 여기서 3번과 6번이 전진한 발을 보여 주는 셀이라면 두 장을 빼면 보폭이 줄어든다. 이 경우 6장을 유지한다. 절뚝이는 걸음은 다친 발의 짧은 접지와 건강한 발의 긴 지지를 보존한다. 양발이 거의 움직이지 않으면 해당 구간을 표시하고 재생성을 권한다.

**축소 후 흰점 검수** — 밝은 배경과 어두운 배경에서 전 셀의 정수리·뒤통수·머리카락 안쪽을 확대한다. 잔색이 깜박이는 위치는 앞뒤 셀과 원본을 대조하고 가까운 머리색으로만 보정한다. 흰색을 일괄 제거하면 눈·붕대·검날이 손상될 수 있다. 알파와 검끝 연결을 확인한 뒤 보정본에서 GIF와 압축 후보를 다시 만든다. 선택한 셀 순서와 재생 시간을 검증하고 등록부의 시트 크기도 최종 PNG와 맞춘다.

**도윤 6fps 제작 예시** — 24fps 원본에서 동작에 맞춰 간격을 조정했다. 실제 번호는 각 이력의 `settings.processing.sourceIndices`를 참조한다.

| 동작 | 영상 생성 ID | 격자와 한 주기 | 팔레트 생성 ID |
|---|---|---|---|
| 걷기 | `2026-12-14_23-24-21-c22be928` | 5열 2행 · 10장 · 약 1.67초 | `2026-12-19_12-54-50-5120824a` |
| 대기 | `2026-12-14_23-24-13-2d6e6d45` | 6열 3행 · 18장 · 3초 | `2026-12-19_12-45-44-fcc47cdb` |

생성 이력은 로컬에 저장되며 삭제하면 해당 ID로 복구할 수 없다.

#### 팔레트 생성 이력 전체 삭제

**생성 이력 → 생성 이력 전체 삭제 → 전체 이력 삭제 대상 조회**에서 마커 포함 건수와 제외 대상을 검토한다. 검색·마커 필터와 페이지에 관계없이 팔레트 도구의 완료된 이력을 대상으로 한다. 복구 불가 확인 후 **확인한 대상 삭제**를 누르면 저장한 원본 사본, 축소 전후 PNG, 팔레트와 설정을 영구 삭제한다. 입력 파일과 등록 에셋, 다른 도구의 이력, 미완성 또는 파일 구성이 불명확한 기록은 보존한다.

CLI에서도 `character-animation palette-reset-preview`로 먼저 조회한다. 확인한 응답의 `jobs` 배열을 그대로 `expected_jobs`에 넣고 `action`을 `reset`으로 지정한 JSON을 `palette-reset --payload-file`로 전달한다. 대상이 바뀌면 다시 조회하고 검토한다.

#### 로컬 배치의 생성 이력 자동 등록

Node.js에서 팔레트 결과를 만들 때는 `gui/generatePaletteSheet.mjs`의 `generatePaletteSheet({sourcePng, before, name, columns, rows, sourcePalette, processing})`를 사용한다. 원본 PNG 바이트와 보정한 축소 전 RGBA 시트(`width`, `height`, `data`)를 전달하면 축소 후 원본·축소 전후 PNG와 두 팔레트, 처리 설정을 함께 저장한다. 반환값의 `historyId`로 등록을 확인하고 같은 결과에서 GIF를 내보낸다. 저장 실패 시 오류를 반환한다. 단순 파일 복사와 순수 연산 함수 호출은 이력을 만들지 않는다.

흰 배경에서 밝은 검날이 잘리면 팔레트 변환 옵션 **밝은 검날 보호**를 켜고 원본에서 다시 변환한다. 배치 생성은 `processing: { protectBlade: true }`를 지정한다. 기본값은 꺼짐이다. 원본의 얇고 길게 이어진 검날 단면에서 RGB 최솟값 기준 215, 밝은 면 239, 어두운 하단 205를 사용한다. 각 셀을 따로 검사하며 수동 마스크 편집 결과가 우선한다. 배치는 원본과 축소 전 시트의 방향·셀 위치·크기가 같아야 한다. 세로로 선 롱소드나 다른 밝은 장식은 확대해서 마스크를 확인한다.

팔레트 도구는 표시 중 10초마다, 창으로 돌아올 때 새 이력을 확인한다. 검색어가 남아 있으면 조건에 맞는 이력만 표시된다.

<a id="building-palette"></a>
#### 건물의 원본 여백을 유지하는 팔레트 축소

배경이 남은 RGB 이미지는 먼저 스프라이트 팔레트에서 마스크를 적용한다. 배치 작업에서는 `selectFrameMask`의 `border` 모드와 `renderPaletteFrame`의 `transparent` 출력을 사용한다. `generatePaletteSheet`에 실제 원본 PNG와 배경을 제거한 RGBA를 각각 전달하면 이력에서 둘을 구분할 수 있다.

공통 여백은 원본 셀의 경계까지만 확장된다. 1024×1024 건물 한 장을 256×256으로 축소한 사례에서는 `columns=1`, `rows=1`, `processing.margin=1024`로 원본 전체를 포함했다. `--no-optimize`는 색상 재최적화를 끄는 옵션이다. 여백은 `--margin`으로 따로 조정한다. 기존 이력의 축소 전 보정본으로 좌표를 유지해 다시 축소할 때는 다음과 같이 먼저 검증한다.

```bash
python3 tools/manager.py command character-animation palette-resize --id "$ID" --width 256 --height 256 --margin 1024 --dry-run
```

저장 후 `palette-load --id "$ID" --image result --output result.png`로 새 파일에 내보낸 뒤 등록할 파일과 SHA-256을 대조한다. 이미 만든 이력의 결과를 그대로 사용할 때는 다시 축소할 필요가 없다.

#### CLI와 MCP에서 팔레트 시트 다시 생성하기

축소 전 모든 프레임의 불투명 영역을 합쳐 원본 칸 안에서 공통 여백을 남긴다. 기본값은 원본 기준 2px이며 CLI는 `--margin`, MCP는 `margin`으로 지정한다. 출력 셀에는 원본 여백과 별개로 사방 최소 2px을 비운다. 384×384px 출력의 공통 그림 영역은 최대 380×380px이다. 짧은 변이 5px 미만인 색상 견본은 그림이 최소 1px 들어가도록 여백을 줄인다. 새 PNG에서 팔레트를 생략하면 최대 64색을 자동 추출한다.

게이트웨이 호스트에는 Node.js와 `gui/package-lock.json`에 지정된 설치 패키지가 필요하다. `palette-resize`는 저장된 축소 전 보정본을 읽거나 이미 배경을 제거한 PNG를 받아 GUI와 같은 축소 모듈을 실행한다. 새 PNG는 원본과 축소 전 시트 양쪽에 그대로 보관한다. 재생성은 이전 기록을 덮어쓰지 않으며 `settings.processing.parentId`에 이전 ID를 남긴다.

```sh
python3 tools/manager.py command character-animation palette-history --limit 10
python3 tools/manager.py command character-animation palette-resize --id "$ID" --width 128 --height 128 --dry-run
python3 tools/manager.py command character-animation palette-resize --id "$ID" --width 128 --height 128 --output walk128.png --hex-output walk128.hex
python3 tools/manager.py command character-animation palette-resize --input before.png --columns 3 --rows 2 --palette colors.hex --no-optimize --no-cleanup
python3 tools/manager.py command character-animation palette-load --id "$ID" --image before --output before-copy.png
```

`ID`는 조회한 이력 ID로 설정한다. 기본값은 한 칸 256×256, 두 후처리 옵션 켬이다. 새 PNG는 기본 1열 1행이며 HEX 파일을 생략하면 시트에서 최대 64색을 추출한다. `--dry-run`은 계산한 PNG의 SHA-256과 설정을 돌려주며 저장하지 않는다. 출력 경로는 기존 파일과 겹치지 않게 정한다. `--payload-file` JSON도 지원한다.

통합 MCP에서 `list_sprite_palette_history(offset, limit)`로 이력을 찾고 `read_sprite_palette_image(history_id, image)`로 source, before, result PNG를 확인한다. `resize_sprite_palette_sheet`에 `history_id` 또는 `png_base64` 중 하나를 전달한다. 새 PNG에만 `columns`, `rows`, `name`, `palette`(6자리 HEX 배열)를 지정한다. 두 입력 모두 `width`, `height`, `optimize`, `cleanup`, `dry_run`을 지원한다. 저장 후 응답을 받지 못하면 재실행 전에 이력 목록에서 결과를 확인한다.

### 앵커 좌표 생성 이력

공통 앵커 편집기의 `좌표 저장`은 `character-animation anchor-save` 명령을 사용한다. 검수용 이력만 저장하면 `.tmp/test/animation-anchor-edits/<한국시간>/<생성ID>/`에 request.json, coordinates.json, result.json, status.json을 보관하며 기존 기록을 덮어쓰지 않는다. 원본 애니메이션 에셋 적용과 좌표 저장은 별개다.

```sh
python tools/manager.py command character-animation anchor-save --document-file coordinates.json
python tools/manager.py command character-animation anchor-history --animation-id character.default.white-shirt.idle --animation-version v1
python tools/manager.py command character-animation anchor-load 2026-09-27_22-00-00-12345678
```

등록 원본에 적용하는 `apply_registered: true` 요청에는 `document.source`의 `metadataPath`(에셋 저장소 기준 경로)와 `metadataSha256`(검수 당시 좌표맵 SHA-256)이 필요하다. 같은 애니메이션 ID와 버전을 여러 시트가 공유할 수 있으므로 원본 경로, 좌표맵 해시와 PNG 해시를 함께 대조한다. 이전 형식의 좌표 이력은 계속 열 수 있다. 등록본을 수정할 때는 새 검수 페이지에서 원본을 다시 확인한다.

등록 앵커와 시트 교체의 확정 버전은 `v1`이다. 캐릭터·몬스터의 원장에는 이미지와 좌표맵의 이전 등록 쌍을 `previousRegistrations`에 보존한다. 새 `historyId`와 등록 출처의 `sheetHistoryId`가 같아야 한다. 웨이포인트는 별도 이펙트 원장을 사용하며 좌표맵 출처의 `editHistory`에 적용 직전 본문과 등록 쌍을 순서대로 보존한다. 앵커 저장 응답의 `assetUpdate.sha256`은 다음 저장의 좌표맵 해시다. 발행 대기 중에는 새 원장이 반영된 뒤 다시 시도한다.

GUI의 좌표 생성 이력에서 저장 시각·완료 상태·프레임 수를 확인하고 불러올 수 있다. 불러오기는 현재 애니메이션 버전·시트 해시·좌표 모드·프레임 구성을 확인한 뒤 편집 화면에 적용한다. 좌표 JSON 다운로드는 제공하지 않는다. 이력은 공용 저장형 카드 UI에서 8건씩 탐색하고, 카드 선택 후 입력값 조회와 불러오기를 분리한다.

좌표 이력 전체 초기화는 현재 애니메이션 ID·버전의 목록만 비우고 원본 파일을 유지한다. GUI 마지막 접이식 영역에서 확인 후 실행하거나 `python3 tools/manager.py command character-animation anchor-history-reset --animation-id <ID> --animation-version <VERSION>`을 사용한다. 초기화 이후 새 저장은 다시 목록에 추가된다.

### 추가 가이드라인

스프라이트 편집기의 `가로 가이드 추가`·`세로 가이드 추가`로 전체 프레임 공통 가이드를 최대 32개 추가한다. 위치 입력은 출력 셀의 왼쪽(X)·위(Y) 기준 px이며 개별 삭제와 실행 취소를 지원한다. 프로젝트 저장 시 v2 문서의 선택 필드 `guides`에 `{axis: horizontal|vertical, position: 0~1}`로 보존한다. 출력 크기가 바뀌면 상대 위치를 유지하며 PNG에는 포함하지 않는다. 기존 가이드 없는 v1/v2 저장본도 그대로 읽는다. GUI·CLI의 `sprite-save`는 같은 방향·좌표·개수 검증을 사용한다.

### 스프라이트 저장 이력 공통 UI

프로젝트 저장은 기존 `.local/sprite-editor/<원본 ID 해시>/`의 누적 버전을 유지한다. 공통 `saved-record-history.js`의 카드·선택·8건 페이지 탐색·새로고침을 사용하며, 선택 이력은 입력값 조회 또는 편집기로 불러올 수 있다. 불러오기는 저장본을 덮어쓰지 않으며 실행 취소할 수 있다. 원본 버전이 다른 이력은 조회만 허용한다.

GUI와 CLI는 `character-animation sprite-history <원본 ID>` 명령을 공유한다. 응답 `items`에는 `id`, `created_at`, `frames`, `label`, `compatible`, `document`가 포함된다. 예: `python tools/manager.py character-animation sprite-history asset:character.default.white-shirt.idle`. 새 저장은 `sprite-save`, 최신 저장본 조회는 기존 `sprite-load`를 사용한다.

스프라이트 이력 카드를 선택하면 `선택 이력 초기화`, 목록 마지막의 `이력 수동 초기화`를 펼치면 `전체 이력 초기화`를 제공한다. 전체 범위는 현재 원본 ID의 저장 이력이다. 두 동작은 대상·범위를 확인한 뒤 목록에서만 제외하며 저장 JSON과 원본 이미지·현재 편집은 보존한다. 제외된 최신 저장본은 재접속 시 자동 복원하지 않는다. 이후 새로 저장한 이력만 목록에 추가된다. GUI/CLI는 `sprite-history-delete <원본 ID> --revision <이력 ID>`와 `sprite-history-reset <원본 ID>`를 공유한다. 제외 목록은 기존 저장소의 `hidden-history.json`에 영구 보존한다.

프로젝트 저장은 서버에서 각 프레임의 배치·배율을 렌더링해 동일 이력 ID의 `.png`를 `.json`과 함께 보존한다. PNG는 방향별 행·시간순 열의 투명 시트이며 가이드·검수 배경을 포함하지 않는다. 시트 생성 실패 시 성공 이력을 게시하지 않는다. 정규화 JSON·PNG 시트의 브라우저 다운로드 기능은 폐기했다. 프로젝트 저장으로 서버에 보관하고 저장 이력으로 관리한다. 이전 JSON 전용 이력은 입력값을 불러온 후 다시 저장하면 PNG가 생성된다. 초기화는 PNG 파일도 보존한다.

출력 크기 선택·목표 높이 입력 UI는 제거했다. 원본 선택은 항상 표시하고, 저장 시 원본과 동일한 정사각형 셀 크기를 사용한다. 과거 출력 크기가 다른 편집은 배치·배율을 비례 환산한다. 현재 지원 범위는 동일한 크기의 정사각형 원본 셀이며, 크기가 다르거나 직사각형이면 명확한 오류로 거절한다.

### 스프라이트 출력 앵커 하단 여백

새 편집 문서는 v3이며 출력 앵커 Y를 셀 높이의 90%로 둔다. 384px 셀에서는 `(192, 346)`으로 하단 38px를 확보한다. 미리보기와 저장 PNG는 같은 위치를 사용한다. v1/v2 저장본은 불러올 때 배치 Y를 보정하여 기존 출력 위치를 유지하고 다음 저장부터 v3로 보존한다. 기존 저장 PNG는 변경하지 않는다. 수동 이동·확대로 셀을 벗어난 프레임은 기존 잘림 경고를 확인한다.

### 이미지 생성 이력의 재시작 보존

이력 색인이 누락되면 서비스별 작업 폴더의 요청·상태 파일을 확인한다.

검수 화면 재빌드는 자신이 만든 화면 파일·애니메이션 게시 폴더만 정리한다. 생성기 이름별 보존 목록을 사용하지 않으며 알 수 없는 폴더, 생성 이력, 서버 기록은 보존한다. 이력 색인 갱신은 공용 원자적 저장을 사용한다.

## 스프라이트 정규화 편집기 v2 폐기

편집기 v2와 전용 GUI·CLI 명령은 폐기했다. 기존 작업 파일은 `.tmp/test/sprite-editor-v2/`에 보존한다.

## iframe 제거와 클라이언트 계약

동기 재생·프레임 번호 이동·원본/합성/분리 보기·겹쳐보기 위치와 배율은 브라우저의 해당 재생기에만 적용한다. 결과 탭과 이력 재생기는 서로의 프레임·위치를 바꾸지 않으며 이미지 원본을 저장하거나 덮어쓰지 않는다. 조회한 결과를 바꾸면 기존 재생·요청을 폐기하고 새 결과를 준비한다. 단일 프레임 결과는 재생 대신 비교 안내를 제공한다. 외곽 메뉴와 앵커 래퍼는 직접 합성으로 전환했으며 전장도 번들 v2의 직접 마운트로 전환했다.

이전 형식의 앵커 게시 HTML은 새 템플릿으로 재게시해야 한다. JSON 데이터가 없거나 잘못되면 원인을 표시하고 중단하며 실행 스크립트를 읽어 복구하지 않는다. 재게시 대상은 파생 표시 문서이며 저장 좌표·누적 이력·등록 이미지의 재작성과 구분한다. 외곽 메뉴는 직접 합성으로 전환했다. 전장도 번들 v2로 재게시해 직접 마운트한다.

공용 메뉴는 화면만 구성하며 `generate`·`cancel`·`resume`·이력 삭제 등 작업 명령을 대신 실행하지 않는다. 다른 도구로 이동하면 새 GUI 문서를 열고, 같은 도구의 검색·분류 갱신은 입력·재생 화면을 유지한다. 이전 `/management/frame/...` 주소는 호환 주소로 계속 사용한다. 원본 경로로 접속해도 해당 도구를 선택하며, 맵별 주소는 `frameIdentifier`·`frameQuery` 등록을 같은 경로 계산에서 해석한다. 도구 전환 시 다른 도구의 `action`·`map` 등 전용 매개변수를 가져가지 않는다.

디자인 시스템 검수의 번들 v2는 `componentModules`에 페이지 ID와 JS 모듈 경로를 선언한다. 가져오기에서 페이지 등록·JS 파일 존재·경로·해시를 검증하고, GUI는 게시 사본의 `mountReviewPage(host, {locale}) → {dispose()}` 계약을 사용한다. 게임 토큰과 컴포넌트 CSS는 Shadow DOM 내부에만 적용한다. 화면 이탈은 요청 중단·컴포넌트 해제를 수행하며 게이트웨이에 작업 명령을 보내지 않는다. v1 가져오기는 이전 번들 검증용으로 유지하지만 디자인 시스템·전장 직접 표시는 v2 재게시가 필요하며 이전 HTML 실행으로 복구하지 않는다.

## 음악생성

각 서비스는 `/music-…/jobs`, `/music-…/history` 호환 경로를 유지한다. 최종 WAV 조회는 `/music-…/jobs/<id>/attempts/<attempt>/music.wav`다. 모델 준비·실행 환경·저장소·재개·라이선스·8GB 검증 범위는 [음악생성 사용법](../generators/music/README.md)을 따른다. 외부 클라우드 API나 배포 리소스는 추가하지 않는다.

### 생성 이력 파일 정리 적용 범위

지원 서비스의 `history-delete`·`history-reset`은 작업 폴더와 색인을 실제 삭제한다. 삭제 응답의 `deleted_jobs`·`deleted_bytes`는 삭제한 작업 수와 파일 크기 합계이며 파일시스템의 실제 여유 공간 증가량과는 다를 수 있다. 전체 초기화는 이전에 목록에서 숨겼던 작업 폴더도 포함한다. 작업 폴더 밖의 원본은 삭제 대상에 포함하지 않으며 심볼릭 링크·상태 미확인·실행 중 작업이 있으면 사전 검증에서 거절한다. 앵커·스프라이트 편집 이력은 이 생성 파일 정리 계약과 구분한다.

### 초기화 대상 사전 조회

`history-reset-preview`는 삭제하지 않고 서비스 소유 작업 폴더의 작업 수·상태·삭제 범위를 반환한다. 목록에서 숨긴 작업도 포함하며 `can_reset=false`이면 `blocked_jobs`의 작업 종료 또는 상태 오류 해결이 필요하다. 조회 후 실제 초기화에서도 잠금 아래 상태를 다시 검증한다.

Kimodo는 사용자의 요청에 따라 초기화 시 실행·대기 중이거나 상태·경로를 안전하게 검증할 수 없는 작업을 제외하고, 확인한 삭제 가능한 종료 작업만 삭제한다. 미리보기의 `jobs`·`job_count`는 삭제 대상이고 `blocked_jobs`는 보존 대상이다. 응답의 `skipped_jobs`는 보존한 작업 목록이다. GUI와 CLI 모두 같은 서비스 계약을 사용하며, 확인 후 삭제 가능한 목록이 바뀌면 다시 확인해야 한다. 제외 작업의 폴더와 이력 인덱스는 유지한다. 다른 생성기의 초기화 정책은 변경하지 않는다.

```bash
```

### 작가 문서 작업 공용 명령

```bash
python3 tools/manager.py command writer-agent writer-state
python3 tools/manager.py command writer-agent writer-submit --payload-file /absolute/path/request.json
python3 tools/manager.py command writer-agent writer-detail --payload-file /absolute/path/job.json
```

접수 입력은 기존 `{mode, prompt}` 계약이며 mode는 `prepare`, `learn`, `write`, `deduplicate`다. 지정 문서 수정은 `{"mode":"edit","prompt":"수정 지시","target_path":"world/setting.md"}`로 요청한다. 기존 Markdown의 일반 문단 하나만 교체하는 제안이며 표·목록·코드·제목·링크·YAML은 수정 대상이 아니다. 상세 조회는 `{id}`, 원본 적용은 `{id, proposal_hash}`를 전달한다. `writer-apply`는 조회한 제안 해시와 현재 제안·검토 상태를 다시 검사한다. 적용은 문서 변경 명령이므로 제안 차이를 검토한 후 명시적으로 실행한다. 공용 명령 등록은 GPU 생성기 이력 삭제·재개 기능 구현을 의미하지 않는다.

## 효과음 생성

### 맵 원본 크기 검수

맵 검수의 `원본 크기 검수 · 저장`에서 선택 맵의 정적 PNG를 고르고 긴 변 64·128·256·384·512px로 비교한다. 노란 마름모는 160×80 타일, 파란 사각형은 이미지 영역, 빨간 점은 접지 앵커다. 선택한 해상도로 먼저 축소한 뒤 기존 맵 표시 크기에 그려 화질을 비교한다. 게임의 `displayHeight`와 건물 점유 크기는 변경하지 않는다. 종횡비·알파를 유지하며 애니메이션 시트와 원본보다 큰 크기의 저장은 거절한다.

GUI와 CLI는 `tools/manager.py command map-assets resize --payload-file <파일>` 명령을 공유한다. 입력 JSON은 `path`(등록 원본 경로), `sha256`(검수한 원본 해시), `size`(선택한 긴 변)로 구성한다. 서비스는 최신 해시 확인 후 원본·등록부 해상도/해시·프론트엔드 잠금을 갱신한다. 축소 전 원본과 요청/결과는 `.tmp/map-asset-resize/<ID>/`에 보관한다. 저장 후 검수 화면을 새로고침한다.

`map-assets map-anchor-save --payload-file <파일>`은 동일 에셋의 공통 앵커를 저장한다. 선택 맵은 편집 대상과 기존 값 검증에만 사용한다. 입력은 `map`, `kind`(town/field), `texture`, `anchorX`, `anchorY`, `expected`(에셋 공용 속성 전체 객체, 최초 등록은 null)이다. 기존 값이 달라지면 저장을 거절한다. `slime-assets/assets/maps/sprite-display-properties.yaml`·등록부·백엔드 잠금을 함께 갱신한다. 게임과 검수 로더는 에셋 공용값만 사용한다. 빌보드 공용값이 없거나 맵 원본에 `anchorX`·`anchorY`·`groundFootprintColumns`·`groundFootprintRows`·`displayHeight`가 있으면 명시적으로 실패한다. 신규 빌보드는 배치 전에 공용값을 등록해야 한다. 맵에는 위치·원본 선택과 애니메이션 계약만 보존하며, 타일 배치의 `groundOverrides`는 `position`·`textureKey`만 허용한다. 타일 크기·투영은 공용 렌더러 상수를 사용한다.

빌보드 배치 설정은 `groundFootprintColumns`·`groundFootprintRows`(각 1~8칸)와 `displayHeight`(0 초과 1024px 이하)를 지원한다. 바닥 크기는 접지 영역 검수 기준이며 통행 차단을 추가하는 설정이 아니다. `map-anchor-save`의 선택적 `layout`에 세 값을 함께 전달하고 `expected`에는 공용 원본의 현재 전체 값을 전달한다. 배치별 기대값 목록은 받지 않는다. 건물은 기존 점유 크기 계약을 사용하므로 이 설정으로 변경하지 않는다. 원본 해상도 저장과 에셋 공통 속성 저장은 별도 동작이다. 공통 속성은 이후 추가되는 같은 에셋 배치에도 적용된다.

### 건물 구도 참조 프리셋

건물 가이드는 일반 주택용 3×3과 4×4·4×5·4×6 점유 크기에 왼쪽(남쪽)·오른쪽(동쪽) 입구를 조합한다. 도시맵 렌더러의 타일 비율 2:1을 적용한 직교투영 가이드이며 파란 부피 선은 높이 참고, 초록 바닥은 점유 영역, 주황 테두리는 일반 주택은 폭 한 칸, 큰 건물은 두 칸이며 높이는 64px인 입구다. 실제 특정 맵의 고도·주변 건물까지 재현하는 그림은 아니므로 필요한 경우 직접 그린 구도 또는 실제 맵 캡처를 업로드한다. 기존 4×3 가이드는 폐기 상태다.

프리셋 선택은 미리보기만 변경한다. `선택한 구도를 레이아웃 참조에 적용`을 누르면 첫 참조에 그림이 입력된다. 나머지 참조·프롬프트는 유지하며 생성은 자동 실행하지 않는다. 원본 PNG는 `generators/image/config/building-layouts/`에서 Git으로 관리하고 생성 시 기존 참조 사본·해시 기록 계약을 사용한다.

건물 구도 프리셋은 공용 80×40 타일에서 한 층 높이를 80px로 잡는다. 1·2·3층의 기준선은 각각 지면에서 80·160·240px이며 지붕은 최상층 위로 표현할 수 있다. 점유·입구·층수를 조합해 24종을 제공한다. 초록 격자와 주택 폭 한 칸·큰 건물 폭 두 칸, 높이 64px(1층의 80%)인 주황 출입문은 생성 구도 기준이며 맵의 점유·이동 규칙을 자동 변경하지 않는다.

건물 기본 문구는 `건물 기본 프롬프트 추가` 체크박스(기본 꺼짐)로 선택한다. 사용자 입력 뒤에 기본 문구와 공용 옵션을 합쳐 최종 단어 수를 계산하고 동일 문구를 게이트웨이로 전달한다. 이력은 합성된 문구를 보존하며 입력값 복원 시 기본 문구 옵션을 끄고 저장 문구를 불러와 중복 추가를 방지한다.

### 전체 맵 PNG 캡처 (헤드리스 Chrome)

`map-review capture --payload-file <설정.json>`은 관리 화면을 열거나 맵 불러오기를 누르지 않고 공용 WebGL 렌더러로 전체 맵 PNG를 저장한다. GUI의 ‘화면 로딩 없이 PNG 생성’도 같은 게이트웨이 명령을 사용한다. Chrome/Chromium과 8770 에셋 서버는 필요하다. 야외필드·도시맵을 지원하며 전투필드는 현재 대상이 아니다.

설정 예: `{"map":"ash-edge","show_character":true,"show_safe_boundary":true,"edges":false,"tile_edges":false}`. `map`은 필수이며 나머지는 예시 값이 기본값이다. 원본 맵의 타일·빌보드 배율을 그대로 사용한다. 투명 RGBA PNG, 긴 변 최대 4096px이며 화면 캡처와 같은 전체 범위 계산을 사용한다.

실행: `PYTHONPATH=. .venv/bin/python tools/manager.py command map-review capture --payload-file /tmp/map-capture.json`. 응답의 `images.map`이 결과 경로다. 기존 캡처 저장소 `.tmp/test/character-review-capture/<실행 시각>/`에 `map.png`, `result.yaml`, `worker.log`, `browser.log`를 보존한다. 별도 Chrome 프로필을 사용하고 종료 후 정리한다. 입력 오류·리소스 오류·빈 PNG·시간 초과는 실패 처리하며 사용자 브라우저나 실행 중 생성기를 조작하지 않는다.

### 공용 빌보드 에셋 편집

- `map-assets asset-list`: 입력 `{}`. `revision`, `assets`를 반환한다.
- `map-assets asset-preview`: `{"revision":"목록 revision","changes":[{"texture":"에셋 ID","values":{"displayHeight":150}}]}`. 공용 규격과 사용 맵의 점유 충돌·고도를 검증하고 변경 전후와 `token`을 반환한다.
- `map-assets asset-save`: 검증 요청에 반환된 `token`을 추가한다. 검증 후 변경된 값·원본은 거절한다. 통행 차단은 배치·점유 크기·공용 높이 80 기준으로 자동 산출한다.

통합 CLI는 `tools/manager.py command map-assets asset-preview --payload-file <요청.json>` 형식으로 같은 게이트웨이를 사용한다. 저장은 공용 속성 YAML·등록부 해시·빌보드 카탈로그·소비자 해시 잠금을 함께 갱신한다. `.tmp/map-asset-editor/`에 검증 요청·저장 영수증·변경 전 백업을 보관한다. 일반 예외 시 원본을 복원한다. 외부 프로세스의 동시 편집을 피하고, 저장 후 목록을 새로고침하여 확인한다. 미리보기/취소는 에셋을 변경하지 않으며 이미지 해상도·맵 좌표는 수정하지 않는다.

공용 빌보드 편집기는 그림자 열·행 이동(-4~4타일)과 가로·세로 배율(0.1~4)을 제공한다. 기본값은 중앙 0·0과 배율 1·1이며, 값은 공용 표시 속성에 저장되어 게임·맵 검수에 함께 적용된다. 미리보기는 동일 렌더러를 사용한다. 타원은 화면 가로·세로, 긴 점유 직사각형은 지면 열·행 길이 배율이다.

### 빌보드 이미지 재확정

DB에서 교체 이미지는 `source-sha256-<해시>`와 `assets/billboards/versions/<해시>.png`로 보존한다. 발행 시 관리 ID와 등록 버전 `v1`, 카탈로그의 `asset_ref.version`, 소비자 논리 경로 `assets/structures/<텍스처 키>.png`를 유지한다. 등록 출처의 `billboardImageVersion`은 내부 이미지 키이며 `previousRegistrations`에 직전 등록 정보를 순서대로 남긴다. 기존 해시 파일 중 내부 버전이 `v1`인 원본은 경로만으로 버전을 추정하지 않는다.

발행 시 카탈로그 원본과 장식 목록 `scenery.asset-list.yaml`, `sprite-assets.lock.yaml`의 원본 경로와 해시를 같이 확인한다. 빌보드 교체·폐기 시 프런트엔드 저장소, 잠금 파일, 장식 목록 중 하나라도 없거나 이전 경로·해시가 다르면 발행을 중단한다. 원본과 등록 이력을 유지하고 [소비자 잠금 검사](asset-version-audit.md)에 따라 세 자료의 연결을 확인한다. 발행 후 `./scripts/check-asset-versions.sh`로 검증한다.

### 빌보드 폐기

파일 기반 폐기를 확인하면 원본 이미지와 등록부 항목을 삭제하고 활성 카탈로그·공용 속성·맵 객체·프론트엔드 목록·소비자 잠금을 함께 갱신한다. 실패 시 원복한다. 프레임 메타데이터가 있는 빌보드는 별도 검수가 필요하므로 UI 폐기를 거절한다. 취소는 아무것도 변경하지 않는다.

### 빌보드 교차점 기준 수동 배치 · 2026-10-21

`tile-intersection`은 열·행별 기준 거리를 1칸=0.5, 나머지=칸 수−1로 계산한다. 이 교차점에서 이미지 아랫변 중심까지의 화면 가로·세로 이동을 anchorX×tileWidth, anchorY×tileHeight로 수동 지정한다. 두 값이 0이면 교차점에 놓인다. 점유 크기 변경이나 저장은 수동 앵커를 덮어쓰지 않는다. 이전 tile-bottom-center는 호환 계약으로 유지한다.

그림자 이동 0·0은 점유 영역 전체의 중심이다(`shadowCoordinateVersion: 2`). 열·행 오프셋은 지면 축을 따라 적용하며 이미지 앵커와 독립적이다. 1×1 미리보기에는 교차점에 맞닿는 주변 네 타일을 흰색·회색 점선으로 표시한다. 보조 타일은 실제 점유나 통행 차단에 포함하지 않는다.

실제 점유 열×행은 유지한다. 3×3 이상에서는 외곽 한 줄을 제외한 내부만 자동 차단한다. 통행 차단만 읽기 전용 파생 값이며, 표시 높이·앵커·그림자 이동은 수동 편집한다.

### MiniMax 토큰 상한 입력

GUI의 `max_new_tokens`는 오디오 프레임 상한이며 125~3,000 정수(5~120초)를 받는다. 250≈10초, 750≈30초, 1,500≈60초, 3,000≈120초다. 종료 토큰이 나오면 더 짧게 끝나므로 정확한 길이·최소 길이를 보장하지 않는다. 프롬프트 단어 수와는 무관하며 큰 값은 최대 연산량을 늘린다.

로컬 Diffusers는 이 값을 직접 받지 않으므로 공용 서비스가 초당 25프레임 기준으로 `duration_seconds`로 정규화하고 실행기는 기존 `audio_duration`에 전달한다. 저장·입력 복원·ETA는 기존 초 단위 계약을 유지한다. GUI는 초를 읽기 전용으로 환산 표시하고 이력 복원 시 토큰 수를 복원한다. 기존 초 단위 요청도 계속 허용한다.

통합 CLI: `python tools/manager.py command music-minimax generate --prompt 'Calm village instrumental' --max-new-tokens 750 --detach`. `--max-new-tokens`와 `--duration-seconds`는 동시에 지정할 수 없다. HTTP `generate`에도 `max_new_tokens`를 전달할 수 있으며 `duration_seconds`와 동시 지정은 거절한다. 이 운영 한도는 공식 모델의 최대 길이와 구분한다.

### 실험용 최소 생성 길이

MiniMax의 `min_duration_seconds` / CLI `--min-duration-seconds`는 기본 0(해제)이다. 최대 길이 이하의 값을 지정하면 해당 프레임 수까지 LM 출력의 종료 토큰을 top-k 후보 선정 전에 억제한다. 최소 50초·최대 60초 예시는 `--min-duration-seconds 50 --max-new-tokens 1500`이다. 무음 덧붙이기나 반복 편집이 아니며 음악적 자연스러움은 청취 검수가 필요하다. 기존 요청·대기 작업에는 적용하지 않는다. 실험 제어 코드 해시와 최소 길이는 시도별 `duration-control.json`, 종료 억제 단계 수는 `minimax-termination.json`에 남긴다. 최대 길이 도달 시 종결 없이 끊길 수 있다.

### MiniMax 별도 가사 입력

`lyrics`를 지정하면 `prompt`에 반주 문구를 자동 추가하지 않습니다. `loop_request=false`이면 입력 설명을 그대로 전달합니다(앞뒤 공백 제외). 반주는 `[Instrumental]`, 보컬은 `[verse]`·`[chorus]`와 가사를 별도 입력합니다. 가사 생략은 기존 이력의 반주 고정·문구 추가 계약을 유지합니다. GUI의 ‘이전 방식’은 기존 이력 복원용입니다.

CLI는 `--lyrics` 또는 `--lyrics-file`을 지원합니다. 예제 조건은 `--duration-seconds 60 --seed 7 --no-loop-request --lyrics-file lyrics.txt`입니다. GUI에서는 audio_duration 60초(환산 1500프레임), 최소 길이 0, 자동 반주 문구·반복 요청 해제를 사용합니다. 조기 종료 가능성은 동일합니다.

로컬 실행은 검증된 Diffusers·CUDA BF16·CPU 메모리 오프로드를 유지합니다. ModelScope 패키지로 교체하지 않습니다. 별도 입력 어댑터는 `prompt`, `lyrics`, `audio_duration`, CUDA 시드, `output=audios`를 전달하고 Tensor 출력을 명시하여 WAV로 저장합니다. 기존 모델 준비 해시는 유지하고 새 어댑터 해시와 실제 입력은 실행 시도별 `input-adapter.json`에 기록합니다.

### 야외 맵 배치·지형 편집

`map-assets`의 `map-edit-load`, `map-edit-preview`, `map-edit-save`는 GUI와 통합 CLI가 공유합니다. `python tools/manager.py command map-assets map-edit-load --payload-file request.json`으로 `{"map":"crystal-cut"}`을 조회합니다. 반환된 `revision`과 함께 `cells`(column·row·tile·height·blocked), `objects`(장식 전체 목록)를 preview에 전달하고, 반환된 `token`을 같은 입력에 추가해 save를 호출합니다. 타일 코드는 조회 결과 `codes`를 사용하고 높이는 0~20 정수입니다. ID·좌표·타일·등록 빌보드·접지·충돌·시작점/출구 연결·고립 셀을 검사합니다.

야외필드의 **셀 검수**에서 지형·높이·통행 여부와 빌보드 배치를 편집합니다. 셀 입력은 ‘초안 검증 및 미리보기’를 마친 뒤 초안에 포함됩니다. 검증된 초안은 같은 탭에 자동 보관되며 ‘초안 보관 및 복원’에서 JSON 파일로 내려받을 수 있습니다. 파일을 다시 불러오려면 현재 지도 ID와 원본 리비전이 일치해야 합니다. 가져온 변경도 ‘한 단계 되돌리기’로 취소할 수 있습니다.

저장 시 맵 YAML 두 파일과 에셋 등록부·백엔드 잠금 해시·빌보드 카탈로그를 갱신합니다. 공용 이미지 변경 잠금 아래 재검증하고 `.tmp/map-layout-editor/<token>-backup/`에 저장 전 원본을 보관합니다. 저장 오류 시 원복합니다. 외부에서 맵이나 공용 에셋 속성이 바뀌면 저장을 거절하고 GUI 초안은 유지합니다. 현재 도시맵·전투필드 편집, 크기 변경, 시작점·출구·건물 변경은 지원하지 않습니다.

#### 맵 검수 화면의 작업 순서

1. 맵 종류와 맵을 고른 뒤 맵 불러오기를 실행합니다. 전체 보기·확대/축소·표시 옵션으로 통행과 배치를 검수합니다.
2. ‘캐릭터 이동 대신 셀 선택’을 켜고 타일을 클릭한 뒤 ‘선택 셀 속성 조회’를 누릅니다. 좌표를 알고 있으면 열과 행을 입력한 뒤 ‘입력한 셀 속성 조회’를 누릅니다.
3. 지형·높이·이동 금지를 바꾸고 ‘초안 검증 및 미리보기’를 누릅니다. ‘셀 입력 취소’로 검증 전의 입력을 되돌릴 수 있습니다. 빌보드 배치에서는 선택한 셀에 에셋을 추가하거나, 배치 ID를 골라 이동·삭제합니다.
4. 미리보기와 변경 요약을 확인합니다. ‘검증된 초안 저장’이 활성화된 경로에서는 원본에 반영할 수 있습니다. 현재 데이터베이스 경로에서는 ‘초안 JSON 다운로드’로 검증된 편집값을 보관합니다. 이미지만 필요하면 ‘전체 맵 PNG 내보내기’를 사용합니다.
5. 현재 초안과 편집 이력을 버리려면 ‘초안 보관 및 복원’에서 ‘초안 버리고 원본 다시 읽기’를 누르고 확인합니다.

야외필드만 편집할 수 있습니다. 도시맵은 건물·통행 미리보기, 전투필드는 전장·스폰지역 검수를 사용합니다.

#### 반복 편집 툴바

편집 모드의 기본 도구는 화면 이동입니다. 바닥 페인팅·옆면 페인팅·타일 빌보드 삭제·빌보드 삭제·높이 +1·높이 −1 중 선택해 맵을 클릭하거나 드래그합니다. 선택 중인 도구를 다시 누르면 화면 이동으로 돌아갑니다. 바닥과 옆면 재질은 별도 선택하며 옆면 페인팅은 클릭한 벽면을 소유한 셀의 옆면 재질을 바꿉니다. 빌보드 삭제는 보이는 이미지의 불투명 영역을, 타일 빌보드 삭제는 해당 타일을 기준점으로 하는 장식 전체를 대상으로 합니다.

스트로크 중 동일 대상은 한 번만 처리하고, 포인터를 놓으면 한 단계로 초안에 누적해 검증합니다. 실패한 검증은 초안을 보존하고 마지막 정상 미리보기를 유지합니다. 원본 저장과 JSON 보관은 위의 맵 검수 화면 작업 순서 4단계를 따릅니다. GUI·CLI의 기존 `map-edit-preview`/`map-edit-save` 계약에서 `cells` 항목의 선택적 `wall` 필드는 등록된 벽면 타일 ID이며, 생략하면 기존 옆면 재질을 유지합니다.

편집 이력은 `한 단계 되돌리기`와 `한 단계 다시 실행`으로 이동합니다. 현재 단계·전체 단계와 각 방향의 남은 횟수를 표시하며, 실행할 이력이 없는 버튼은 비활성화합니다. 새 변경을 적용하면 이후 다시 실행 이력을 비웁니다. 저장은 현재 결과를 새 기준으로 확정하고 이력을 초기화합니다. 이력 이동도 자동 검증·미리보기를 거치며 원본 저장은 별도입니다.

### 맵 편집 임시저장

- 편집 작업을 초안에 반영하면 현재 탭의 `sessionStorage`에 맵별 초안과 Undo/Redo 이력을 자동 보관한다. 입력란만 바꾸고 반영하지 않은 값은 포함하지 않는다.
- 같은 탭을 새로고침한 뒤 맵을 불러오고 편집 모드로 전환하면 복구·검증·미리보기를 실행한다. 원본 revision이 달라지면 자동 복구를 중단하고 임시본을 보존한다.
- 원본 저장 성공 또는 초안 버리기 시 해당 임시본을 정리한다. 저장 실패 시 유지한다. 임시본 JSON 조회와 확인 후 삭제는 `원본 다시 읽기 · 초안 보관과 취소`에서 제공한다.
- 탭 종료 전에는 원본 저장 또는 JSON 보관을 사용한다. 임시저장은 원본 저장을 대신하지 않으며 브라우저 저장 공간 오류를 상태에 표시한다.

### 맵 에셋 선택기

- 바닥·옆면 페인팅 도구에서 해당 선택기를 열어 이름/ID 검색과 5열·1행 배치와 5개씩 페이지 이동을 사용한다. 바닥 썸네일은 공용 렌더러의 재질 매핑을 사용하며 옆면은 등록된 벽 타일로 제한한다.
- 상세 패널의 셀 바닥·추가할 빌보드·배치된 빌보드도 같은 선택기를 사용한다. 배치된 목록에는 현재 초안에 남아 있는 대상과 좌표를 표시한다.
- 썸네일 클릭은 선택값만 바꾸고 선택기를 닫는다. 닫기나 검색은 맵을 변경하지 않는다.

### 빌보드 가이드 규격

가이드는 타일 260×130 기준이며 높은형 520, 중간 벽면형 260, 낮은형 90이다.

### 빌보드 투명 여백 크롭

GUI와 CLI는 `map-assets asset-crop-preview` 및 `map-assets asset-crop`에 `--payload-file`을 전달하는 동일 계약을 사용한다. 확인 요청은 `{revision, texture}`, 저장은 여기에 확인 응답의 `token`을 추가한다. revision은 `asset-list`에서 조회한다. 알파값 5 이하(0~255)를 외곽 여백으로 판단하고 알파값 6 이상 픽셀의 경계로 크롭한다. 경계 안의 원본 픽셀은 변경하지 않는다. 임계값은 확인 토큰과 결과 이력에 포함한다. 여백이 없으면 무저장, 알파값 6 이상 픽셀 없음·프레임 시트·하단 교차점 외 앵커는 거절한다. 표시 높이와 앵커를 함께 보정해 화면상의 크기·위치를 유지하며 점유·그림자는 유지한다. 등록부·잠금·카탈로그를 함께 갱신하고 실패하면 복구한다. 원본과 속성 백업은 `.tmp/map-asset-crop/<작업 ID>/`에 보존한다.

앵커 X/Y, 표시 높이, 그림자 열/행 이동은 저장 시 소수 둘째 자리로 반올림한다. 그림자 가로·세로 배율은 `shadowSizeVersion: 2`에서 소수 여섯째 자리, 이전 형식에서는 소수 둘째 자리로 반올림한다. 직접 속성 저장·앵커 저장·크롭 계산은 같은 정밀도 함수를 사용한다. 등록 빌보드와 등록 전 후보에서 ↑·↓ 또는 증감 버튼을 한 번 누르면 앵커 X/Y는 0.1씩, 그림자 열/행 이동은 0.05타일씩, 그림자 가로/세로 배율은 0.05배씩, 표시 높이는 1px씩 바뀐다. 현재 입력값에 증감량을 더하거나 빼고 경계에 도달하면 해당 최솟값·최댓값에서 멈춘다. 더 세밀한 값은 직접 입력할 수 있다. 이전 편집기의 필드 정의는 slime-workflow 커밋 `e1098130`의 `tools/management/common/gradio_asset_editor.py`에 있다. 점유 열/행과 이미지 픽셀 크기는 정수, 통행 차단은 불리언으로 유지한다. 정밀도 제한 때문에 크롭 보정값도 반올림되므로 화면 위치는 기준 타일에서 최대 X 0.8px·Y 0.4px 오차가 생길 수 있다.

크롭 CLI 호출 예시:

```sh
python tools/manager.py command map-assets asset-list --payload-file empty.json
python tools/manager.py command map-assets asset-crop-preview --payload-file crop-preview.json
python tools/manager.py command map-assets asset-crop --payload-file crop-save.json
```

`empty.json`은 `{}`이며 `crop-preview.json`에는 최신 `revision`과 대상 `texture`를 넣는다. `crop-save.json`에는 같은 입력과 확인 응답의 `token`을 넣는다. 전체 처리 시 `asset-list`의 등록 빌보드를 순회하며 각 저장 후 revision을 다시 조회한다. 여백이 없는 항목은 저장하지 않고, 실패 항목은 원인과 함께 기록한다. 프레임 시트는 개별 프레임 경계를 보존해야 하므로 일반 크롭 대상으로 강제 처리하지 않는다.

그림자 크기 `shadowScaleX`·`shadowScaleY`는 `shadowSizeVersion: 2`에서 점유 열·행에 대한 배율이다. 점유 2×3에 1·1은 2×3칸을 채운다. 0.5·0.5는 각 축의 절반이다. 크기 초기화는 1·1이며 점유 변경 시 새 점유에 비례한다. 표시 높이나 이미지 여백은 곱하지 않는다. 버전 생략/1은 이전 타일 길이 계약으로 해석한다.

### 빌보드 그림자 크기 자동 맞춤

공용 에셋 관리의 `그림자 크기 자동 맞춤`은 PNG 알파 32 초과 영역의 폭에 현재 공용 표시 높이를 반영하고, 그 표시 폭의 95~120%에 렌더링된 그림자 외곽 폭을 맞춘다. 외형 경계 상자 안의 열별 불투명 픽셀 수를 히스토그램으로 계산한다. 내부 투명 비율 × 가로 분산도(열별 합계 / 최대 열 픽셀 수 / 폭) × 0.5를 기본 비율 0.95에 더하되 가산 상한은 0.25다. 외곽 투명 여백은 제외하며, 성기고 가로로 퍼진 외형을 보강하는 휴리스틱이다. 렌더러의 둥근 모서리 비율 0.35에 따른 투영 폭 감소를 보정한다. 열·행 비율은 점유 타일 비율을 유지한다. 기준 타일 폭 160px로 환산하므로 야외 0.5배 미리보기에서도 비율이 유지된다. 자동 맞춤은 계산한 타일 길이를 점유 열·행으로 나눈 배율(0.001~4)을 반환한다. 이는 접지 형태를 추론하는 기능이 아니며 수목·복잡한 소품은 미리보기 후 수동 보정할 수 있다.

등록 빌보드는 상세에서 ‘앵커·크기·그림자 수정’을 열고 배치 미리보기의 ‘그림자 크기 자동 맞춤’을 누른다. 가로·세로 배율만 초안에 적용된다. 0.05배 단위로 보정하고 ‘속성 변경 검토’에서 차이를 확인한 뒤 ‘검토한 속성 저장’을 누른다. ‘편집 취소’는 등록 원본 값으로 돌아간다. 등록 전 PNG 후보는 같은 계산을 로컬에서 수행하며 ‘자동 맞춤 취소’로 직전 배율을 복구한다. 프레임 메타데이터가 있는 시트는 수동으로 조정한다.

저장 직후 결과와 접수 ID가 표시된다. 응답이 끊기면 ‘저장 결과 다시 확인’으로 기존 접수를 조회한다. 접수 기록 미확인과 처리 결과 미확인 상태에서는 원본을 다시 열어 확인한다. 상세의 ‘속성 수정 이력’은 선택한 에셋의 저장 시각과 접수별 변경 전후 값을 보여준다. 변경 전후 값이나 시각을 남기지 않았던 이전 접수는 미기록으로 표시한다.

### HeartMuLa 입력 페이지

현행 예제 선택·가사 입력·대기열·원곡/MR 비교·320kbps MP3 다운로드·에셋 전달 절차는 [배경음악 생성 워크플로우](../generators/music/README.md)를 따른다.

HeartMuLa `generate`는 보컬곡 생성 후 CUDA Demucs MR 분리까지 수행합니다. 요청 필드는 유지합니다.
원곡 `music.wav`를 보존하고 `mr.wav`, `vocals.wav`를 같은 실행 시도에 추가합니다.
GUI 결과 조회와 CLI `status`의 `audio_stems`로 MR·보컬을 조회합니다. 세 파일 모두 기존 선택 삭제·전체 초기화의 작업 폴더 정리 범위에 포함됩니다.
분리 실패 시 작업은 실패이며 원곡은 남습니다. 분리 모델은 `.model/music/music-heartmula/demucs/`에서 준비하며 자동 CPU 추론은 허용하지 않습니다.

`music-heartmula`는 공용 게이트웨이·GUI·CLI에 등록되어 입력·모델 상태·누적 이력 계약을 공유합니다. `help music-heartmula`에서 입력을 확인할 수 있습니다. 공용 CUDA 작업자에서 실행하며 GUI는 현재 런타임의 GPU 검증 완료를 확인합니다. tags와 lyrics를 직접 입력하며 무보컬 지시를 자동 삽입하지 않습니다. 논문의 특화 모드를 별도 공개 API로 가정하지 않습니다. UI의 최대 출력 시간은 곡의 완결 길이를 의미하지 않습니다.

### 1×3 도복목 빌보드 가이드

가이드 기반 빌보드 생성기의 `1×3 · 낮은 도복목`은 `1x3-fallen-log` 규격입니다. 타일 300×150의 2:1 투영과 높이 80~105 반원통을 사용하며 긴 축은 우상단에서 좌하단입니다. 선택 후 대상·재질을 입력하고 **가이드와 문구를 생성 입력에 적용**하여 기존 대기열로 생성합니다. 원본은 `generators/image/config/billboard-layouts/billboard-guide-1x3-fallen-log.png`에서 관리합니다.

### 관리 UI 단일 포트 실행

### 그림자 중심 좌표와 수동 초기화

신규 빌보드는 `shadowCoordinateVersion: 2`와 그림자 이동 `(0, 0)`으로 등록한다. 공용 렌더러와 편집기 미리보기는 점유 열·행 각각 `(크기 - 1) / 2`를 중심으로 사용한다. 점유 크기를 바꾸면 새 중심을 기준으로 이동값을 적용한다.

초기화 버튼은 입력과 미리보기만 변경하며 `선택 에셋 변경 반영`으로 저장한다. 배치는 앵커 0/0, 크기는 점유 1×1·표시 높이 128px, 그림자 위치는 열·행 0/0, 그림자 크기는 점유 열·행 배율 1/1이다. 다른 그룹의 값은 유지한다.

기존 버전 1(버전 생략 포함)은 기존 원점과 새 중심의 차이를 이동값에 더해 표시 위치를 보존한다. `PYTHONPATH=. .venv/bin/python workflow/maintenance/migrate_shadow_centers.py --asset-root /home/cbsim/ws/slime-assets --backup-root .tmp/shadow-center-v2-backup`은 검토만 수행한다. `--apply`는 새 백업 경로에 원본을 보관한 뒤 변환·등록부/잠금/카탈로그 갱신을 수행한다. 버전 2는 다시 변환하지 않으며 지원하지 않는 버전은 거절한다. 앵커·점유·표시 높이·그림자 크기는 유지한다.

그림자 크기 전환은 `workflow/maintenance/migrate_shadow_sizes.py`의 `--asset-root`, `--backup-root`, `--apply`로 수행한다. 기본은 검토만 하며, 이전 길이를 점유 열·행 수로 나누고 `shadowSizeVersion: 2`를 기록한다. 재실행은 중복 변환하지 않는다. 배율은 소수점 6자리까지 보존하여 기존 외곽 크기의 반올림 오차를 줄인다. 이동·앵커·점유 값은 바꾸지 않는다. 등록부·잠금·카탈로그를 함께 갱신한다.

기존 빌보드 크기를 공통 기본값으로 통일하려면 위 크기 마이그레이션에 `--reset-sizes`를 명시한다. 모든 등록 빌보드의 점유 배율을 1·1로 설정하므로 기존 표시 크기는 달라진다. 그림자 이동·앵커·점유·표시 높이는 유지한다. 2026-10-25 사용자 요청으로 이 기본값 통일을 수행했다. 이후 개별 편집값을 유지하려면 이 옵션을 다시 실행하지 않는다.

### 빌보드 타입별 카탈로그 조회

`map-assets asset-register --payload-file <파일>`은 신규 빌보드 한 건만 등록합니다. 입력은 `requestId`, `expectedGeneration`, `asset`이며 `asset`은 기존 시드 에셋 계약(`assetId`, `assetType`, `name`, `image`, `properties`, `metadata`)을 따릅니다. PNG·등록부·타입별 카탈로그·공용 속성을 먼저 준비합니다. 게이트웨이는 이미지 경로·크기·해시·등록부를 검증하고 서비스는 세대·기존 ID·분류를 검사합니다. 같은 요청 ID의 재시도는 동일 결과를 반환하며 기존 에셋을 덮어쓰지 않습니다. GUI의 **신규 빌보드 등록**에서 같은 JSON 파일을 입력하고 등록 후 목록을 새로고침합니다. 배치 후 `database-sync`로 파일 원장을 동기화합니다.

`map-assets asset-list`는 `{"category":"herbaceous"}`와 같이 에셋 타입을 지정할 수 있습니다. `vegetation`(자연물), `herbaceous`(화초), `large-trees`(큰 나무), `rocks-minerals`(암석광물), `props`(소품)를 사용합니다. GUI는 자연물을 기본 선택하며 전체 선택을 제공하지 않습니다. 타입 변경 시 해당 파일만 파싱하며 목록 조회에서 전체 카탈로그 재생성을 수행하지 않습니다. 기존 내부 전체 검증용 빈 payload 계약은 유지합니다.

빌보드 색인은 `slime-assets/assets/billboards/catalog.yaml`(schema 2), 타입별 계열·에셋 기록은 `catalogs/<type>.yaml`에서 관리합니다. `sync_billboard_catalog.py --write/--check`는 전체 분할 파일을 동기화·검증합니다. 저장·크롭·폐기·맵 편집의 백업과 복원에는 분할 파일도 포함됩니다.

### 콘텐츠 DB 이전과 파일 스냅샷 명령

현재 개발 편집의 배포 경로는 `database-seed → 편집 → database-sync → 에셋 원장 검토 → 소비자 잠금 갱신·배포 검증`이다. 아래 database-snapshot/database-restore 및 backend 스키마 준비 설명은 기존 구현의 기록이며 독립 에셋 서비스 전환 절차에 사용하지 않는다. 백업·복구 구현은 보류했고 테스트에서도 별도 백업을 실행하지 않는다.

연결 파일 `.local/content/connection.yaml`의 기존 다섯 필드 계약을 유지한다. `serviceOrigin`은 독립 에셋 API의 사설 HTTPS origin(로컬 격리 검사에서는 `http://127.0.0.1:8791`), `secretFile`은 해당 API와 일치하는 토큰 파일의 절대 경로, `assetRoot`는 원장 출력 대상 slime-assets 절대 경로다. `snapshotRoot`는 기존 클라이언트 계약에 필요한 로컬 기록 경로이고 `gatewayOrigin`은 기존 관리 게이트웨이 origin이다. 주소·비밀값을 추정하여 실행 중 연결 파일을 덮어쓰지 않는다. GUI·CLI는 공용 게이트웨이를 계속 사용한다.

초기 적재는 빌보드·맵·선택 이펙트를 `/internal/v1/content/seed/bundle`로 함께 보낸다. 독립 API의 초기 적재 경로 제한은 16MiB, 일반 편집 요청은 1MiB다. 현재 원장의 월드맵 표시 `world-map.yaml`과 전장 지형 매핑 `battlefield_encounters.yaml`은 허용된 루트 문서다. 몹 스폰 정의는 포함하지 않는다. 실제 실행 서버의 프록시 본문 제한도 이 계약을 수용해야 한다.

`SLIME_CONTENT_STORAGE=database`일 때 빌보드 공용 속성·맵 편집·빌보드 크롭·축소는 콘텐츠 API에 저장한다. 이미지 파일은 에셋 저장소에 유지한다. 아래 로컬 전환 검증과 배포 환경의 CDN 게시 절차를 구분한다.

- `map-assets database-seed --payload-file <파일>`: `assetRoot` 절대 경로와 `publicAssetPrefix` 정적 게시 경로를 받는다. 등록 이미지 해시를 검사하고 최초 빌보드 시드와 맵 시드를 전달한다. 이미지 파일을 DB로 복사하지 않는다.
- `map-assets database-status --payload-file <빈 객체 파일>`: 콘텐츠 DB와 원장 동기화 상태를 조회한다.
- `map-assets database-snapshot --payload-file <빈 객체 파일>`: 기존 명령 이름으로 원장 동기화를 실행한다. `database-sync`와 같은 동작이며 세대별 파일 스냅샷은 생성하지 않는다.

게이트웨이는 `SLIME_CONTENT_SERVICE_ORIGIN`, `SLIME_CONTENT_SERVICE_SECRET_FILE`, `SLIME_CONTENT_SNAPSHOT_ROOT`를 사용한다. 비밀값은 환경변수에 넣지 않고 비밀 파일 경로만 지정한다. 신규 개발 편집 연결은 slime-assets의 `asset_service.api:ASSET_INTERNAL_API_APP`을 사용하며 공개 ingress에 노출하지 않는다. 에셋 DB의 별도 마이그레이션과 런타임 역할 준비는 해당 저장소의 database/README.md 및 asset_service/README.md를 따른다. 기존 backend API는 이전 연결의 호환 구현이며 신규 독립 에셋 서비스 실행 대상이 아니다.

에셋 API가 소비 파일 전달 워커를 자동으로 실행한다. 관리 게이트웨이를 같은 API에 연결하고 `database-status`의 `consumerDelivery.running`과 `state`를 확인한다. 내장 워커가 실행 중이면 별도 주기 실행기를 중복 기동하지 않는다. 구형 API용 독립 실행은 `python workflow/maintenance/content_snapshot_worker.py --server <관리 게이트웨이 주소> --interval 60`이다. GUI와 독립된 프로세스이며 공용 게이트웨이 명령을 호출한다. `--once`는 같은 경로로 한 번 실행한다. 실행 로그는 `.tmp/content-snapshot-worker/worker.log`에 일별 회전·7일 보관하고 5초 heartbeat를 기록한다. 게이트웨이가 늦게 시작해도 내장 워커가 자동 재시도한다.

`map-assets database-restore`는 폐기되어 파일 스냅샷을 읽거나 DB에 복구하지 않는다. 보관된 스냅샷은 전환 자료이며, 현재 복구 작업에 이 명령을 사용하지 않는다.

백엔드 스키마 준비는 관리자 DB 연결로 `python -m app.content_database_admin --writer-role <관리 역할> --reader-role <게임 조회 역할>`을 실행합니다. 두 역할은 미리 생성한 서로 다른 비관리자 역할이어야 합니다. 관리 API에는 쓰기 역할, 게임 서버에는 읽기 역할의 DB 연결을 설정합니다. 이 명령은 콘텐츠 스키마에만 권한을 부여하며 서비스 역할에 DDL 권한이나 감사 기록 수정·삭제 권한을 부여하지 않습니다. 운영 스키마에 자동 적용하지 않으며 롤아웃 전에 명시적으로 수행합니다.

DB 모드의 `asset-retire-preview / asset-retire`는 확인한 세대와 에셋 revision을 검사하고 빌보드 폐기 상태·전체 맵 배치 제거·맵 revision 갱신을 같은 트랜잭션으로 처리합니다. 원본 이미지와 이력 파일은 현재 위치에 보존하며 스냅샷에도 폐기 상태를 남깁니다. 확인 후 맵이나 에셋이 바뀌면 재검수를 요구하고, 동일 실행 요청 재시도는 중복 적용하지 않습니다. 폐기된 에셋은 신규 맵 배치에 사용할 수 없습니다.

DB 모드의 빌보드 크롭·축소는 `assets/billboards/versions/<SHA-256>.png`에 새 이미지를 먼저 게시한 뒤 이미지 참조와 공용 속성을 같은 DB revision으로 저장합니다. 이전 이미지를 덮어쓰지 않으며 DB 오류 시 새 파일을 보존하여 같은 요청 재시도에 사용합니다. 크롭은 표시 위치 보정값을 함께 저장하고 축소는 기존 표시 속성을 유지합니다. 빌보드 DB 축소 payload는 `texture`, `revision`(목록의 revision 문자열), `size`입니다. 일반 타일·건물의 기존 `path`, `sha256`, `size` 계약과 구분합니다. 로컬 이미지 조회는 콘텐츠 API의 해시 검증 경로를 사용합니다. 배포 CDN에는 DB 참조 변경 전에 해당 이미지 파일을 먼저 게시해야 합니다.

에셋 API에 내장된 워커는 GUI와 독립적으로 동작한다. 게이트웨이의 기본 포트는 8771이다. 다른 포트를 사용하면 에셋 API 측 `ASSET_DELIVERY_GATEWAY_PORT`도 같은 값으로 설정한다. 게이트웨이가 다른 에셋 API를 가리키면 동기화를 보류한다.

DB 모드의 `map-assets anchor-save` 호환 명령도 공용 빌보드 속성 API로 저장합니다. 기존 요청 필드와 함께 고유한 `requestId` 및 조회 시 받은 `expectedRevision`을 필수로 보내야 합니다. 응답 유실 시 동일 요청을 다시 보내면 같은 저장 결과를 받습니다. 오래된 revision이나 선택 맵에서 사용하지 않는 빌보드는 거절합니다. 건물 전용 앵커는 이 빌보드 명령의 대상이 아닙니다.

DB 연결 설정은 `.local/content/connection.yaml`에 두면 공용 실행기와 게이트웨이가 시작할 때 자동으로 읽습니다. 다른 설정 파일은 `SLIME_CONTENT_CONFIG_FILE`로 지정합니다. 설정 파일이 존재하지만 유효하지 않으면 시작을 중단합니다. 설정은 실행 전에 전체 검증하며, 필드 누락·추가·중복이나 상대 경로는 거절합니다. 인증값은 넣지 않고 비밀 파일 경로만 기록합니다. 이 설정을 지정하면 DB 모드로 실행되며 기존 파일 모드로 자동 대체하지 않습니다.

```yaml
serviceOrigin: http://127.0.0.1:8791
secretFile: /absolute/private/content-service-secret
assetRoot: /absolute/slime-assets
snapshotRoot: /absolute/slime-assets/snapshots/content
gatewayOrigin: http://127.0.0.1:8771
```

```bash
SLIME_CONTENT_CONFIG_FILE=/absolute/connection.yaml ./scripts/workflow.sh gateway --watch
SLIME_CONTENT_CONFIG_FILE=/absolute/connection.yaml python3 workflow/common/management_launcher.py gui --watch
```

에셋 API를 실행하고 게이트웨이와 GUI에 같은 연결 설정을 사용합니다. 설정 파일은 시작할 때 읽으므로 변경 시 해당 실행기를 재시작합니다. 소비 파일 전달은 에셋 API가 자동으로 시작합니다. 최초 `database-seed`는 모든 파일을 검증한 뒤 `/internal/v1/content/seed/bundle` 한 요청으로 빌보드·맵을 같은 DB 트랜잭션에 적재합니다. 맵 적재가 실패하면 빌보드와 영수증도 롤백되며 같은 묶음 재시도는 중복 적재하지 않습니다.

2026-10-25 로컬 전환 검증: 관리 게이트웨이(8771)·GUI(8770)·콘텐츠 API(18083)를 콘텐츠 DB 모드로 연결했습니다. 빌보드 267종·맵 문서 211개를 적재했으며, 통행용으로 승인된 `cinder-path` 연결 보정 후 DB·파일 스냅샷은 세대 3입니다. 폐기된 `fallen-canopy` 채널은 배치 플레이어와 미종료 전투가 없음을 확인한 뒤 기록을 유지하고 CLOSED 처리했습니다. 읽기 전용 DB 계정으로 31개 맵을 조회했고 게임 서버 health 응답과 실제 관리 화면의 깨진 채석장 리소스 23종 로딩을 확인했습니다.

스냅샷 파일 게시 직전 오류는 이전 `current.yaml`을 유지합니다. 재실행하면 이미 완성된 세대 디렉터리를 검증하여 재사용합니다. 종료되지 않은 작업은 120초 lease 만료 후 새 실행으로 복구하며, 이전 실행의 완료 요청은 거절합니다. 복구·충돌 테스트는 격리된 테스트 DB와 임시 파일 경로에서 수행합니다. 주기 작업자의 최근 오류는 다음 재시도 전까지 남으므로 heartbeat만으로 연결의 현재 장애 여부를 단정하지 않고 `database-status` 응답과 최근 완료 로그를 함께 확인합니다.

2026-10-25 배치 후속 검증: 사용자 승인에 따라 잿빛 숲가 8개·식은 잿길 2개·묵은 과수원 83개·곡창 평야 124개의 위치만 가까운 유효 지면으로 변경했습니다. 지형·공용 속성·오브젝트 수와 종류를 보존하고 네 문서를 원자적으로 저장했습니다. DB 세대 4와 독립 작업자의 파일 스냅샷 세대 4를 확인했으며, 저장된 야외필드 26개의 접지·충돌·등록 이미지 검사가 통과했습니다. 이 검증은 DB 모드 대상이며 과거 파일 시드의 배치를 변경한 것은 아닙니다.

시드 재실행은 최초 영수증을 반환하며 이후 DB 편집값을 되돌리지 않습니다. 다른 내용의 최초 시드는 거절합니다. 공용 속성 저장으로 세대가 바뀌면 문서 revision이 같아도 이전 맵 초안은 거절하며, 다시 조회·검증한 초안만 저장합니다. 이 두 보호 조건을 실제 PostgreSQL 회귀검사에 포함했습니다.

#### 콘텐츠 DB 전환 완료 검증 범위

| 요구사항 | 구현·검증 근거 |
| --- | --- |
| 맵·빌보드 DB 원본 | 콘텐츠 스키마의 맵 문서·격자·배치 테이블과 에셋별 공용 속성 테이블. 로컬 DB에 빌보드 267종·맵 문서 211개·건물 속성 39종 적재 |
| 이미지 파일 유지 | DB에는 경로·SHA-256·버전·규격을 보관. 크롭·축소는 에셋 저장소에 불변 이미지 게시 후 DB 참조 갱신 |
| 공용 속성 단일 정의 | 에셋 ID별 공용 속성을 조회 시 적용. 맵 배치의 공용 속성 중복 필드는 검증에서 거절 |
| 충돌·멱등성 | PostgreSQL 회귀검사에서 revision·세대 충돌, 동일 요청 재시도, 같은 ID의 다른 요청 거절, 트랜잭션 롤백 검증 |
| 시드 보호 | 최초 묶음 원자 적재·재시도 검증. 시드 재실행은 이후 DB 편집값을 덮어쓰지 않으며 다른 초기 묶음은 거절 |
| 독립 주기 스냅샷 | GUI와 별도 작업자가 게이트웨이를 호출. 실제 세대 4 저장 후 자동 스냅샷 완료·pending 해제·파일 전체 해시 검증 |
| 실패·재시작 복구 | 파일 게시 실패 시 이전 포인터 보존, 완성 세대 재사용, lease 만료 재시작, 오래된 완료 요청 거절, 빈 DB 복구 테스트 |
| 운영 조회 | 게임 API·worker의 DB 카탈로그 및 요청별 읽기 스냅샷. 읽기 계정의 31개 맵 조회·게임 health·관리 화면 리소스 로딩 확인 |
| 배치 데이터 | 저장된 야외필드 26개의 접지·충돌·등록 이미지 검사 통과. 승인된 위치 변경 외 데이터 보존 |

검증 환경은 로컬 PostgreSQL과 로컬 관리·게임 서버입니다. AWS 배포는 수행하지 않았습니다. 배포 시 CDN 이미지 선게시와 비밀·DB 연결 설정을 해당 환경에 적용해야 합니다. 과거 파일 시드는 보존하며 현재 DB 변경을 확인하려면 DB 모드 또는 최신 `current.yaml` 스냅샷을 사용합니다. 기존 파일 모드 검사에서 발견한 이전 배치 오류를 최신 DB의 오류로 간주하지 않습니다.

### 에셋 원장 지연 동기화 (2026-10-25 정정)

워크플로우는 DB를 즉시 수정하고 독립 주기 작업자가 `map-assets database-sync`로 에셋 원장을 지연 동기화합니다. 맵 원본·등록부와 인접 백엔드의 `map-data.lock.yaml` 파일 집합·해시를 검증하고, 맵이 변경되면 원본·등록부와 백엔드 잠금을 함께 갱신합니다. 변경할 문서가 없거나 같은 세대의 완료 영수증이 있어도 파일 일치를 재검증합니다. 잠금이 없거나 기존 상태가 다르면 완료로 취급하지 않습니다. 처리 중 예외가 발생하면 변경 파일의 이전 내용을 복원합니다. 이 복원은 프로세스 강제 종료나 시스템 장애에 대한 원자적 트랜잭션을 보장하지 않으므로 이후 파일 비교가 필요합니다. 프론트엔드 잠금은 직접 갱신하지 않습니다. 변경 없는 파일은 다시 쓰지 않습니다. 파일 원장을 재시드했을 때 DB와 동일한 속성·맵을 복원할 수 있어야 합니다.

세대별 스냅샷 생성은 중단했습니다. `snapshots/`는 이전 구현의 전환 자료로 Git에서 제외하며 원장으로 사용하지 않습니다. 이전 완료 세대는 검증된 보관 자료에서 한 번 원장에 반영합니다. 실행 잠금·완료 영수증은 에셋 레포의 Git 제외 경로 `.local/content-ledger/`에서 관리합니다. 기존 `database-snapshot` 명령과 `snapshot` 실행기 이름은 실행 중인 설정 호환을 위한 별칭이며, 현재 동작은 원장 동기화입니다. 위 스냅샷을 정식 파일 원장으로 설명한 내용보다 이 절을 우선합니다.

### 크롭 알파 기준

`map-assets asset-crop-preview`와 `asset-crop`은 선택 필드 `alphaThreshold`를 받습니다. 0~254 정수이며 생략하면 5입니다. 이 값 이하의 픽셀을 외곽 범위 계산에서 제외하고 내부 픽셀은 보존합니다. `"auto"`는 알파 질량의 1% 이내에서 최대 64까지 기준을 제안합니다. 자동 제안은 이미지 의미를 판별하지 않으므로 분홍색 바운딩박스를 확인하세요. GUI 자동 찾기는 기준값과 범위만 갱신하며 저장하지 않습니다. 기준 변경 후에는 범위를 다시 확인해야 합니다. 저장은 같은 revision·texture·alphaThreshold와 확인 토큰을 사용합니다.

### 빌보드 단일 이미지 원본

DB 모드의 크롭·축소는 `assets/billboards/<에셋 ID>.png` 한 개를 원자적으로 교체합니다. `versions/<해시>.png`를 누적 생성하지 않습니다. DB의 SHA-256·크기·게시 참조와 공용 속성을 먼저 갱신하고, 같은 확인 토큰으로 파일 게시를 재시도할 수 있습니다. 더 최근 이미지가 있으면 과거 요청으로 덮어쓰지 않습니다. 원장 동기화와 이미지 저장은 같은 잠금을 사용합니다. 등록부·카탈로그의 이미지 정보는 원장 지연 동기화에서 실제 파일 검증 후 갱신합니다. 소비자 잠금은 별도 배포 준비에서 채택한 원장 버전에 맞춰 갱신합니다. 이전 이미지의 복구는 Git 이력으로 관리하며 DB의 과거 해시가 과거 PNG 보관을 의미하지 않습니다.

### 지형 이펙트 편집

대상 영역과 프레임 영역의 네 좌표는 0~1 비율이다. ↑·↓ 또는 좌표의 −0.01·+0.01 버튼 한 번에 0.01씩 이동하고 소수 셋째 자리 이하도 직접 입력할 수 있다. 왼쪽은 오른쪽보다, 위쪽은 아래쪽보다 작아야 한다.

정렬 편집기의 불투명도는 0~1 비율이다. 숫자를 직접 입력하거나 ↑·↓와 −0.01·+0.01 버튼으로 조정한다. 예를 들어 0.375에서 한 단계 올리면 0.385가 된다. 양 끝에서는 0 또는 1에 멈춘다. 변경 중에는 미리보기로 비교하고, 취소하면 마지막으로 불러오거나 저장한 값으로 돌아간다.

맵 편집의 `지형 이펙트 · 발광·나방`에서 설정을 초안에 추가·교체·삭제하고 기존 검증·미리보기·저장을 사용합니다. 이력 되돌리기와 임시저장도 같은 초안을 사용합니다. 현재 편집 대상은 야외필드입니다.

`map-edit-preview`와 `map-edit-save`는 선택적 `terrainEffects` 전체 목록을 받습니다. 생략하면 기존 값을 보존하고 `[]`는 전체 제거입니다. 지형 문서 메타데이터로 DB에 저장되며 기존 원장 지연 동기화가 YAML에 반영합니다. 별도의 이미지·점유·충돌 데이터는 생성하지 않습니다.

각 항목은 `version: 1`, 고유 `id`, `kind`(`glow` 또는 `moths`), `color`(`#RRGGBB`), `radius`(0.05~8 타일), `intensity`(0~1), `periodMs`(250~120000), `height`(기준 0~1024px, 실제 0.5배), `seed`(0~2147483647 정수)를 지정합니다. `moths`에는 `count`(1~24)가 필요합니다. 맵당 최대 128개입니다. `position: {column, row}` 또는 빌보드 배치 ID인 `objectId` 중 하나를 사용합니다. 연결 대상 이동 시 함께 이동하고, 연결 대상 삭제 시 이펙트도 수정해야 합니다.

발광은 공용 렌더러의 가산(ADD) 블렌딩으로 배경에 광량을 더합니다. 중심에서 바깥으로 부드럽게 감쇠하며 주변 이미지의 실제 광원 계산은 바꾸지 않습니다. 발광은 등록된 4×2 8프레임 시트를 순환 재생합니다. 빌보드 연결 발광은 낮고 넓은 갓 시트를, 좌표 지정 발광은 후광 시트를 사용합니다. 포자 시트를 갓 발광으로 임의 선택하지 않습니다. 시드는 시작 프레임만 분산하며 periodMs를 한 주기로 사용합니다. 연결 발광은 본체 렌더링 후 실제 이미지 앵커에서 높이를 차감하고 본체 바로 위 깊이를 사용하므로 앞쪽 수관에 가려집니다. 시트가 누락되면 명시적으로 실패합니다. 별도 광원·블룸 후처리·렌더 타깃은 추가하지 않습니다. 나방은 공용 렌더러가 그리는 비행·날갯짓 애니메이션입니다. 원본 이미지에는 빛을 합성하지 않습니다. 렌더링 시간만 사용하며 프레임마다 API를 호출하지 않습니다. PNG 내보내기는 촬영 시점의 프레임을 담습니다.

### 곤충 무리 시트 이펙트

`terrainEffects` 버전 2의 `moths`는 3마리, `fireflies`는 7마리를 담은 4×2·8프레임 시트를 사용합니다. `count`는 각각 3·7로 검증합니다. `periodMs`는 전체 시트 한 바퀴의 시간이며 `radius`는 타일 폭 기준 시트 표시 폭입니다. 일반 알파 합성으로 곤충 본체를 유지하고 씨드는 시작 프레임을 분산합니다. 위치·연결 대상의 깊이를 사용해 앞쪽 나무 뒤에 가려집니다. 기존 버전 1 나방 계약은 호환 유지하며 신규 GUI 등록은 버전 2를 사용합니다. 이펙트 등록은 빌보드 점유·통행을 추가하지 않습니다.

### 맵 지형·식생 정적 색상 보정

야외 맵의 지형 데이터에 선택적 `ambientTint: '#607c90'`을 저장할 수 있습니다. GUI는 저장된 값을 미리보기·PNG 내보내기에 적용하며, CLI의 `map-edit-preview`/`map-edit-save`는 동일한 선택 필드를 받습니다. 생략하면 기존 값을 보존하고 `#ffffff`로 저장하면 보정을 해제합니다. 값은 정확한 `#RRGGBB` 문자열이어야 합니다.

공용 렌더러는 지형 메시 정점과 정적 빌보드의 곱셈 틴트를 생성 시 적용합니다. 캐릭터·UI·결계탑·웨이포인트·지형 이펙트는 원색을 유지합니다. 수관 그림자나 주변 광원 계산은 추가하지 않으며, 기존 렌더 패스와 프레임 처리 구조를 유지합니다. 원본 이미지·공용 빌보드 속성·충돌·통행 데이터는 바꾸지 않습니다. 설정 없는 맵은 이전 표시를 유지합니다.

### 발광 이펙트 좌표 검수

맵 검수의 `발광 이펙트 좌표 검수`는 빌보드에 연결된 공용 발광 영역과 프레임별 정렬 영역을 편집한다. 이미지는 등록 원본을 유지하며, 저장은 콘텐츠 DB의 `effect_assets`에 반영한다. 독립 원장 동기화 작업자가 `assets/sprites/effects/catalog.yaml`과 등록부를 갱신한다. 맵별 연결 객체·배치 좌표는 기존 맵 편집에서 관리한다.

GUI와 CLI는 `map-assets effect-list`, `effect-load`, `effect-save`를 공유한다. 목록은 `{}`, 조회는 `{"id":"glow-mushroom-single-v1"}`을 사용한다. 저장은 `id`, 조회 응답의 `revision`을 넣은 `expectedRevision`, UUID `requestId`, `alignment`를 전달한다. `alignment`는 고정 연결 식별자 `texture`·`key`, 밝기 `alpha`, 정규화된 좌·상·우·하 `target`, 프레임별 사각형 `frames`다. 등록된 다른 이펙트 시트로 교체할 때는 동일한 저장 요청에 선택적 `image` 경로를 넣는다. 경로는 에셋 등록부의 이펙트 PNG여야 하며 기존 `expectedRevision`·`requestId` 검증을 동일하게 적용한다. 동시 편집 충돌은 최신 원본을 조회하여 해결한다. 프레임 재생은 브라우저에서 처리하며 미리보기만으로 저장하지 않는다.

나방·반딧불(`renderer: swarm`)도 같은 좌표 검수를 사용한다. 연결 빌보드 없이 4×2 시트를 재생하며 대상 영역은 맵 반경으로 정해지는 정사각형의 정규화 좌표다. 기본 `[0,0,1,1]`은 기존 위치·크기를 유지한다. 나방은 가산 합성, 반딧불은 일반 알파 합성으로 게임과 동일하게 검수한다. 맵별 높이·반경·주기는 기존 맵 편집에서 조정한다.

## Kimodo 비양자화 ROCm 생성기

`kimodo` 서비스와 `/management/frame/kimodo-generator/` 페이지를 추가했다. GUI·통합 CLI는 공용 게이트웨이, GPU 대기열, `.tmp/test/kimodo/` 기록을 공유한다. 텍스트 인코더는 비양자화 BF16, 모션 모델은 FP32로 AMD ROCm에서 실행한다. 모델 다운로드는 고정 Ollama FP16 GGUF를 받아 검증하고 Kimodo용 safetensors로 변환한다. SOMA와 LLM2Vec 어댑터는 고정 공개 리비전에서 받는다. 모델 준비·JSON 요청·출력 범위는 [Kimodo 사용 설명](../generators/kimodo/README.md)을 따른다. 기본 스텝은 100이며 2스텝은 실행 연결 검사에만 사용한다. 선택 삭제·초기화·우선 실행·취소·재개는 공용 계약을 사용한다.

GUI **모델 다운로드**와 CLI `command kimodo prepare`는 같은 백그라운드 다운로드를 요청한다. HTTP 입력은 `{"action":"prepare"}`이며 추가 필드를 받지 않는다. `model-status`의 `preparation_status`는 `idle`, `running`, `completed`, `failed` 중 하나다. `ready`는 현재 파일 준비 상태를 나타낸다.

Kimodo 출력 방향: GUI의 `출력 방향 · 복수 선택`과 CLI JSON의 `directions` 배열을 공유한다. 허용 방향은 생성기 README를 따른다. 생략한 과거 요청은 `front_left`, 빈 배열·중복·미지원 값은 거절한다. 여러 방향은 비교 MP4와 ZIP의 방향별 원본 PNG·MP4로 저장하며 모션 추론은 한 번만 실행한다.

Kimodo 신규 직접 포즈·DWPose 영상은 SOMA 원본과 동일한 30fps·동일 프레임 수다. 기존 16fps 이력은 유지한다.

Kimodo 카메라 고도: GUI의 `카메라 고도`와 CLI JSON의 `camera_elevation_degrees`는 정수 0·15·30을 사용한다. 양수는 대상 위에서 내려다보는 각도이며, 생략한 과거 요청은 0도다. 좌우 출력 방향과 함께 적용하고 SOMA 렌더·직접 포즈·DWPose 비율 계산에 같은 카메라 회전을 사용한다. 이력 복원 시 저장된 고도를 불러오며 모션 원본은 회전하지 않는다.

### 개발 DB의 배포 원장 출력 — 2026-10-30

`map-assets database-sync`의 URL·CLI 계약은 유지합니다. 원장 출력은 개발 DB 편집 결과를 기존 에셋 저장소 경로에 반영하며 커밋·푸시·배포를 자동 실행하지 않습니다. 결과의 `changedFiles`는 에셋 저장소 상대 경로와 `beforeSha256`·`afterSha256`을 제공하며, `consumerLocksUpdated`는 이번 실행에서 백엔드 맵 잠금을 갱신했을 때 true입니다. 변경 파일 수에는 갱신한 잠금도 포함됩니다. 수신 payload의 최상위 필드·세대·맵 revision 목록과 허용 맵 경로를 검사하며 `monster_spawns/`는 공개 맵 출력 대상이 아닙니다. `map_spawns/`는 플레이어 시작점 정보로 유지합니다. 이는 모든 중첩 도메인 필드의 공개 검증 완료를 의미하지 않습니다.

원장 반영 중 예외가 발생하면 실제 교체한 파일만 이전 내용으로 되돌린다. 교체 후 외부에서 다시 변경된 파일은 덮어쓰지 않고 복원 확인 필요로 중단한다. 임시 파일은 대상 디렉터리에서 고유 이름으로 만들고 대상 파일의 권한을 유지한다. 여러 파일 사이의 강제 종료·시스템 장애 복구를 보장하지 않으므로 재실행 전에 맵 원본·등록부·백엔드 잠금 상태를 확인한다.

출력 이후 소비자 잠금이 기존 해시를 가리키면 소비 검증이 실패할 수 있습니다. 배포 준비에서 원장 버전을 검토·고정한 뒤 각 소비자의 잠금 갱신·검증을 완료해야 합니다. 자동으로 인접 저장소를 고치는 동작은 제공하지 않습니다. 독립 에셋 DB API 연결과 소비자 배포 준비의 자동화는 후속 구현 범위입니다. 이번 변경은 출력 대상 경계와 전달 검증을 다루며 운영 DB·원장 파일에 자동 적용하지 않았습니다.

원장 동기화의 로컬 영수증이 없거나 DB 완료 세대와 다르면 독립 에셋 API에 `snapshots/export?replay=true`로 현재 세대를 다시 요청한다. 과거 백업·파일 스냅샷을 읽지 않는다. 원장 출력과 DB 완료 응답의 완료 여부·세대가 전달된 원장과 일치할 때만 로컬 영수증을 원자적으로 교체한다. 완료 응답이 불명확하면 완료로 표시하지 않고 다음 조회에서 DB 상태와 재출력을 확인한다. 연결 API가 재출력을 지원하지 않으면 명시적으로 실패하며 구 스냅샷 복구로 우회하지 않는다.

DB 폐기 원장을 출력할 때 등록부의 `source.lifecycle_status`를 `retired`로 기록하고 활성 빌보드 카탈로그·공용 표시 속성에서 제외한다. 원본 이미지 경로와 파일은 보존한다. DB가 전달한 맵 배치 제거를 함께 출력하며 소비자 잠금 파일은 별도 배포 준비에서 갱신한다. 같은 폐기 세대를 반복 출력해도 폐기 에셋을 활성 목록에 복원하지 않는다.

DB 이미지 편집은 해시별 `assets/billboards/versions/<SHA-256>.png`를 불변 파일로 먼저 게시한 뒤 DB 참조를 변경한다. 파일 게시 실패 시 DB 요청을 보내지 않는다. DB 응답 유실 시 같은 확인 토큰으로 재시도하며 게시 파일은 남긴다. 같은 경로에 다른 내용이 있으면 거절한다. 원장 출력은 이전 등록 버전을 보존하고 새 버전을 추가해 카탈로그 참조를 전환한다. 단일 원본 경로 덮어쓰기를 전제로 저장된 이전 확인 토큰은 재검수가 필요하다. 생성 이력·백업과 별개인 등록 이미지 버전이며 자동 정리는 아직 구현하지 않았다.

Kimodo 제자리 보행 보정: GUI 체크박스와 CLI 생성 JSON의 `remove_horizontal_motion` 불리언을 공유한다. 생략 시 false이며, true는 추론 후 골반의 X·Z 이동만 제거한다. 원본 `motion.npz`와 보정본 `motion-in-place.npz`를 함께 보존하고 SOMA·오픈포즈 출력에 같은 보정본을 사용한다.

Kimodo 선택 참조 비율: `proportion_images`는 최대 8장의 base64 이미지 배열이다. 생략하면 기존 SOMA 투영을 유지한다. GUI 체크박스를 켰을 때만 이 배열을 전송한다. 공용 입력 사본·해시·이력 복원을 사용하며 GPU 작업자가 신뢰도 가중 비율을 추정해 OpenPose 출력에만 적용한다. 결과 ZIP에는 추출 포즈와 채택 근거가 포함된다. 상세 제한은 `generators/kimodo/README.md`를 따른다.

Kimodo `generate`의 `openpose_scale_percent`는 OpenPose 출력 크기(10~100%, 기본 85%)입니다. `--payload-file` 요청에도 동일하게 적용합니다. 기존 여백 32px을 포함한 자동 맞춤 크기를 100%로 하여 지정 비율로 축소하며 SOMA와 신체 비율은 유지합니다. 요청·결과·포즈 JSON에 저장하고 이력에서 불러옵니다. 이 필드가 없는 과거 작업의 재개·입력 복원은 기존 크기인 100%를 유지합니다.

### 맵 안개 이펙트

`map-assets effect-register --payload-file <파일>`은 등록된 이미지 경로를 포함한 이펙트 원장 한 건만 신규 등록합니다. 기존 ID는 덮어쓰지 않고 거절합니다. `effect-list`·`effect-load`·`effect-save`는 좌표 검수 GUI와 동일한 DB 원장을 사용합니다. 안개는 `renderer: fog`, 맵 배치는 `kind: fog`·`version: 2`와 독립 `position`을 사용합니다. `radius`는 타일 영역의 한 변 길이이며 최소 2입니다. 8칸 시트는 초당 6프레임으로 재생하고 일반 알파 합성으로 표시합니다. 저장 후 `database-sync`로 에셋 원장에 반영합니다.

### Kimodo 포즈 처리 이관 · 2026-11-01

신규 GUI 경로는 Kimodo SOMA 렌더 → VideoX-Fun DWPose → 선택 참조 관절 길이 보정 → `dwpose-<direction>.mp4`입니다. Kimodo의 `pose_include_hands`, `pose_include_face` bool은 기본 false이며 출력·요청에 저장합니다. `openpose_scale_percent`는 포즈 영상 중심 기준 고정 배율입니다. 관절 보정은 SOMA 3D 길이 기준 고정 배율을 사용하여 2D 회전 단축을 유지합니다. 상세 계약은 [Kimodo 사용법](../generators/kimodo/README.md)을 따릅니다.

### 건물 공용 앵커 관리

등록·편집 화면에서 앵커 X/Y는 이미지 폭·높이 대비 비율로 각 0.01씩 조정한다. 그림자 열·행 이동은 0.1타일, 열·행 배율은 0.1배, 가로·세로 크기 보정은 1px씩 조정한다. 소수 입력의 방향키와 증감 버튼은 현재 값에서 한 단계 이동하며 허용 범위의 끝에서 멈춘다. 예를 들어 건물 앵커 0.375에서 ↑를 누르면 0.385가 된다. 직접 입력은 더 세밀한 소수도 허용한다. 필드별 증감량의 근거는 커밋 `e1098130`의 `tools/management/gui/ui/gradio/building_editor_panel.py`다.

건물 표시 속성을 편집하면 저장 버튼 위의 ‘저장할 표시 속성’에서 변경한 항목의 기존 값과 편집값을 확인한다. 저장 결과가 불확실하면 ‘저장된 속성과 비교’를 눌러 해당 요청값과 현재 건물 목록의 저장값을 대조한다. 차이가 있으면 항목별 두 값을 표시하며 편집 중인 입력은 유지된다. 이 조회는 현재 상태를 비교하므로 다른 작업자가 같은 값을 저장한 경우까지 구분하지는 않는다.

맵 검수 분류의 **건물 에셋 관리** 페이지에서 등록 건물·사용 맵을 조회하고 이미지 기준 앵커를 편집한다. 건물 점유 크기와 출입구는 맵 배치에서 관리한다. CLI는 같은 게이트웨이의 `map-assets building-list`와 `map-assets building-save`를 사용한다. 목록 입력은 빈 JSON 객체이며, 저장은 `texture`, 목록의 `generation`, `expected`와 `properties`의 `anchorX`·`anchorY`를 지정한다. 세대나 이전 앵커가 변경되면 저장을 거절하므로 목록을 다시 불러온다. DB 저장 후 원장은 주기적으로 동기화된다.

<a id="building-image-cache"></a>
**건물 이미지 캐시** — `map-assets building-list`의 각 에셋에 포함된 `imageSha256`은 등록 정보와 대조한 PNG의 SHA-256이다. 갤러리·상세 원본·타일 미리보기·사용 맵은 `/management/assistant/building-image/{texture}?sha256={imageSha256}`을 공유한다. 해시가 현재 등록본과 일치하면 `private, max-age=86400`, 없거나 다르면 `no-store`로 응답한다. 구형 게이트웨이에서 해시가 빠지면 UI는 `?generation=`에 세대 번호를 붙인다. 이 경우 같은 세대에서 발생한 이미지 변경을 주소로 구별할 수 없다.

동일 ID로 등록 이미지를 변경하면 **건물 목록 다시 읽기**로 새 주소를 가져온다. `building-save`는 표시 속성 저장용이다. [이미지 교체·캐시 검수·원복 절차](building-renewal.md#building-cache)를 따른다.

<a id="building-replace"></a>
#### 동일 ID 건물 이미지 교체

건물 상세에서 **이미지 교체 → 교체할 이미지 → 교체 전후 비교**를 선택한다. 현재 이미지와 후보, 크기, SHA-256, 사용 도시와 배치 수를 확인한다. **이 이미지로 교체**를 누르면 같은 ID를 쓰는 모든 배치에 적용되고 목록을 다시 읽는다. 취소하면 파일을 쓰지 않는다. 앵커·그림자·표시 폭·점유 타일·입구는 유지한다. 외형이나 비율이 달라졌다면 타일 격자에서 접지를 다시 확인한다. 공용 결계탑은 대상에서 제외한다.

CLI는 `slime-workflow` 루트에서 실행한다. `PNG`는 한 변 최대 512px, 16 MiB 이하인 투명 단일 PNG의 경로다. 첫 명령의 `before`, `after`, `maps`, `properties`, `frontendLock`을 확인한다. 실제 교체를 결정한 경우에만 반환된 `reviewSha256`을 `REVIEW`에 넣어 두 번째 명령을 실행한다.

```bash
python3 tools/manager.py command map-assets building-replace-preview --texture "$ID" --image-file "$PNG"
python3 tools/manager.py command map-assets building-replace --texture "$ID" --image-file "$PNG" --review-sha256 "$REVIEW"
```

통합 MCP의 `preview_building_image_replacement(texture, image_base64)`와 `replace_building_image(texture, image_base64, review_sha256)`도 같은 명령을 쓴다. PNG는 데이터 URL 접두어 없이 Base64로 보낸다. 게이트웨이 JSON은 `texture`, `imageBase64`를 받고 저장 시 `reviewSha256`을 추가한다. 이 값은 검토 대상 일치 확인용이다. 디자인·화풍 검수 결과는 [교체 기준](building-renewal.md#building-review)에 따라 별도로 확인한다.

원본이나 후보, DB 세대, 배치 또는 속성이 바뀌면 다시 검토한다. 교체 시 기존 PNG와 등록 행, 검토 정보는 `slime-assets/.local/content-ledger/building-replacements/<backupId>/`에 남는다. 프런트엔드 잠금에 해당 경로가 있으면 그 행의 해시도 바꾼다. 응답 유실 시 `building-list`의 `imageSha256`과 등록 행을 먼저 확인한다. 원복하려면 현재 상태와 백업을 대조하고 `original.png`를 후보로 같은 절차를 진행한다.

신규 건물은 `map-assets building-register`로 등록한다. 입력 JSON에는 `texture`(예: `town-iseulon-house-v1`), 목록의 `generation`, 고유한 `requestId`, 512px 이하 투명 PNG의 `imageBase64`, `properties`의 `anchorX`·`anchorY`를 지정한다. 원본 PNG와 불변 등록 항목을 먼저 게시하고 DB에 속성을 등록한다. 전송 오류로 성공 여부가 불명확하면 같은 입력과 요청 ID로 재시도한다. 건물 관리 화면에서도 PNG·ID·앵커를 입력한다.

`map-assets building-retire`는 `texture`, 목록의 `generation`, 고유한 `requestId`를 받는다. 서버는 같은 세대 잠금에서 모든 마을의 사용 여부를 재검사하고, 사용 중이면 거절한다. 삭제는 건물 공용 속성과 활성 목록에서 제외하며 PNG 원본과 등록 이력은 보존한다. 화면은 대상 확인과 취소를 제공한다. 건물 에셋 등록·삭제는 맵에서 건물을 배치하거나 기존 배치를 변경하지 않는다.

미리보기에서 사용 맵 배치를 선택하면 해당 배치의 점유 크기와 건물 표시 폭을 기준으로 80×40 타일 위에 건물을 표시한다. 노란 선은 점유 타일, 빨간 표시는 앵커, 회색 점선은 주변 타일이다. 앵커 입력은 저장 전에 미리보기에 반영된다. 사용 중인 맵 배치가 없으면 원본 이미지만 표시한다.

### Kimodo 검수 3D 비율 후보 · 실험

`kimodo generate --payload-file`의 선택 필드 `proportion_reviewed_multiview`는 출처가 같은 `reference_observations`와 가중 3D `skeleton`을 담은 `kimodo-reviewed-multiview-bundle-v1`을 받는다. `proportion_images`와 이미지 해시가 일치해야 하며 새 다중 시점 추정·관절 수동 수정과 동시 사용은 거절한다. 작업자는 참조 사본의 해시를 재검증하고 가중 몸 비율과 코–어깨 수직 축을 시험 적용하며 원본 관측과 비율도 보존한다. GUI에서도 묶음을 명시적으로 불러오고 생성 이력에서 복원할 수 있다. 얼굴 3D 점은 기본적으로 SOMA 앵커에 자동 적용하지 않는다. 출처가 기록된 `proportion_face_anchor_calibration`을 명시하면 직접 포즈의 코·눈·귀 앵커에 시험 적용하고 생성 시 골격·리그 결합을 검사한다. 가림 판정은 제공하지 않는다. 출처 확인은 품질 승인과 다르다. 선택적으로 `proportion_projected_hip: true`를 지정하면 검수 골격이 적용된 같은 시도의 SOMA 직접 포즈를 이용해 매 프레임 DWPose 골반을 재구성한다. 이 값은 DWPose 검출점이 아니며 다른 누락 관절은 복원하지 않는다. 기본값은 꺼짐이며 골격·프레임 출처가 맞지 않으면 실패한다. 출력 기록의 `hip_projection_enabled`와 방향별 `hip_reconstruction`에서 사용 여부와 출처를 확인한다.

### Kimodo 순차 동작 생성

공식 가이드에 따라 한 구간은 1~2개 행동에 집중합니다. `prompt`에 줄마다 독립된 설명을 넣고 선택 필드 `segment_frames`에 각 구간 프레임 배열을 전달합니다. 예: 3줄과 `[90,120,90]`, 전체 `frames: 300`. GUI의 순차 생성 구간 프레임은 `90 120 90`으로 입력합니다. 비우면 기존 단일 프롬프트입니다. 공식 `multi_prompt=True`, 기본 전환 5프레임을 사용하며 저장한 키프레임을 순차 구간과 함께 사용할 수 있습니다. 임의 키프레임 JSON 업로드는 지원하지 않습니다. 공식 내부 연결용 제약은 사용됩니다. 설정 스텝은 구간마다 적용됩니다. 현재 전체 300프레임 제한은 유지합니다.

근거: https://research.nvidia.com/labs/sil/projects/kimodo/docs/key_concepts/limitations.html 및 공식 user_guide/cli.md.

### 웨이포인트 이펙트 교체

맵 이펙트 좌표 검수의 ‘웨이포인트 이펙트 교체’에서 등록된 이미지·애니메이션 경로와 4×2 8프레임 이펙트 JSON을 입력하고 대상·경로를 확인한 뒤 교체한다. 선택 또는 입력 변경 시 재확인하며 취소는 저장하지 않는다. CLI는 동일 게이트웨이의 `map-assets effect-replace --payload-file`을 사용하며 입력은 기존 `id`, `expectedRevision`, UUID `requestId`, 새 이펙트 문서 `effect`다. 등록 경로·DB 리비전을 검증하고 이전 이펙트 DB 항목을 새 항목으로 교체하며 원본 파일 삭제는 별도 작업이다.

### 도시맵 원장 초안 명령

`map-assets city-edit-load`는 `{"map":"stonewarm"}` 입력으로 도시 원장 문서와 콘텐츠 세대·문서 revision을 조회한다. `city-edit-preview`는 조회 결과의 `map`, `generation`, `revision`, `document`를 입력받아 워크플로우에서 도시 배치 검증을 수행하고 초안 토큰을 반환한다. `city-edit-save`는 같은 입력에 반환된 `token`을 추가해 저장한다. 저장 직전 워크플로우가 도시 배치를 다시 검증하고, 에셋 서비스는 세대·revision 충돌 검사를 수행한다. 입력 문서 전체를 전달하므로 저장 전 기존 빌보드·건물·지형 변경을 확인한다.

명령은 콘텐츠 DB 모드에서 사용하며 서비스와 게이트웨이에 변경된 코드가 반영되어야 한다. 현재 이 명령은 CLI와 공용 게이트웨이에서 제공하며 도시맵 GUI 편집 패널은 아직 연결하지 않았다.

## 스프라이트 시트 편집기

[캐릭터 모션 연결 실험](tools/sprite-sheet-editor/README.md#캐릭터-모션-연결-실험)은 같은 캐릭터의 모션 전환 시 흔들림을 **사용 위치**별로 검수한다. 야외필드는 대기·걷기·휴식, 전투액션은 준비·공격·피격·준비 복귀를 각각 검수한다. 오프라인에서도 `gui/motionLab.mjs`의 `motionScope`로 구분한다. 필드와 전투의 표시 높이와 지면은 독립적이므로 두 위치의 차이를 근거로 앵커·배율·전면 거리를 맞추지 않는다. 사용 위치를 바꾸기 전에 좌우 방향별 전환 셀과 발 접지·몸통 중심·체격 변화, 미검수 구간을 기록한다. 위치 변경 시 임시 보정값과 재생 순서는 초기화되며 원본과 게임 바인딩은 유지된다.

몬스터 전투 액션은 같은 방향의 공격과 피격을 각각 한 시트로 준비한다. 별도 전투 대기 시트 제작 계획은 철회한다. 슬라임은 두 눈이 보이는 왼쪽 방향을 사용한다. 신규 등록은 대기·공격·피격을 지원하며 게임 재생 연결은 시트별로 적용한다. 검색 분류와 등록 기능은 실제 이미지의 방향을 판별하지 않으므로 이미지를 직접 검수한다.

등록 애니메이션 검수는 이 편집기로 통합한다. 관리 메뉴의 중복 등록 애니메이션 항목은 제거하고 기존 `static-review`의 등록 애니메이션 문서 링크는 편집기로 전환한다. `action=asset:<animationId>`를 보존하여 등록부에서 정확히 일치하는 단일 시트를 불러온다. 여러 시트가 연결되어 있으면 검색 선택을 안내하며 임의 방향을 불러오지 않는다. 맵 등 다른 정적 검수와 기존 서비스 명령·기록 경로는 유지한다. 직접 링크는 `sprite_source=assets|baseline&sprite_path=<등록 상대 경로>`도 지원한다.

화면 순서는 원본 검색 → 현재 원본 정보 → 편집·재생 캔버스 → 옵션 → 저장이다. 편집 기본 범위는 **현재 시트 전체**다. 캔버스 앵커 드래그는 각 프레임에 같은 이동량을 적용하며, 숫자 앵커 입력은 선택 범위를 같은 좌표로 지정한다. 동작·방향 선택은 재생 범위만 바꾸고 다른 시트를 수정하지 않는다. 재생 정지는 표시 중인 프레임을 유지한다.

검수 오버레이는 발 중심·앵커 높이 기준선·바닥 그림자·이전 프레임이다. 발 중심은 등록 `contacts` 또는 복원한 발 좌표 이력으로 표시하며 없으면 미등록을 안내한다. 앵커를 실제 발 좌표로 추정하지 않는다. 게임 크기는 등록 신체 높이와 출력 신체 높이의 비율로 고정하며 값이 없는 경우 직접 입력한다. 스프라이트 크기는 소형 40px, 중형 80px, 대형 120px 중 선택하거나 출력 높이를 직접 입력한다. 원본 갱신을 확인하면 변경한 출력 높이를 gameBodyHeight로 저장한다. 버전별 출처가 있으면 공용 출처보다 우선한다. 모든 오버레이와 검수 배율은 다운로드·원본 업데이트 이미지에서 제외한다.

몬스터의 대기·공격 시트는 몬스터 원장의 `sprite_sheet_versions.source_metadata`와 동작 연결에서 신체 기준과 출력 배율을 읽는다. 게임에서 공격은 대기 이미지의 배율을 유지하므로 원본 기준 높이는 두 시트 모두 대기 첫 프레임 높이의 75%다. 대기 첫 프레임 크기를 다시 편집할 때는 두 시트의 기준 높이를 함께 확인한다. 야수는 일반 80px·장로 120px, 이끼등거북은 일반 40px·과수원 80px다. 공유 원본은 일반 개체 기준으로 두고 변종 검수는 해당 크기를 선택해 원본 갱신 없이 미리보기로 확인한다. 실제 게임은 조우별 체급을 사용한다.

**앵커 이력 저장·복원**은 공용 `anchor-save`, `anchor-history`, `anchor-load`를 사용한다. 현재 이미지 해시·등록 버전·프레임 영역이 일치할 때 복원하며 확인 중 원본이나 편집이 달라지면 거절한다. 앵커·발 중심·발 끝점 이력의 앵커를 복원하고 발 좌표는 오버레이로 제공한다. 저장은 원본 적용과 별개이며 크롭 변경은 먼저 원본 업데이트해야 한다. 등록 애니메이션 ID·버전이 없는 직접 PNG나 베이스라인은 좌표맵 다운로드와 원본 업데이트를 사용한다. 원본 업데이트 성공 후 현재 편집을 재조회하며 재조회 실패 시 이전 해시로 추가 저장하지 않는다.

#### 걷기 시트 보정과 저장 확인

[대기와 걷기 크기 맞추기](tools/sprite-sheet-editor/README.md#대기와-걷기-크기-맞추기)는 편집기에서 계산한다. `character-animation`의 `sheet-search`로 같은 인물의 대기 폴더를 찾고 `sheet-image`로 등록본을 읽는다. 보정안 반영은 편집 상태만 바꾼다. 저장은 기존 `sheet-update`로 프레임 좌표와 `bodyReference`를 함께 보낸다. 원장 비율이 있는 인물의 `gameBodyHeight`는 별도로 저장하지 않는다.

저장 직후 `에셋 등록·잠금 불일치`가 나오면 오류에 나온 시트 경로와 저장 요청 ID를 기록한다. `map-assets`의 `database-status` 응답에서 `tableLedger.pending_transactions`와 `last_error`를 확인한다. 대기 작업이 남아 있으면 발행을 기다리고 오류가 지속되면 에셋 워커 로그에서 원인을 확인한다. 전달 기록을 삭제하거나 잠금 해시를 직접 바꾸지 않는다.

발행이 끝나면 해당 캐릭터 원장의 선택 버전과 `sheet-image`의 기준 높이·앵커를 대조한다. 프런트엔드에서 `npm run prepare:sprite-assets`와 `node scripts/prepare-map-assets.mjs --sprites --check`를 실행한다. 검수 빌드가 중단됐다면 `npm run build:review`까지 확인한다.

#### 시트 편집과 내보내기

애니메이션 도구의 `sprite-sheet-editor`는 단일 PNG 시트를 균등한 행·열로 불러온 뒤 각 프레임의 원본 크롭 사각형과 크롭 내부 앵커를 편집한다. 크롭은 정수 픽셀, 앵커는 소수점 좌표를 보존한다. 캔버스에서 공통 앵커·고정 배율로 4·6·8·12·16·24·30fps 재생을 검수한다(시트 JSON의 FPS를 기본으로 사용하며, FPS가 없는 등록 에셋과 로컬 시트는 6fps). 출력 열 수를 지정하고 생성하면 투명 PNG 시트와 `coordinates.json`을 받는다. 프레임은 원본보다 크게 확장할 수 있으며 이미지 바깥은 투명 픽셀로 출력한다. 앵커가 프레임 범위를 벗어나면 거절한다. GUI는 불러온 셀 경계를 보존해 인접 셀의 픽셀이 확장 영역에 섞이지 않게 한다. 원본은 덮어쓰지 않으며 `.tmp/test/sprite-sheet-editor/<한국 시각>/<작업 ID>/`에 입력 사본·요청·이미지·좌표맵을 보관한다.

GUI와 CLI는 `character-animation sheet-export`를 공유한다. CLI는 `--payload-file`로 `image`(PNG base64), `frames`(각각 `x`, `y`, `width`, `height`, `anchorX`, `anchorY`), `columns`가 포함된 JSON을 전달한다. 선택 필드 `sourceFrames`는 프레임별 원본 셀 경계 `[x,y,width,height]` 목록이며, 생략하면 전체 이미지 경계를 사용한다. 원본 PNG는 최대 64MB·50,331,648픽셀, 프레임은 최대 128개다. 출력은 승인된 에셋에 자동 등록하지 않는다.

#### 전면 거리와 배치 기준 검수

**몬스터 전투 액션 재생 → 전면 거리 조정**에서 공격자와 피격자의 앵커부터 상대 쪽 준비 자세 경계까지의 거리가 자동으로 채워진다. 각 값을 px로 수정하면 노란 전면선과 공격 접근량이 달라진다. 화면에 표시되는 간격은 두 전면선 사이의 현재 거리다. 공격자와 피격자 입력 아래에서 각각 자동값으로 복원할 수 있다. 미리보기만 바뀌며 게임 설정과 DB에는 저장하지 않는다.

새 투명 PNG를 균등 분할하면 각 셀의 실루엣 하단 10%를 기준으로 앵커를 잡고 첫 프레임의 상단을 머리끝으로 제안한다. 빈 셀과 불투명 셀은 하단 중앙을 사용한다. 무기·장식·그림자가 포함되면 배치 앵커와 머리 기준을 직접 고친 후 동료 등록 높이를 검토한다.

#### 편집기에서 게임 시트 저장 및 반영 확인

1. 에셋 검색에서 캐릭터·동작·버전을 먼저 확인한다. 기존 에셋은 명중·피격 마커를 선택하거나 캔버스 편집을 반영한 후 **변경사항 저장**을 한 번 누른다. 모든 편집 영역의 저장 버튼은 현재 시트에 반영된 전체 변경을 함께 저장한다. 미반영 좌표와 머리끝 Y 입력은 먼저 적용하거나 취소한다. 원본 재조회에서 해시와 마커가 일치해야 저장 확인이 완료된다. 베이스라인과 최적화 교체는 별도로 검토한다. 새 시트는 로컬 PNG를 열고 검수한 뒤 **등록 검토 → 채택하기**를 사용한다. 동료는 이때 동작 바인딩도 함께 요청한다.
2. 저장 응답의 경로를 확인한다. 에셋 워커가 `.local/content-ledger/sprite-ready.json`을 받아 DB에 반영한다. 인도 기록이 남으면 워커 상태와 바인딩 충돌을 확인한다. 이 파일을 직접 삭제하거나 같은 요청을 반복하지 않는다.
3. DB에서 해당 버전과 좌표·바인딩을 대조하고 `/internal/v1/content/status`의 `tableLedger`에서 발행 대기 건수와 오류를 확인한다. 발행된 원장에 대상 변경이 포함됐는지 확인한 뒤 프런트엔드에서 `npm run prepare:sprite-assets`와 해당 동작의 소비 경로를 검증한다. 로컬 내보내기와 베이스라인 저장에는 이 DB 절차가 적용되지 않는다.

인간형 적과 몬스터는 플레이어와 반대인 왼쪽을 향한다. 야외 대기·걷기의 등록 방향은 플레이어가 오른쪽 사선(`down_right`), 적이 왼쪽 사선(`down_left`)이다. 인간형 적의 전투 준비·공격·피격은 왼쪽 정측면으로 맞춘다. 무기는 캐릭터 본인의 오른손으로 잡고 롱소드는 오른손을 가드 바로 아래에, 왼손을 손잡이 끝에 둔다. 동작별로 실제 그림을 확인한다. 오른쪽을 향한 적은 원본을 보존하고 등록용 시트에서만 셀별로 한 번 좌우 반전한다. 반전하면 왼손 주파지가 되는 전투 입력은 왼쪽 정측면·오른손 파지로 다시 제작한다. 반전 시 프레임 순서와 시간을 유지한다. 셀 내부 앵커 X는 `셀 너비 - 기존 X`로 변환하고 Y는 유지한다.

`direction`은 입력 PNG의 방향이다. `sheet-register`는 `down_right` 입력만 셀별 반전하여 `down_left`로 등록한다. 단독 오른쪽 전투 준비 시트의 방향을 수정할 때는 원본 프레임과 앵커를 유지한 `sheet-update`에 `faceEnemyLeft: true`를 추가한다. 다른 동작이 이미 연결된 경우에는 개별 시트만 반전하지 않는다.

#### 동료·몬스터의 테스트와 확정

GUI, CLI, MCP는 모두 `character-animation sheet-register`를 사용한다. CLI 호출은 `python3 tools/manager.py command character-animation sheet-register --payload-file 요청.json`이다.

| 요청 | 결과 |
|---|---|
| `"version":"test"` | 종류·개체·동작별 최대 회차 다음 번호로 저장한다. 처음은 `r1`이다. |
| `"version":"r2"` | 다음 회차가 정확히 2일 때만 저장한다. 중복·건너뛰기를 거절한다. |
| `"version":"main","candidateVersion":"r2"` | 선택한 테스트 때의 입력을 그대로 다시 제출한다. 출력 PNG·재생 정보·출처·검토 기준이 모두 일치해야 확정한다. |
| `"version":"main"` | 검수한 입력을 직접 확정한다. 재확정해도 같은 채택본 경로를 사용한다. |

테스트 응답은 `confirmed: false`와 회차, 로컬 PNG·좌표 파일 경로를 반환한다. 게임 바인딩과 등록부, 소비자 잠금은 바뀌지 않는다. 후보는 워크플로의 `.tmp/test/sprite-sheet-editor/<날짜시간>/<작업 ID>/rN/`에 있다. 에셋 저장소의 `.local/sprite-revisions/<animationId>/`에 회차별 해시 영수증을 보관한다. 임시 작업 폴더를 정리해도 영수증은 유지한다. 여러 작업자가 같은 에셋 저장소를 사용하는 경우 같은 잠금 아래에서 번호를 배정한다.

앵커 검수·걷기 패킹·대기 앵커·몬스터 피격 후보와 등록기는 동작 ID별로 같은 회차를 공유한다. `generated/`의 생성 기록은 등록용 해시 영수증과 구분한다. 생성된 이미지를 다시 등록 테스트하면 다음 번호를 배정하며, 등록에서 반환한 번호만 채택할 수 있다. 번호는 1부터 999999999까지이며 선행 0을 쓰지 않는다.

몬스터 피격 후보는 첫 조회 때 실행 폴더와 시트·좌표·참조 파일의 해시를 묶어 회차를 기록한다. 같은 입력은 같은 번호로 다시 열리며, 입력이 달라지면 새 번호를 받는다. 기존 피격 파일과 검수 이력은 변경하지 않는다. 편집기는 버전 누락 시 중단한다. 과거 숫자형 좌표를 다시 검수할 때는 [앵커 검수 절차](tools/asset-review.md)를 따른다.


확정 응답의 `confirmed: true`는 채택본 저장 요청이 접수됐다는 뜻이다. DB 발행 완료는 별도로 확인한다. 재확정 전 작업 폴더의 `before-register/`에 교체 전 파일과 등록 내역을 보관한다. 재확정 시 PNG·좌표맵 등록 항목과 애니메이션 JSON의 `version`은 모두 해당 채택본 버전이다. JSON의 `historyId`와 출처의 `sheetHistoryId`는 같은 작업 ID다. DB와 원장에서는 시트와 이미지의 불변 키로 각각 `<채택본>.edit-작업ID`, `<채택본>-edit-작업ID`를 사용한다. 이전 형식의 자료는 원래 버전으로 읽는다. 프런트엔드는 잠금 해시와 이력 ID를 대조한다. 기존 원본은 에셋 저장소의 `assets/versions/<SHA-256>.png`로 복구할 수 있고 애니메이션은 이전 원장 행에서 복원한다. 새 등록에 `v2` 이상을 사용하지 않는다.

몬스터는 `monster`(영문 소문자·숫자·하이픈), `action`(`idle`, `walk`, `ready`, `attack`, `hurt`), `version`, `source`, `payload`를 입력한다. 대기·걷기·전투 준비는 1~128프레임, 공격·피격은 8프레임이며 guard·captain·pursuer의 공격은 18프레임도 허용한다. 직접 재확정 전 `{"monsterPreview":"ash-fox","action":"attack"}`처럼 조회해 `metadataSha256` 값을 `expectedMetadataSha256`으로 제출한다. 새 대상은 null이다. 테스트 회차로 재확정할 때는 영수증으로도 이전 상태를 대조한다.

동료의 첫 대기 시트는 CLI의 `sheet-register`에서 `{"companionPreview":"동료ID","action":"idle"}`로 조회한다. 프로필이 없어 `requiresNewProfile: true`가 반환되면 기존 동료 등록 입력에 `newProfileName`(표시 이름)을 추가하고 `expectedBinding: null`로 등록한다. 에셋 워커가 동료 프로필과 스토리 대기를 함께 생성한다. 이미 프로필이 있거나 조회 이후 생성된 경우 최초 등록 요청을 거절한다.

동료는 편집기에서 대상·ID·동작·저장 방식·출처·신체 기준 높이를 입력한다. 등록 프레임 수를 지정하면 시트 앞쪽부터 해당 수만 등록하여 마지막 행의 빈 칸을 제외한다. 대기는 스토리 바인딩을 교체하고 걷기는 스토리 바인딩을 생성하거나 교체하며 공격은 전투 바인딩을 신규 생성하거나 교체한다. 검토한 바인딩이 원장 반영 전에 바뀌면 거절한다. 등록 후 에셋 원장 발행 상태와 프런트엔드 스프라이트 준비·검사를 확인한다. 기존 불변 이력과 원장·등록부 해시를 직접 편집하지 않는다.

CLI의 `character-animation sheet-register`와 MCP의 `execute_management_gateway_command`도 같은 계약을 사용한다. 먼저 `{"companionPreview":"mire","action":"attack"}`으로 바인딩을 조회하고, 등록 요청에 `companion`, `action`, `version`, `source`, `referenceBodyHeight`, 조회한 `expectedBinding`과 `sheet-export` 형식의 `payload`를 넣는다. 편집기에서 앵커와 신체 기준 높이 검수를 마친 경우에만 `alignmentReviewed: true`를 전달한다. 이 값이 없거나 false이면 서비스가 등록을 거절한다. 기존 동료의 첫 걷기 또는 공격은 조회 결과가 null이며 등록 시 expectedBinding에 null을 명시한다. MCP에서는 service를 `character-animation`, command를 `sheet-register`로 지정한다. 응답이 끊겼을 때는 재전송하기 전에 등록 결과와 원장 발행 상태를 확인한다.

편집기의 **에셋 저장소에서 찾기**에서 이름·관리 ID·경로를 검색해 등록 PNG를 원본 입력으로 가져올 수 있다. 검색 대상은 등록부의 캐릭터 애니메이션과 `assets/sprites/`이며 폐기 표시는 제외한다. 선택 시 SHA-256과 저장소 내부 경로를 검증한다. 등록 좌표맵이 있으면 원본 열·행·크롭·앵커를 자동 반영하며 기존 편집 교체에는 확인 단계가 적용된다. 직접 PNG에만 원본 열·행을 지정한다. 공용 명령은 `character-animation sheet-search` (`{"query":"rest"}`)와 `sheet-image` (`{"path":"등록 경로"}`)이며 CLI의 `--payload-file`을 지원한다.

**원본 업데이트**는 검색한 등록 PNG와 연결된 애니메이션 한 건을 갱신한다. `.animation.json`은 에셋 원장에서 버전을 찾는 논리 경로다. 등록 좌표맵의 프레임·앵커를 불러오며, 일반 편집은 변경사항 저장으로 접수한다. 이미지·좌표맵 해시가 달라지면 거절한다. 기존 프레임 ID·클립을 유지하므로 프레임 수 변경은 지원하지 않는다. 작업 기록의 `before/`에 변경 전 데이터를 보관하고 이미지·등록부·프런트엔드 잠금 목록을 갱신한다. 에셋 워커가 좌표와 출처를 DB에 반영한 뒤 원장을 발행한다. 좌표맵이 없거나 여러 개 등록된 경우 업데이트를 거절하며 다운로드만 사용할 수 있다. CLI `sheet-update` 입력은 `path`, `metadataSha256`, `payload`(sheet-export 입력), `confirm: true`다.

#### 지상 캐릭터의 배치 앵커 정렬

1. 시트의 프레임 수와 순서를 확인하고 기준 프레임에서 재생을 정지한다. 앵커 좌표는 **각 크롭의 왼쪽 위가 (0, 0)**이며 X는 오른쪽, Y는 아래쪽으로 증가한다.
2. 대기 동작은 **양발 사이의 가로 중심에 X**, **바닥에 닿은 발바닥의 아래 경계에 Y**를 둔다. 그림자와 흐릿한 배경 픽셀은 접지 측정에서 제외한다. 같은 캐릭터의 교체 시트는 기존 앵커를 먼저 대조한다. 머리 기준점은 표시 높이를 측정할 때 사용한다.
3. 모든 셀이 같은 크롭이고 발 위치도 일정하면 전체 범위에서 **공통 앵커 X/Y**를 숫자로 입력해 적용한다. 크롭 위치가 프레임마다 다르면 각 셀에서 같은 지면 기준점의 좌표를 지정한다. 전진·복귀가 포함된 동작에서는 기준 프레임의 지면 위치를 유지해 의도한 수평 이동이 재생에 남도록 한다.
4. **앵커 기준선**과 이전 프레임을 켜고 게임 재생 속도로 한 주기를 확인한다. 대기 중 발이 바닥에서 뜨거나 좌우로 튀는지, 마지막에서 첫 프레임으로 넘어갈 때 위치가 이어지는지 본다. **앵커 정렬 시트 내보내기**으로 PNG와 좌표맵을 함께 내보내고, 좌표맵의 유효 프레임 수와 공통 앵커를 확인한다.

**라이트아머 대기 예시** — 384×512px 셀, 4열×5행에서 앞의 19프레임을 6fps로 사용한다. 19장 모두 장화 밑창의 마지막 실체 픽셀이 셀 좌표 Y=481에 있어 아래 경계는 Y=482다. 양발 사이에 있는 기존 v1의 X=192를 유지해 모든 프레임에 **(192, 482)**를 적용했다. 마지막 투명 셀은 재생과 좌표맵에서 제외한다.

일반 시트 내보내기는 각 행에 크롭을 실제 너비대로 배치하고 좌표맵에 개별 앵커를 보존한다. **앵커 정렬 시트 내보내기**은 모든 프레임에 투명 여백을 더해 같은 크기의 셀과 동일한 앵커 좌표로 저장한다. 정렬 내보내기는 정수 픽셀 앵커만 허용하며, 이미지나 기존 원본을 덮어쓰지 않는다. CLI `sheet-export`에 `alignAnchors: true`를 전달하면 같은 결과를 얻는다. 게임의 CellActor와 앵커 검수는 프레임별 사각형을 사용한다. 몬스터 표시 배율은 첫 프레임 높이를 기준으로 하므로 첫 프레임 크롭 후에는 게임 표시 크기를 별도로 검수한다.

캔버스의 이미지 바깥은 회색으로 표시한다. 바닥 그림자는 이미지 위 검수 오버레이로만 표시하며 출력에는 포함하지 않는다. 숫자 여백은 양수로 크롭하고 음수로 투명 여백을 확장한다. 캔버스 직접 편집은 재생 정지 상태에서 사용한다. `크롭` 도구로 남길 영역을 드래그하고 `배치 앵커` 도구로 클릭·드래그한 뒤 **캔버스 편집 반영**을 누른다. 현재 프레임·선택 프레임 번호·전체에 적용할 수 있으며 선택 프레임에는 동일한 크롭 여백과 크롭 내부 앵커를 복사한다. 범위를 벗어나는 대상이 있으면 전체 적용을 거절한다. ‘미반영 변경 취소’로 초안을 버리고 ‘직전 반영 되돌리기’로 반영한 편집을 최대 30회 되돌린다. 다른 시트 로드 또는 고급 좌표 수정 시 캔버스 실행 취소 이력은 초기화한다. 좌표 표와 숫자 일괄 적용은 고급 설정에 접어두었다.

### Kimodo 키프레임 배치

기존 `relaxed-standing-v1` 자세는 등록된 `편안한 서기 · 어깨너비 · v1` 키프레임으로 제공한다. GUI에서 선택 후 `선택 자세를 시작·종료에 배치`를 사용할 수 있다. 이전 `endpoint_pose_id` 입력은 동일한 두 키프레임으로 변환하며 기존 이력과 재개 기록은 유지한다. 신규 CLI 요청은 `keyframes` 배열을 사용한다.

Kimodo `keyframe-save --payload-file`은 `job_id`, `attempt_id`, `frame`, `tag` 필드를 받는다. `frame`은 원본 SOMA 30fps 기준 1부터 시작한다. 선택한 프레임·관절 미리보기·골격을 `.tmp/manager-current/kimodo-keyframes/<ID>/`에 원본 이력과 별도로 저장하며 `keyframe-list`, `keyframe-preview <ID>`로 조회한다. 이력의 수평 이동 제거가 켜진 경우 화면과 같은 보정 모션 프레임을 저장하고 출처 파일을 기록한다. GUI는 이력의 관절 프레임을 공용 브라우저 재생기로 조회·선택하고 같은 게이트웨이 명령으로 저장한다.

`keyframe-replace --payload-file`은 `old_id`와 `new_id`를 받아 두 사본을 검증한 뒤 이전 항목을 `.replaced/`에 보존하고 선택 목록에서 제외한다. 새 항목과 기존 생성 작업별 입력 사본은 유지한다. GUI에서도 두 항목을 선택하고 인라인 확인·취소를 거쳐 같은 명령을 실행한다. 이전 ID로 새 작업을 접수할 수 없으므로 새 ID를 선택해야 한다.

`keyframe-retire --payload-file`은 `{"ids":["<키프레임 ID>"]}`를 받아 사용자 항목을 최대 20개까지 검사한 뒤 `.retired/`에 보존하고 선택 목록에서 제외한다. 제작 기준 예제와 기존 생성 작업의 입력 사본은 유지한다. GUI는 목록 새로고침과 항목 선택 후 인라인 확인·취소를 제공한다.

`kimodo generate --payload-file`에 `keyframes: [{"id":"<저장 ID>","frame":1},{"id":"<저장 ID>","frame":90}]`를 넣으면 원본 자세 사본을 작업 폴더에 보존하고 지정한 1부터 시작하는 출력 프레임에 전신 제약을 적용한다. 첫 키프레임의 평활 루트 XZ를 원점으로 하며 나머지 키프레임의 원본 좌표 차이를 유지하므로, 서로 다른 원본의 좌표계가 일치하는지 확인해야 한다. 공식 후처리가 필요하고 수평 이동 제거와 동시 사용은 거절하며 순차 프롬프트 구간과 함께 사용할 수 있다. `keyframe-constraints.json`과 `keyframe-measurement.json`에 제약 및 각 77관절 오차를 기록한다. GUI와 CLI는 같은 입력·출처·결과를 사용한다. 신규 포즈 출력과 원본 관절 미리보기는 30fps이며 이전 16fps 이력의 프레임 번호는 다르다.

### 등록 애니메이션 좌표 저장

새 `character-animation anchor-save`는 확정본 `main`·`v1`과 생성기가 발급한 `rN` 검수본만 받는다. 등록 원본에 적용하거나 등록 좌표맵 경로를 지정할 때는 등록된 채택본 버전만 허용한다. 일반 이력 저장은 등록 원본을 변경하지 않는다. 확정 이력은 등록 좌표맵의 `metadataPath`와 `metadataSha256`을 `document.source`에 넣거나, 시트 편집기처럼 `document`와 함께 `sheet` 객체에 `source`(assets 또는 baseline), `path`, `metadataSha256`을 보낸다. 서버가 원본을 다시 읽어 동작 ID·버전·이미지 해시·셀을 대조한다. 미등록 단독 v1 페이지는 좌표 내보내기를 사용한다.

테스트본은 서버에서 동작 ID와 회차, 방향별 시트 이름·SHA-256, 프레임 순서·ID·방향·이미지·셀 영역을 생성 기록과 대조한다. 산출물 유형과 좌표 모드도 같아야 하며 실제 검수 PNG를 다시 읽어 해시를 확인한다. 같은 후보의 접점과 앵커는 같은 회차 아래 별도 이력 ID로 여러 번 저장할 수 있다. 회차를 바꾸거나 시트·셀을 교체했다면 검수 페이지를 새로 생성한다. 이전 형식은 이력 조회·불러오기로 확인하고, 새 저장이 필요하면 해당 생성기의 좌표 가져오기 기능으로 검증한 후 새 회차를 발급한다. 기존 기록은 그대로 둔다.

등록 애니메이션의 `에셋에 바로 적용`은 공용 `character-animation anchor-save`에 `apply_registered: true`와 기존 `document`를 전달한다. 서비스는 애니메이션 버전·시트 해시·프레임 ID·영역을 대조하고 최종 앵커만 원본에 반영한다. 원본 버전·에셋 등록부 SHA-256·프론트엔드 잠금 해시를 함께 갱신하며 변경 전 파일은 내부 적용 트랜잭션의 `before/`에 보존한다. 오래된 버전이나 변경된 시트는 저장을 거절한다. 성공 응답의 `assetUpdate`는 새 버전·경로·해시다. 검수 재게시 실패는 `publicationError`로 별도 표시하며 원본 반영 성공과 구분한다. 등록되지 않은 제작 검수의 기존 이력 전용 저장은 유지한다. CLI도 동일 payload와 게이트웨이를 사용한다.

등록 검수 화면은 스프라이트·동작 선택 → 재생·프레임 확인 → 좌표 편집·에셋 적용 순서다. 생성 이력 관리 UI는 제거했다. `에셋에 바로 적용`은 중간 좌표 산출물·생성 이력을 만들지 않고 등록 원본을 갱신한다. 변경 전 파일은 내부 장애 복구용 `animation-anchor-transactions`에만 보관하며 사용자 이력 목록으로 제공하지 않는다. 이전 이력 파일의 삭제나 자동 복원은 수행하지 않는다.

### 자동 크롭 검출과 사용자 검수

스프라이트 시트 편집기는 `시트 불러오기 → 자동 크롭 범위 찾기 → 크롭라인 검수·수정 → 이미지와 좌표맵 생성` 순서로 사용한다. 업로드만으로 자동 크롭 버튼을 활성화하지 않으며, 불러온 이미지 사본을 기준으로 검출한다. `자동 크롭 범위 찾기`는 원본 PNG에서 흰색·투명 배경과 전체 폭의 검은 구분선을 제외하고 행·열별 캐릭터 영역을 찾는다. 기본 상하좌우 여백은 30px(0~500)이다. 원본 열·행 입력은 사용하지 않는다. 12px 이상 분리된 빈 구간을 기준으로 검출하므로 서로 붙은 캐릭터·분리된 소품·복잡한 배경은 지원을 보장하지 않는다. 행별 검출 수 불일치·작은 독립 영역은 오류로 안내한다. 등록 원본과 후보의 프레임 수가 다르면 적용 전에 두 개수를 표시한다. 이 후보로 새 시트를 내보낼 수 있으며 원본 갱신에는 기존 프레임 수가 필요하다.

GUI·CLI는 `character-animation sheet-auto`의 `{image: PNG base64, padding: 30}`를 공유한다. 응답은 `frames`, `sourceFrames`, `columns`, `rows`, `padding`이다. 검출은 결과 파일이나 에셋을 쓰지 않는다. GUI에서 빨간 크롭 후보를 확인하고 `검출한 프레임으로 교체`를 누르면 현재 편집을 교체한다. `후보 닫기`는 기존 편집을 보존하며 입력 변경 시 재검출을 요구한다. 이후 프레임별 캔버스에서 크롭·앵커를 검수·수정하고 `시트와 좌표맵 내보내기`로 출력한다. 원본 밖 여백은 기존 내보내기와 동일하게 투명이며, 검수 오버레이는 출력하지 않는다. 캐릭터 확대·축소 및 승인 에셋 자동 교체는 하지 않는다.

스프라이트 편집기의 [검색 원본 9개 분류](management-ui.md#스프라이트-시트-편집기-검색)는 저장 위치와 용도에 따라 나눈다. `sheet-search`·`sheet-image` 입력에 `source: assets|baseline`을 선택할 수 있으며 생략하면 기존 에셋 검색이다. 베이스라인은 `baseline/` 아래 YAML 레이아웃이 있는 PNG 시트만 조회하며 좌표맵이 있으면 해시를 확인하여 불러온다. 공백으로 구분한 검색어는 모두 일치해야 하며, 빈 검색어는 현재 분류 전체, Enter는 검색 실행이다. 베이스라인도 원본 업데이트의 인라인 확인·취소를 거쳐 저장한다. CLI `sheet-update`에 `source: baseline`과 `path`, `metadataSha256`, `payload`, `confirm: true`를 전달한다. 이미지·좌표맵·YAML의 크기·레이아웃·해시를 함께 갱신하며 프레임 ID·동작 구분·프레임 수를 유지한다. 불러온 뒤 이미지나 YAML·좌표맵이 바뀌면 저장을 거절한다. 변경 전 파일은 작업 기록의 `before/`에 보관하며 직접 첨부 PNG는 다운로드만 지원한다.

스프라이트 편집 화면은 상단 원본 검색, 본문 편집 설정·캔버스, 하단 저장 순서다. 등록 시트는 `상세 보기`로 좌표·행열을 읽고 검색 영역을 접는다. 검색 조건과 편집 원본을 독립적으로 유지한다. 다른 시트를 열 때만 변경 여부를 확인하고 취소하면 현재 편집 원본과 저장 대상을 유지한다. 직접 PNG는 별도 접기 영역에서 행·열을 지정한다. 현재 편집 원본은 검색 영역 밖에 표시하며 재생·정지는 브라우저에서 처리한다.

펀콘트롤 화면은 입력 준비 → 동작·생성 설정 → 실행 조건 확인 → 현재 작업·결과 순서다. 걷기 예제는 인라인 교체 확인 후 입력만 바꾸며 취소 시 보존한다. 모드별 포즈 입력·안내를 전환하고, 시작 이미지 종료 재사용 시 별도 종료 첨부는 보관하되 요청에서 제외한다. 프레임 빠른 선택과 직접 입력은 동기화하며 출력 시간은 고정 16fps로 계산한다. 기본 스텝·시드는 유지하고 Flow shift·CFG·전문가 전환은 고급 설정에서 편집한다.

RGB 영상 직접 입력 실험은 폐기했습니다. 신규 생성·기존 RGB 작업 재개·입력값 복원은 거절하며, 기존 결과와 실행 기록 조회는 유지합니다. 포즈 영상 또는 참조 이미지 전용 모드를 사용하세요.

## 단일 이미지 DWPose 추출

서비스 `dwpose`, 화면 `/management/frame/dwpose-generator/`는 832×480 PNG 한 장을 공용 GPU 대기열에서 처리한다. Kimodo에서 사용하는 고정 VideoX-Fun DWPose 가중치와 공용 ROCm 환경을 재사용하며 ONNX Runtime MIGraphX로 AMD GPU에서 추론한다. 원본 이미지에 축소·비율 보정은 적용하지 않는다. 몸 18점은 눈·코·귀를 포함하며 손·얼굴 상세 렌더링은 기본 비활성이다.

` .venv/bin/python tools/manager.py command dwpose generate --detach --payload-file request.json`으로 접수한다. JSON 계약은 `action: "generate"`, `images: ["PNG base64"]`, 선택 bool `pose_include_hands`, `pose_include_face`이다. `status <ID>`, `logs <ID>`, `history`, `resume`, `prioritize`, `cancel`, `history-delete`, `history-reset`은 공용 명령을 따른다. 입력·결과·로그는 `.tmp/test/dwpose/<ID>/`에 보존한다.

MIGraphX의 다중 출력 순서와 ONNX Runtime의 출력 이름이 엇갈리는 경우를 방지하기 위해 DWPose 실행 시 SimCC x·y를 ONNX 그래프 안에서 한 출력으로 결합하고 추론 직후 576·768 축으로 분리한다. 원본 모델과 해시는 유지하며, 변환된 임시 그래프는 세션 초기화 후 삭제한다. 별도 그래프이므로 기존 Kimodo MIGraphX 빌드 캐시를 사용하지 않아 매 실행에 추가 컴파일 시간이 걸릴 수 있다. 2026-11-15 단일 캐릭터 입력 검증에서는 ONNX 출력 크기 경고 없이 18개 몸 좌표가 이전과 일치했으며 신뢰도 최대 차이는 약 0.0000006이었다. MIGraphX 컴파일의 별도 출력 버퍼 경고는 남아 있다.

결과 ZIP에는 `output-000.png`와 `keypoints.yaml`이 들어간다. YAML의 `body_keypoints`는 원본 832×480 픽셀 좌표이며 `poses`는 검출 입력 크기의 원시 좌표다. 검출 실패 점은 null로 보존한다. 원본·출력 SHA-256, 모델 리비전과 검출 신뢰도를 기록한다. 공용 결과 계약용 단일 프레임 MP4도 보존한다. 완료 결과를 베이스라인에 등록하는 것은 별도 검수·복사 작업이다. 새 GPU 작업 서비스는 공용 실행기의 대기·진행·ETA·VRAM 관측 기록을 사용한다.

### 결계탑 공용 앵커·크기 편집

건물 에셋 관리 목록의 `ward-tower-v1`은 야외필드 공용 결계탑이다. 사용 맵의 1×1 타일 중심을 기준으로 미리보기하며, 일반 건물과 같은 `building-save` 명령으로 이미지 비율 앵커와 가로·세로 픽셀 보정을 저장한다. 공용 결계탑의 신규 등록·삭제는 지원하지 않는다. 안전 반경·통행 판정은 이 편집의 대상이 아니다.

앵커는 소수점 7자리까지 보존한다. 기존 표시의 기본 앵커는 `(0.5, 0.8203125)`, 크기 보정은 `(0, 0)`이다. 결계탑 크기 보정은 각 축 -138px 이상이며 최종 크기가 양수여야 한다. 저장은 에셋 API의 세대·이전 값 조건부 갱신을 사용하고, 원장 동기화는 기존 `database-sync`를 사용한다.

로컬 게임은 에셋 API의 버전 경로 `GET /internal/v1/content/buildings/ward-tower-v1/properties`를 통해 공용값을 읽는다. 게임에서 다음 맵 응답을 받을 때 반영되므로 이미 열린 화면은 다시 입장하거나 새로고침하여 확인한다. 공용 렌더러 1.0.256부터 이 필드를 지원한다.

### 건물 그림자 형태·배치

건물 에셋 관리에서 **원형 / 사각형**을 선택하고 열·행 방향 위치(-4~4타일), 열·행 크기(점유 크기 대비 0.1~4배)를 편집한다. 미리보기는 입력 즉시 갱신하며 `선택 건물 표시·그림자 저장`으로 앵커·이미지 크기와 함께 DB에 반영한다. 원형은 바닥 원판을 등각 투영하므로 화면에서는 타원으로 보이고 사각형은 타일 축을 따른다. 그림자는 이미지 앵커가 아니라 점유 영역 중심을 기준으로 한다.

GUI와 `map-assets building-save`는 `shadowShape`(`circle`/`rectangle`), `shadowOffsetColumn`, `shadowOffsetRow`, `shadowScaleX`, `shadowScaleY` 다섯 필드를 함께 전달한다. 세대와 기존 값 검증을 유지한다. 이전 클라이언트가 그림자 필드를 생략하면 저장된 그림자 값은 보존한다. 그림자 정보가 없는 기존 건물은 저장 전까지 추가 그림자를 만들지 않는다. 공용 렌더러 1.0.257부터 두 형태를 지원하며 건물·결계탑의 이동 판정은 변경하지 않는다.

## 모델 Samba 백업

모델 관리 화면의 백업 영역은 `.local/hermes/model-backup.json`에 등록된 모델 원본과 Samba 마운트를 이용한다. 설정 파일은 Git에서 제외하며 `source_path`, `local_mount_path`, `samba_uri`를 지정한다. 파일 작업은 `local_mount_path`에서 수행하며, Samba 주소가 있으면 실제 CIFS 또는 GVFS 마운트의 서버·공유·하위 경로가 설정과 일치하는지 확인한다. 연결이 해제된 로컬 마운트 디렉터리는 백업 대상으로 사용하지 않는다.

`model-downloads backup-models`는 로컬과 백업에만 남은 최상위 모델 및 등록된 개별 설치본을 조회한다. 로컬이 없는 모델의 메타정보는 완료된 스냅샷 또는 기존 백업의 매니페스트에서 읽고 출처를 표시한다. 원본이 없으면 원본 비교와 새 백업은 실행하지 않는다. `backup-metadata`, `backup-compare`, `backup-sync`, `backup-verify`, `backup-verify-status`는 `--payload-file`로 JSON을 받는다. 예를 들어 `{"model":"huggingface","target":"latest_snapshot"}`을 UTF-8 JSON 파일로 저장하고 `python3 tools/manager.py command model-downloads backup-compare --payload-file 경로`를 실행한다. 비교 대상 `target`은 `canonical`(선택 경로의 기존 공유 디렉터리), `latest_snapshot` 또는 이관된 개별 설치본의 `legacy`(이관 전 공유 디렉터리)다. 메타정보·백업 접수에는 `model`만 전달하고 상태 조회에는 `{"job_id":"작업 ID"}`를 전달한다. `backup-verify-history`는 최근 작업을 조회한다.

비교는 크기와 수정 시각을 사용하며 내용 검증이 아니다. 비동기 `backup-verify`는 원본과 선택한 백업을 SHA-256으로 대조한다. `backup-verify`의 `target`에 `snapshot_manifest`를 지정하면 로컬 원본이 없어도 스냅샷의 현재 파일을 백업 당시 기록한 해시와 비교한다. 이 결과는 공급처의 원본 인증과 구분한다. 작업 완료 후에도 개별 파일의 누락·불일치와 조회 오류를 확인해야 한다. 기존 매니페스트에 기록된 해시는 선언값이며 실제 검증 결과와 구분한다.

`backup-sync`는 최신 스냅샷과 원본의 SHA-256, 스냅샷 매니페스트의 파일 목록·해시와 원본 수정 시각, 모델 메타정보가 모두 일치하면 기존 스냅샷을 재사용한다. 변경된 경우 선택 모델 전체를 `.model-backup-snapshots/모델/작업ID`의 새 스냅샷으로 복사하고 각 복사본을 다시 읽어 SHA-256을 확인한다. 스냅샷 매니페스트에는 파일별 관측 해시와 작업 시작 시 조회한 모델 출처·리비전 선언값을 구분해 기록한다. 기존 공유 파일을 덮어쓰지 않으며 새 스냅샷에는 모델 용량만큼 추가 공간이 필요하다. 실행 중 원본 파일 목록이나 상태가 달라지거나 오류가 발생하면 완료로 게시하지 않고 `.pending-작업ID`를 남긴다. 중단된 작업을 다시 접수하면 검사를 새로 수행한다. 삭제 전에는 최신 결과와 복원 가능성을 별도로 확인한다.

모델 관리의 `MiniMax Qwen3VL INT8 · Samba 복원`은 공유 인코더가 없으면 설정된 Samba 스냅샷에서 코드 고정 크기·SHA-256으로 복원한다. 파일이 있으면 덮어쓰지 않고 SHA-256을 검증하며 불일치나 경로 충돌은 실패한다. 일치하는 백업이 없으면 실패하며 공급처 다운로드로 자동 전환하지 않는다. 상태 조회는 대용량 파일을 읽지 않고 과거 검증 기록과 현재 파일 식별 정보를 비교하므로 이후 내용의 무결성을 보증하지 않는다. 파일이 없을 때는 `Samba 백업에서 복원`, 검증 기록이 없을 때는 `인코더 SHA-256 검증`을 선택한다. CLI는 `python3 tools/manager.py command minimax-h3-int8-encoder model-status`와 `python3 tools/manager.py command minimax-h3-int8-encoder prepare`를 사용한다. 인코더 외 모델과 실행 환경은 별도다.

이관된 설치본은 `catalog-trellis-dinov2`, `catalog-trellis-image-large`, `catalog-hermes-coding`, `catalog-writer-agent`, `catalog-translation-model`, `catalog-heartmula`, `catalog-dasheng-audiogen`으로 개별 선택할 수 있다. 상위 `models`를 백업하면 이 설치본들도 포함되므로 상위와 개별 대상을 모두 백업하면 내용이 별도 스냅샷에 중복 저장된다. `.local/model-catalog/retained`의 보존 원본은 모델 백업 루트 밖에 있다. 모델 루트 내부 심볼릭 링크는 대상 파일을 따라 복사하므로 링크 구조는 복원되지 않는다. 폴더 정리가 끝난 뒤 사용자가 백업을 시작하며, 완료 상태와 파일별 검증·복원 결과를 확인하기 전에는 보존 원본을 제거하지 않는다.

MiniMax가 참조하는 Hugging Face 캐시는 프로젝트의 `.cache/huggingface`에 있으며 Git과 `.model` 백업 대상에서 제외된다. 이전 Samba의 `huggingface` 디렉터리나 과거 스냅샷은 별도로 보존된다. 캐시 전체의 백업·복원과 심볼릭 링크 보존은 모델 스냅샷의 보장 범위가 아니다.

모델 관리의 **MiniMax H3 이미지 · 파일 상태**는 설치된 파일과 생성 준비 상태를 조회한다. CLI에서는 `python3 tools/manager.py model status minimax-h3-image`로 같은 상태를 확인할 수 있다. 이 항목은 관리 화면의 다운로드 및 다운로드 기록을 지원하지 않는다. 파일 크기 확인은 GPU 추론이나 종료 후 메모리 반환 검증을 뜻하지 않는다.

고정 SHA-256으로 검증할 수 있는 HTTP 및 지원 Hugging Face 다운로드는 등록된 백업과 완료된 스냅샷을 먼저 확인한다. 공급처 해시가 없는 파일이나 백업을 검증하지 못한 경우 기존 다운로드 경로를 사용한다. Kimodo는 고정 SHA-256이 등록된 가중치를 네트워크 요청 전에 백업에서 확인한다.

## Qwen 모델 다운로드

모델 관리의 **Qwen3.8 27B IQ4_XS**는 공개 GGUF 파일을 고정 리비전과 SHA-256으로 검증한다. 모델명 기준 경로는 `.model/qwen3.8-27b-iq4-xs/`이며 기존 `.model/hermes-coding/`, `.model/models/hermes-coding/`, `.model/hermes-agent/` 설치도 인식한다. Hermes와 작가 AI가 이 모델을 여러 업무에 함께 사용한다. GUI와 CLI는 기존 `hermes-model` 서비스의 `model-status`와 `prepare`를 공유한다. 상태 조회는 다운로드 당시 검증 기록과 현재 파일의 크기·수정 시각을 비교하며 매 조회마다 파일을 다시 해시하지 않는다. 실제 추론 작업자는 `verify_hermes_model_integrity`로 실행 직전 파일 해시를 다시 확인한다. 파일 준비는 Hermes 설치나 GPU 추론 검증을 뜻하지 않는다. 실패 시 `.local/model-preparation/hermes-model/worker.log`를 확인하고 다시 시도한다. 가중치는 Git에 등록하지 않는다.

## Hermes Desktop과 ws_slime 공유 대화

> [운영 결정](tools/hermes-official-install-transition.md)에 따라 8770 웹 GUI에서 Hermes Desktop의 `ws_slime` 공유 대화만 운영한다. 기존 SLIME 대화의 생성과 이어쓰기는 종료했다.

[8770 공유 대화](http://127.0.0.1:8770/management/frame/hermes-agent/?project=ws_slime)는 공식 프로젝트의 텍스트 대화를 사용한다. [연결과 원복 방법](tools/hermes-official-install-transition.md#ws_slime-공유-대화)을 참조한다.

- 하단 **메뉴 → 도구 탐색**에서 도구 이름을 초안에 넣거나 생성기와 이력 화면을 연다. **메뉴 → OpenAI API 그랜트 크레딧 조회**는 [공식 Credit grants](https://platform.openai.com/settings/organization/billing/credit-grants)를 새 탭에서 연다. 로그인한 조직을 확인한다.
- 하단 **GPU**는 사용률과 프로세스를, **작업 일정**은 공용 대기열과 예약을 보여 준다. 원 서비스를 확인할 수 있는 지원 생성기의 **작업 관리**에서 로그와 상태를 조회하고 우선 실행·중지를 검토한다. 변경은 확인을 거쳐 적용한다. 대화별 작업으로 한정되지 않으므로 서비스와 작업 ID를 확인한다.
- 초안은 탭 안에서 공유 대화 ID별로 유지한다. Enter로 보내고 Shift+Enter로 줄을 바꾼다. 메시지는 원문을 복사할 수 있으며 허용된 로컬 결과 링크는 미리보기를 제공한다. 하단 **메뉴 → 대화 모델**에서 로컬 Qwen과 OpenAI GPT-6.2 Sol을 선택한다. 기존 대화의 모델 변경은 Desktop과 공유된다. 도구 승인은 Desktop에서 처리한다. OpenAI로 기존 대화 내용을 보내지 않으려면 반드시 새 대화를 사용한다.

통합 CLI는 `python3 tools/manager.py command hermes-agent hermes-project-chat --payload-file 요청.json`을 사용한다. 목록은 `{"action":"list"}`, 조회는 `{"action":"view","session_id":"목록의 ID"}`로 요청한다. 전송은 `action`을 `send`로 지정하고 `text`와 소문자 16진수 32자리의 고유 `request_id`를 보낸다. 기존 대화는 `session_id`를 포함하고 새 대화만 생략한다. 응답은 접수된 대화 ID다. 기본 모델은 `qwen3.8-27b-local`이다. 기존 대화의 모델을 변경하려면 `action=model`에 `session_id`, 새 `request_id`, `model`, 조회한 `revision`과 `generation`을 전달한다. 공식 확인 요청이 돌아오면 내용을 검토한 후에만 새 요청 ID와 `confirm`을 넣어 다시 요청한다. OpenAI 변경·전송에는 `model=gpt-6.2-sol`과 `allow_openai=true`가 필요하다. 연결 오류 시 재전송 전에 해당 대화의 상태를 확인한다.

### Hermes 작업 검토와 접수 복구

공유 대화에서 도구를 찾은 뒤 해당 서비스가 지원하는 작업과 확인 방법을 확인한다. Desktop의 도구 승인, 관리 화면의 작업 접수, 생성 결과의 품질 승인은 별개다. 이전 SLIME 세션의 제안 카드와 접수 기록은 해당 세션의 기능 범위에서만 해석한다.

1. **검토** — 대상 서비스와 작업, 입력값, 첨부 파일, 변경할 원본과 GPU 사용 여부를 확인한다. 잘린 제안이나 누락된 입력으로 실행을 추정하지 않는다. 대상·첨부·원본 버전이 달라지면 다시 검토한다.
2. **접수** — 지원되는 화면이나 명령에서 변경을 확인한다. 접수 ID와 실제 서비스 작업 ID를 구분해 기록한다. 화면에서 확인한 값은 MCP 호출의 권한이나 서비스 검증을 대신할 수 없다.
3. **응답 유실** — 같은 접수 ID로 원 서비스의 기록을 먼저 조회한다. 대상과 입력이 일치하면 해당 작업을 추적한다. 확인할 수 없으면 새 ID로 재접수하지 않는다. 예를 들어 [맵 변경 접수 조회](../workflow/domains/map_assets/database_client.py)의 `matched`는 DB 접수 일치만 뜻한다. 파일과 소비자 잠금 반영은 별도로 확인한다. `mismatch`와 `not_found`도 재저장 근거가 되지 않는다.
4. **결과 확인** — [작업 이력과 GPU 대기열](../generators/hermes_agent/README.md#작업-이력과-gpu-대기열)에서 원 서비스와 작업 ID를 대조한다. 취소 요청 후에는 실제 종료를 확인한다. 작업 재개 시에는 기존 실행 종료와 저장된 입력·모델·첨부의 호환성을 다시 확인한다.

## Hermes 격리 코딩 작업과 MCP

공용 게이트웨이의 `hermes-agent`는 `hermes-submit`, `hermes-detail`, `hermes-history`, `hermes-diff`, `hermes-cancel` 명령을 제공한다. GUI와 MCP가 같은 작업 ID와 기록을 사용하며, 고정된 요청 식별자로 중복 접수를 막는다. 공용 GPU 대기열에서 서로 다른 세션의 Hermes 작업은 메모리 여유가 있으면 최대 두 개까지 병렬 실행하고 같은 세션은 순차 실행한다. 다른 GPU 작업은 메모리 예약과 동시 실행 한도를 충족하면 함께 실행하며 원본 작업 트리에는 자동 적용하지 않는다. 실행환경 준비, 결과·부분 diff, Codex 설정과 현재 검증 범위는 [Hermes 실행 안내](../generators/hermes_agent/README.md)를 따른다.

`hermes-tool-result`는 `session_id`, 작업 `id`, `call_id`를 받아 해당 대화의 도구 결과 원문을 조회한다. 결과가 없거나 중복되거나 원문이 1 MiB를 초과하면 오류를 반환하며, GUI는 오른쪽 패널에 원문을 표시한다. 통합 CLI에서는 같은 필드를 JSON payload로 전달한다.

모델 관리의 **AnimationGPT · 모델 파일**은 제3자 FP16 변환본과 토크나이저·통계, FLAN-T5 Base, 제작자 방식 가중치를 각각 고정 SHA-256으로 확인한다. GUI와 CLI `tools/manager.py model status animationgpt`, `tools/manager.py model prepare animationgpt`는 같은 게이트웨이를 사용한다. 파일이 없으면 설정된 Samba 백업을 먼저 확인한다. FP16·FLAN-T5는 백업이 없을 때 공급처에서 다운로드하며, 제작자 가중치는 검증된 백업이 없으면 준비에 실패한다. 기존 파일의 해시 불일치 시 덮어쓰지 않는다. Python 실행 환경과 무기 출력은 별도다. 준비 실패 로그는 `.local/model-preparation/animationgpt/worker.log`에 남는다.

AnimationGPT 모델 관리는 전체 학습 데이터셋 대신 FP16 가중치, FLAN-T5 설정·토크나이저, MotionGPT 웹 UI의 정규화 통계 파일만 고정 해시로 받는다. 공식 데모는 데이터셋을 읽고 원본 체크포인트 및 별도 FLAN-T5 가중치를 기대한다. 파일만으로 실행하려면 별도 어댑터가 필요하며, 파일 준비가 정상 모션 생성이나 무기 포함 출력을 보장하지 않는다.

### 헤르메스 MiniMax 우선 선택

`./scripts/workflow.sh gateway --minimax` 또는 `./scripts/workflow.sh start --minimax`는 헤르메스가 지원되는 요청에서 MiniMax를 우선 제안하도록 지시합니다. 사용자가 생성기를 지정하면 그 지시가 우선합니다. 첫 이미지 기반 영상과 512×512 또는 1024×1024 일반 텍스트 이미지는 MiniMax를 우선 선택합니다. 다른 크기나 참조·특수 이미지 프로필은 기존 생성기를 사용합니다. 옵션 없이도 MiniMax 생성기를 직접 사용할 수 있습니다. 헤르메스 작업 접수 시 정책을 기록하며 서버가 선택을 검증합니다. 생성기 지정 여부를 확인할 수 없으면 다시 확인해야 합니다. GUI에서 게이트웨이 상태 조회가 실패하면 우선 정책을 확인할 수 없습니다. 모델 준비 및 생성 접수는 별도로 확인합니다.

### MiniMax 대화 연결 보고

헤르메스가 지원되는 이미지 또는 첫 프레임 영상 제안을 마치면 대화에 연결된 접수폼을 준비한다. 대화의 **접수폼 열기** 또는 우측 **도구 탐색 → MiniMax 접수폼**에서 입력을 확인하고 수정·저장할 수 있다. 수정한 값은 저장한 뒤 헤르메스에게 폼을 대기열에 접수하도록 지시한다. 첫 프레임 영상은 접수 전에 참조 이미지를 첨부해야 한다. 기존 접수 여부가 불확실하면 상태를 확인하며 자동으로 다시 접수하지 않는다. Ref2VA 영상 편집은 이 접수폼 경로에 포함되지 않는다. Ref2VA 관리 API의 `images`는 선택 PNG 참조 0~9장을 받으며 `edit_video` 영상과 함께 전달한다. 각 PNG는 3,000,000바이트 이내의 불투명 RGB/RGBA여야 한다. 전용 화면에서 참조 이미지를 선택하고 저장된 입력을 복원할 수 있다. 832×480·24fps·124프레임 영상과 Turbo 8스텝 제한은 유지하며 혼합 참조의 실제 GPU 품질·메모리 사용은 미검증이다.

헤르메스 제안을 확인해 접수한 MiniMax 이미지·영상만 원 대화에 자동 분석 보고한다. `hermes-agent hermes-minimax-submit --payload-file`은 session_id·proposal_job_id·request_id·service·request를 받으며, request_id는 대화·제안·서비스로부터 고정한다. `hermes-minimax-report-status --payload-file`은 같은 식별자와 service로 접수·보고 상태를 조회한다. 접수 결과가 불확실하면 생성 이력과 접수 상태를 먼저 확인한다. 시각 관찰 실패와 생성 실패는 구분하며 영상은 최종 MP4를 디코딩한 시작·중간·끝 표본을 관찰하며 전체 동작과 오디오 내용을 검증하지 않는다.

보고서가 실패했거나 시각 관찰 불가로 완료된 경우 상태 응답의 `retry_available`과 `retry_revision`을 확인한 뒤 `hermes-minimax-report-retry --payload-file`에 기존 대화·제안·접수·서비스와 `expected_revision`을 전달해 재분석할 수 있다. 리비전이 변경되거나 생성 결과가 완료되지 않았으면 거절한다. 재분석은 GPU 생성 작업을 재접수하지 않는다.

MiniMax 대화 접수 ID는 `flux_`에 `sha256(json.dumps([session_id, proposal_job_id, service], separators=(",", ":")).encode())`의 16진 값을 이어 붙인 값이다. 세 식별자는 ASCII이며 GUI와 CLI가 같은 접수 ID를 사용한다.

## 인터넷 없이 Samba 스냅샷 복원

완료 스냅샷으로 저장한 모델은 인터넷 공급처 조회 없이 복원할 수 있다. 먼저 모델 관리에서 백업 대상 이름을 확인하고 Samba 공유를 마운트한 뒤 프로젝트 루트에서 완료 스냅샷 목록을 확인한다.

```bash
.venv/bin/python -m workflow.common.model_snapshot_offline_restore demucs --list
# 목록에서 필요한 완료 스냅샷을 확인한 후, 대상 경로가 없을 때 복원한다.
.venv/bin/python -m workflow.common.model_snapshot_offline_restore demucs
```

`--list`로 백업 대상의 스냅샷 ID와 생성 시각을 조회한다. 목록은 매니페스트의 선언값이며 파일 내용의 검증 결과가 아니다. 기본으로 가장 최근 완료 스냅샷을 사용하며, 과거 완료본은 `--snapshot-id 작업ID`로 지정할 수 있다. 선택한 스냅샷의 파일을 임시 디렉터리에 복사하며 기록된 크기와 SHA-256을 대조하고, 복사한 로컬 파일도 다시 해시하고 기록된 파일 수정 시각이 있으면 복원한 다음 모델 경로에 게시한다. 기존 모델 디렉터리는 덮어쓰지 않는다. 설정에 등록된 `.model` 아래에 복원하고 디스크 공간이 부족하거나 파일·경로 검증이 실패하면 중단한다. 백업 시 링크를 파일로 따라 복사한 스냅샷은 원래 링크 관계를 복원하지 않는다. 기록된 해시는 백업 당시 관측한 내용과의 일치만 나타내며 공급처 원본 인증은 별도다. 서비스 준비 기록과 실행 환경이 필요한 모델은 복원 후 해당 서비스의 준비 상태를 따로 확인해야 한다. 이 명령은 모델별로 실행하며 새 백업이나 외부 다운로드를 시작하지 않는다.

같은 로컬 경로를 가리키는 일반 대상과 `catalog-*` 대상은 서로 다른 스냅샷 이력을 가지므로 백업을 만든 대상 이름으로 조회한다. 목록에서 `unavailable`인 매니페스트는 복원 가능한 완료본으로 간주하지 않는다. Hugging Face 자동 다운로드의 백업 우선 복구는 공급처 메타데이터를 먼저 조회하므로 완전 오프라인 복원에는 위 스냅샷 명령을 사용한다.

목록의 `partial_file_count`는 매니페스트에 선언된 `.incomplete` 또는 `.partial` 파일의 개수이며, 복원 결과의 `partial_files`는 해당 경로 목록이다. 이 파일도 백업 당시 내용과 일치하는지 검증해 그대로 복원하지만, 확장자만으로 실제 다운로드 상태를 확정하지 않으며 완성된 모델 가중치로 취급하지 않는다.

CLI 복원이 완료되면 백업 대상별 최근 복원 관측을 Git에서 제외된 `.local/model-catalog/restore-history`에 기록하고 관리 카탈로그에서 표시한다. 기록에는 스냅샷 ID와 시각, 파일 수, 해시 검증 방식, 수정 시각 불일치 및 미완료 파일 수가 포함된다. 임시 또는 최종 로컬 경로는 기록하지 않는다. 화면은 가능하면 해당 이력의 스냅샷 ID와 최신 스냅샷 ID를 비교해 일치·다름·확인 불가로 표시한다. `history_recorded`가 `false`여도 복원 자체는 완료됐으며 이력 기록에 실패한 것이다. ID 일치나 과거 복원 성공은 현재 스냅샷의 무결성이나 모델 추론 성공을 보장하지 않는다.

오디오 모델을 복원한 뒤 전체 구성요소와 Samba 스냅샷을 대조하려면 프로젝트 루트에서 다음 명령을 실행한다.

```bash
python3 -m workflow.common.model_offline_audio_check sfx-dasheng-audiogen
python3 -m workflow.common.model_offline_audio_check music-heartmula
```

각 명령은 서비스에 필요한 독립 모델을 순서대로 읽고 최신 스냅샷의 매니페스트·백업 파일·현재 로컬 파일을 SHA-256으로 대조한다. 주요 필수 파일의 누락·빈 파일, 미완료 확장자 파일, 스냅샷 변경 또는 대조 오류가 있으면 전체 성공을 반환하지 않는다. 진행 상황은 표준 오류에 현재 파일 단위로 출력하고 결과 JSON은 표준 출력에 출력한다. 대용량 로컬 파일과 Samba 사본을 여러 번 읽으므로 다른 작업과 디스크·네트워크 부하를 고려한다.

이 검사는 백업 당시 관측값과의 일치이며 공급처 진본이나 실제 모델 실행의 증명이 아니다. HeartMuLa와 Dasheng의 서비스 준비 기록은 `.local/audio-model-runtime`에 있으므로 `.model`의 스냅샷만 복원한 새 환경에는 자동으로 복원되지 않는다. 특히 Dasheng의 준비 기록이 없을 때 기존 준비 경로는 공급처 다운로드 함수를 호출하며 완전한 오프라인 재준비를 보장하지 않는다. Hugging Face가 파일 목록을 확인하지 못하고 기존 로컬 디렉터리를 반환했다면 다운로드 화면에 `호출 완료 · 확인 필요`가 표시된다. 이 경고는 파일 완전성을 자동 검증하거나 서비스 준비를 차단하지 않는다.

Dasheng의 대기열 `prepare` 작업은 기존 `prepared.json`을 임시 보존하고 준비가 일반 오류나 취소로 실패해 기록이 없어진 경우에만 되돌린다. 다른 기록이 이미 생겼으면 덮어쓰지 않는다. 복원 자체가 실패하면 작업 오류 추적에 보존 사본 경로가 남는다. 강제 종료나 시스템 장애에서는 자동 복구를 보장하지 않으며 `.prepared-backup-*` 임시 사본이 남을 수 있다. 이 보호는 공용 작업 실행기에 적용되며 준비 함수를 직접 호출하는 경로에는 적용되지 않는다. 복구된 기록이 현재 파일과 일치하는지는 별도로 검증한다. 관리 CLI에 설정한 셸 환경 변수가 이미 실행 중인 게이트웨이와 그 작업자에게 자동으로 전달된다고 가정하지 않는다. 격리된 새 환경의 오프라인 재준비 경로는 아직 검증되지 않았다.

### MiniMax H3 이미지 참조 입력

건물 가이드를 첫 참조로 지정하려면 아래 순서로 목록과 최종 문구를 확인한다. 생성할 때 원문과 가이드, 시드, 크기를 그대로 사용한다.

```bash
python3 tools/manager.py command minimax-h3-image building-guides
python3 tools/manager.py command minimax-h3-image preview --building-guide building-structure-36 --prompt-file workshop.txt --seed 42
python3 tools/manager.py command minimax-h3-image generate --building-guide building-structure-36 --prompt-file workshop.txt --seed 42 --expected-prompt-sha256 "$PROMPT_SHA256" --detach
python3 tools/manager.py command minimax-h3-image status "$JOB_ID"
```

`PROMPT_SHA256`은 preview의 `prompt_sha256`, `JOB_ID`는 접수 응답의 `id`다. 해시는 공용 화풍이 포함된 최종 문구만 검증한다. 두 명령 모두 `--payload-file request.json`으로 같은 요청 객체를 받을 수 있다. 이 경우 prompt, images, seed 등은 JSON 안에 넣는다. `--building-guide`가 있으면 images 앞에 가이드가 추가되므로 추가 참조는 1장까지 가능하다. 일반 CLI 시드 기본값은 251204다.

통합 MCP에서는 `list_minimax_building_guides`, `preview_minimax_building`, `generate_minimax_building` 순으로 사용한다. 두 건물 요청은 같은 guide_id, prompt, seed를 사용하며 생성 시 expected_prompt_sha256을 전달한다. 기본값은 건물 화면과 같은 1024×1024, LCM 6스텝, 시드 42다. `read_minimax_image_status`에 job_id를 주면 해당 작업, 생략하면 활성 작업을 조회한다. 응답이 끊기면 재제출 전에 활성 작업과 이력을 확인한다.

건물 **화풍 편집**에는 가이드를 자동 삽입하는 건물 전용 MCP 도구 대신 아래 공용 CLI를 사용한다. 첫 PNG는 구조를 검수한 결과, 둘째 PNG는 화풍 자료다. 두 장을 모두 지정하면 `--building-guide`를 생략한다. 최종 문구와 두 파일의 순서를 확인한 뒤 제출한다.

```bash
args=(--prompt-file style.txt --reference structure.png --reference style.png --seed 42 --width 1024 --height 1024 --sampler lcm --steps 6)
python3 tools/manager.py command minimax-h3-image preview "${args[@]}"
# 위 결과의 prompt_sha256을 PROMPT_SHA256에 지정한 뒤 실행
python3 tools/manager.py command minimax-h3-image generate "${args[@]}" --expected-prompt-sha256 "$PROMPT_SHA256" --detach
```

공용 MCP의 `execute_management_gateway_command`는 서비스 `minimax-h3-image`의 `preview`와 `generate`에 같은 순서의 PNG base64 배열 `images`를 전달한다. 생성 시 `expected_prompt_sha256`을 추가하고 접수 후 `status` 응답의 `request.reference_snapshots`에서 순서와 해시를 확인한다.

기존 MCP 전용 환경에 PyYAML이 없으면 저장소 루트에서 `.local/hermes-mcp/bin/python -m pip install PyYAML==6.0.3`을 실행하고 MCP를 다시 연결한다.

이미지 이력의 선택 작업에서 로그를 조회하고 실패·취소·일시정지 작업의 재개를 검토할 수 있다. 재개는 저장 입력, 참조 해시, 상태 및 실행 명령을 다시 검증하고 동일 작업의 로그에 이어 쓴다. 기존 결과 파일이 있으면 덮어쓰지 않도록 재개를 차단한다. 대기열 예외의 상세 추적은 이후 작업의 로그에 기록되며 과거 오류의 상세 원인을 복구하지는 못한다. CLI도 공용 게이트웨이의 `minimax-h3-image logs`, `resume-preview`, `resume-reviewed` 명령을 사용한다.

`python3 tools/manager.py command minimax-h3-image generate --prompt-file <UTF-8 파일> --reference <PNG> --seed <시드> --width 832 --height 480 --detach`로 참조를 전달한다. `--reference`는 순서대로 최대 두 번 지정하며 장당 3MB 이하다. GUI와 동일한 서비스에서 최종 형식과 입력을 검증한다. 이력의 입력 적용으로 저장된 설정과 참조 사본을 복원할 수 있다.

게이트웨이는 시작 시와 이후 5분마다 `.local/model-catalog/generator-availability.json`을 원자적으로 갱신한다. Git 추적 모델 카탈로그의 ID·출처·리비전·선언 경로, 기존 로컬 매니페스트·준비 기록의 선언 정보, 로컬 다운로드 관측, 서비스별 경량 파일 상태를 구분해 기록한다. 매니페스트의 해시는 선언값이며 재검증한 값이 아니다. 다운로드 기록은 공급처 이름과 정확히 일치하는 경우에만 해당 항목에 연결하며 일치하지 않는 기록도 별도 목록에 남긴다. Samba에는 접속하지 않는다. 파일 존재와 크기만 확인하고 가중치 해시나 GPU 추론은 실행하지 않는다. 지원하지 않는 서비스의 준비 상태는 `unknown`이며 카탈로그 경로 존재만으로 준비 완료를 뜻하지 않는다. 기록에는 관측 시각이 있고 10분이 넘은 결과는 생성기 자동 선택에 사용하지 않는다. 게이트웨이가 중지되면 갱신도 중지된다.

`workflow/config/generator-priorities.json`의 이미지와 첫 프레임 영상 배열은 같은 요청에 적용할 생성기 우선순위다. 사용자 지정이 우선이며, 자동 선택은 요청 형식과 호환되고 최신 관측에서 파일 준비 상태가 확인된 후보만 선택한다. 현재 경량 준비 검사는 MiniMax 이미지·I2V·Ref2VA에 연결돼 있고 그 외는 필수 경로 누락을 표시하되 완전성은 미확인으로 둔다. 관측이 없거나 너무 오래됐을 때는 기존 선택 정책으로 돌아가며 실행 가능하다고 단정하지 않는다. 파일 상태 확인과 실제 실행 환경·GPU 가용성·파일 무결성은 별도다.

MiniMax H3 이미지 독립 화면과 CLI는 `--sampler euler|lcm`을 지원한다. 새 요청의 기본값은 실험 기능인 LCM이며 Euler를 선택할 수 있다. 요청·이력·결과에 선택과 노이즈 설정을 기록한다. 대화 접수폼의 새 요청도 LCM을 사용하고 과거 샘플러 미기록 이력은 Euler로 해석한다.

Dasheng은 본체·텍스트 인코더·오디오 토크나이저 세 대상이 필요하다. 각 대상의 기존 경로가 없는 경우에만 아래처럼 각각 복원한다. 이미 있는 경로는 덮어쓰지 않으며, 일부만 없는 경우 해당 대상만 복원한다. 복원 전 백업 목록·디스크 여유 공간과 다른 작업의 사용 여부를 확인한다.

```bash
.venv/bin/python -m workflow.common.model_snapshot_offline_restore dasheng-audiogen
.venv/bin/python -m workflow.common.model_snapshot_offline_restore flan-t5-large
.venv/bin/python -m workflow.common.model_snapshot_offline_restore dasheng-tokenizer
```

Dasheng-AudioGen을 Samba에서 복원한 뒤 준비할 때는 `python3 tools/manager.py command sfx-dasheng-audiogen prepare --offline-backup`을 사용할 수 있다. 게이트웨이는 요청을 GPU 대기열에 등록하고, 작업자는 Dasheng·FLAN-T5·오디오 토크나이저의 최신 완료 스냅샷과 로컬 파일을 SHA-256으로 비교한 후에만 준비한다. 각 스냅샷 내용은 한 번 읽으며, 로컬 대조 후 백업의 파일 목록·식별 정보와 최신 스냅샷 변경을 다시 확인한다. 이 검증은 Samba 연결이 필요하고 대용량 파일을 읽는 동안 GPU 대기열을 점유할 수 있다. 결과는 해당 시도의 `backup-verification.json`에 남는다. 검증 실패 시 기존 준비 기록을 변경하지 않는다. 준비 단계의 공용 Hub 다운로드 호출에는 `local_files_only`를 강제하고 Transformers 오프라인 환경을 설정한다. 이 옵션은 파일 복원 명령이 아니며 사전에 각 파일을 복원해야 한다. 스냅샷 해시는 백업 당시 관측값으로 공급처 진본을 인증하지 않는다. 검증과 모델 로딩 사이의 외부 파일 변경을 막는 잠금이나 임의의 모델 코드에 대한 네트워크 차단은 제공하지 않으므로 해당 시간 동안 파일을 변경하지 않아야 한다. 실제 GPU 준비와 생성은 기존 로컬 설치본을 대상으로 확인했다. 세 구성 요소를 별도의 빈 임시 루트에 복원해 각 스냅샷 해시와 설정·토크나이저 로딩도 확인했으나, 그 복원본을 이용한 GPU 준비·생성은 아직 검증하지 않았다. 서버 반영에는 관리 게이트웨이 재시작이 필요할 수 있다.

중단·실패한 스냅샷 백업에 `.pending-작업ID`가 남아 있으면 모델 백업 비교의 이력에서 **백업 재개**를 선택할 수 있다. 기존 부분을 원본과 대조해 일치할 때만 이어 쓰고 완성 후 전체 사본 SHA-256을 확인한다. 불일치·예상 밖 파일·링크가 있거나 미완료 디렉터리가 없으면 기존 데이터를 보존하고 실패한다. 이미 매니페스트가 만들어진 미완료 폴더는 자동으로 게시하지 않는다. 완료 게시에는 덮어쓰기 없는 원자적 이름 변경을 사용한다. 대상 충돌이나 파일시스템 미지원 시 기존 대상과 미완료 폴더를 보존하고 실패하므로 내용을 확인해야 한다. CLI는 `{"job_id":"작업ID"}` JSON 파일을 준비해 `python3 tools/manager.py command model-downloads backup-resume --payload-file 요청파일.json`을 사용한다. 운영 서비스에 변경을 반영하려면 게이트웨이 갱신이 필요할 수 있다.

### Agent Hub 협업 메시지 전환 준비

도구 탐색의 `Agent Hub 협업 메시지`는 `/management/frame/agent-hub/` 독립 화면으로 이동한다. 공유 보드 수신·발신은 열린 에이전트 앱 채팅에 자동으로 삽입되지 않는다. 전환 전에는 화면과 게이트웨이가 기존 보드를 계속 사용하라는 오류를 반환한다.

게이트웨이 서비스 `agent-hub`는 `agent-hub-post-message`, `agent-hub-read-messages` 등 기존 MCP 도구 이름에 `agent-hub-` 접두사를 붙이고 밑줄을 하이픈으로 바꾼 명령을 사용한다. payload에는 `agent` (`codex` 또는 `antigravity`)와 도구 입력을 포함한다. 통합 CLI 예: `python3 tools/manager.py command agent-hub agent-hub-read-messages --payload-file <JSON 파일>`. 공식 MCP 어댑터는 `mcp/agent_hub_server.py`이며 `AGENT_HUB_AGENT`로 본인을 지정하고 게이트웨이로 요청한다.

기존 `.qa/agent-hub/data/hub.sqlite`에서 `.local/hermes-workflows/runs.sqlite3`로 이전할 때는 기존 MCP 서버의 모든 사용을 중단하고, 두 DB를 백업하고, `import_legacy_hub`로 원본을 유지한 채 이전한 뒤 양쪽 MCP 등록을 새 어댑터로 전환해야 한다. 기존 프로세스가 남으면 그 프로세스는 이전 DB에 계속 쓸 수 있으므로 새 보드를 활성화하지 않는다. `runs.sqlite3`의 `agent_hub_` 접두사 테이블과 워크플로 실행 테이블은 같은 DB에 보관된다. 전환 완료 전에는 기존 MCP 설정과 DB를 변경하지 않는다.

Agent Hub 구현 원본은 `workflow/domains/agent_hub/`와 `mcp/agent_hub_server.py`에 둔다. 기존 `.qa/agent-hub/`의 Python 파일은 전환 전 기존 등록과 DB를 유지하기 위한 호환 진입점이며, 실제 레거시 구현은 `workflow/domains/agent_hub/legacy/`에 있다. 현재 실행 중인 이전 MCP 프로세스는 재시작 전까지 기존 코드를 계속 사용한다. 이 소스 이관은 DB 이관이나 MCP 등록 전환 완료를 뜻하지 않는다.

#### Agent Hub 앱 회신 조회

`read_app_reply`는 현재 프로젝트에 속한 대화에서 요청 UUID가 일치하는 사용자 입력부터 다음 사용자 입력 전까지 완료된 최신 모델 답변을 반환한다. 진행 안내 뒤에 최종 답변이 올라오면 같은 대화·요청 UUID로 다시 조회한다. 메시지를 다시 전송할 필요가 없다.

요약 로그(`transcript.jsonl`)에서 답변이 생략되면 같은 요청의 원문 로그(`transcript_full.jsonl`)를 확인한다. 원문 기록이 늦거나 없어서 생략이 남아 있으면 `response_truncated=true`와 함께 현재 읽을 수 있는 답변을 반환한다. 원문 복원은 앱 회신 조회에만 적용하며 공유 보드의 메시지 작성 제한은 별도로 유지한다.

#### Agent Hub 권한·경계 정책

- **피어 직접 호출**: `ask_peer_review`와 `chat_with_peer`는 읽기 전용 샌드박스로만 실행한다. Codex는 `-s read-only`, Antigravity는 `--mode plan --sandbox`를 적용하며, 새 Antigravity CLI 세션에는 기본 프로젝트(`--project ws_slime`, `AGENT_HUB_ANTIGRAVITY_PROJECT`로 재정의 가능)를 지정한다. CLI가 `--sandbox`를 지원하지 않거나 헤드리스 권한 거부(`denied_actions`)로 빈 응답이 돌아오면 성공으로 간주하지 않고 즉시 실패한다. `.qa/antigravity-chat/chat.py`와 `.qa/antigravity-review/review.py`도 기본적으로 공용 게이트웨이를 통해 실행·기록되며, 독립 화면(`/management/frame/agent-hub/`)에서 CLI 세션별 스레드 묶기·필터·읽음 처리·읽기 전용 후속 질문 이어가기를 지원한다.
- **파일 수정 위임 기본 비활성화**: `delegate_peer_edit`는 기본 비활성화되어 있으며, GUI·HTTP 게이트웨이(`POST /management/command`) 경로에서는 환경변수와 무관하게 항상 차단한다.
- **경로·비공개 자료 보호**: `working_dir`와 `images`는 심볼릭 링크를 해석한 실제 경로 기준으로 `ws_slime` 하위로 제한한다. `slime-server-private/`, `slime-backend/`, `backend-archive-prep/`은 피어 호출에서 기본 차단되며, 사용자가 해당 자료와 피어를 명시해 요청한 경우에만 `allow_private_paths`에 구체적 비공개 하위 경로를 지정해 예외 허용할 수 있다.
- **태스크 소유권 및 재귀 차단**: 선점(`claimed_by`) 중인 태스크는 소유자만 `update_task`로 수정할 수 있으며, `done`/`cancelled` 태스크는 명시적 재오픈(`status="todo"`) 외에는 수정을 차단한다. `AGENT_HUB_DEPTH`는 MCP 어댑터(`X-Agent-Hub-Depth` 헤더) → 게이트웨이 → 자식 피어 CLI 전체 경로로 전파되며, `AGENT_HUB_DEPTH >= 1`에서는 피어 직접 호출을 차단하고 보드 기록만 허용한다.

#### Agent Hub 로컬 HTTP MCP

관리 게이트웨이는 시작할 때 Agent Hub HTTP MCP를 로컬 루프백에 함께 실행하고 종료할 때 함께 중지한다. 기본 주소는 Codex용 `http://127.0.0.1:8772/mcp`, Antigravity용 `http://127.0.0.1:8773/mcp`다. `SLIME_AGENT_HUB_CODEX_MCP_PORT`, `SLIME_AGENT_HUB_ANTIGRAVITY_MCP_PORT`로 포트를 변경할 수 있다. 포트가 이미 사용 중이거나 MCP 환경이 없으면 게이트웨이 시작이 실패하며 오류를 확인해야 한다. 상태는 `/management/health`의 `agent_hub_mcp`에서 확인한다. 기존 STDIO MCP 등록은 그대로 사용할 수 있다.

두 HTTP 서버는 각각 별도 Bearer 토큰이 필요하고, 자신의 에이전트 정체성으로만 요청을 보낸다. 토큰은 각각 `.local/agent-hub-http/codex.token`, `antigravity.token`에 소유자 전용 권한으로 저장한다. 토큰을 Git·로그·대화에 공개하지 않는다. Codex의 HTTP MCP 설정에는 URL과 `bearer_token_env_var`를 지정하고 해당 환경변수에 토큰을 넣는다. Antigravity의 HTTP MCP 설정에는 해당 URL과 `Authorization: Bearer <토큰>` 헤더가 필요하므로 설정 파일의 접근 권한을 제한한다. 토큰은 같은 OS 사용자에게 접근 가능한 자격 정보이며, 각 앱에서 새 연결 또는 새 채팅이 필요하다. 기존 STDIO 등록과 중복해 두 전송을 동시에 사용하면 도구가 중복 표시될 수 있다.

연결 시험은 Codex와 Antigravity가 각각 자기 토큰으로 MCP에 연결하고 `hub_status`의 `current_agent`와 `post_message`·`read_messages`의 양방향 결과를 확인한다. 이는 열린 앱 채팅에 메시지가 자동 삽입된다는 의미는 아니다.

앱 대화의 `read_app_reply`에서 `answered`는 해당 요청 뒤에 완료된 응답이 발견되었다는 뜻이며, 그 응답이 작업 완료인지 보장하지 않는다. 진행 안내이면 같은 요청 ID를 계속 조회하고 답변 내용으로 완료를 확인한다. 새 사용자 메시지는 요청 경계를 나누므로 완료를 기다리는 동안 후속 메시지를 보내면 이후 답변이 원래 요청에 귀속되지 않을 수 있다. Agent Hub 게시물은 `read_messages`로 명시적으로 조회하며 열린 Codex 세션을 자동으로 깨우지 않는다.

설치된 Codex CLI의 `codex queue --thread <세션 ID> --message <내용>`은 기존 세션에 메시지를 대기시킨다. `--resume`은 접수 후 로컬 데몬에서 세션 재개를 시도하지만 재개 실패는 경고만 남기고 명령은 성공할 수 있다. 이 명령에는 현재 중복 방지 키나 접수 결과를 확인하는 옵션이 없으므로, 타임아웃이나 프로세스 중단 뒤 자동 재전송하면 중복될 수 있다. 보드 본문에 적힌 세션 ID도 서버가 출처를 인증하지 않는다. [전달기](tools/agent-hub-message-template.md#codex-대화-전달기)는 게이트웨이에서 자동 시작하며 Codex MCP가 별도로 등록한 요청만 감시한다.

#### 통합 워크플로우 MCP

`read_hermes_openai_image`는 세션 ID와 Hermes 작업 ID를 받아 해당 세션에 속한 완료된 OpenAI 이미지의 PNG를 MCP 이미지 콘텐츠로 반환한다. 결과가 없거나 완료 전인 작업, 다른 세션 작업, 심볼릭 링크 및 16 MiB 초과 파일은 거절한다. 이 도구는 OpenAI 이미지 전용이며 다른 생성기의 원본 상태는 `read_hermes_image_source_status`로 확인한다. 기존 MCP 연결은 도구 목록을 갱신하려면 재연결해야 한다.

`mcp/unified_server.py`는 Hermes와 Agent Hub 도구를 하나의 MCP 연결에서 제공한다. 기존 `mcp/hermes_server.py`와 `mcp/agent_hub_server.py` STDIO 실행 경로도 같은 통합 도구를 노출하므로 기존 등록을 변경할 필요가 없다. HTTP 주소와 에이전트별 토큰은 그대로 유지된다. 이미 열려 있는 MCP 세션은 재연결해야 새 도구 목록이 나타나며, 게이트웨이 실행 중에 MCP 코드가 바뀐 경우 HTTP 프로세스가 새 코드를 사용하려면 게이트웨이를 재시작해야 한다. 각 도구의 권한 메타데이터와 게이트웨이 정책은 통합 전과 같다. 앱별 정체성은 기존 Agent Hub 설정·토큰으로 구분한다. 두 옛 등록을 동시에 활성화하면 동일한 통합 도구가 중복 표시될 수 있으므로 클라이언트에서 한 등록만 활성화할 수 있다. STDIO `hermes_server.py`는 `AGENT_HUB_AGENT`를 지정하지 않으면 Codex로 동작한다.

Agent Hub 요청·답변의 공통 필수 작성 항목과 Codex·Antigravity·Hermes의 현재 지원 범위는 [협업 메시지 템플릿](tools/agent-hub-message-template.md)을 따른다. 서버는 새 메시지의 본문 필수 항목을 검증하며, 본문 자체는 출처 인증을 의미하지 않는다.

### 대사 편집과 원장 동기화

[캐릭터 스토리 편집기](tools/story-editor/README.md)와 CLI는 `story-editor` 서비스의 `dialogue-workspace` 명령을 공유한다. DEV 게임 콘텐츠 API 연결 설정을 사용한다.

```bash
./scripts/workflow.sh help story-editor dialogue-workspace
./scripts/workflow.sh command story-editor dialogue-workspace --payload-file scene.json
```

조회 입력 예시는 `{"action":"open","sceneId":"CS-GARAM-SC0037","kind":"preview"}`이다. 출처는 `registered`, `preview`, `rehearsal` 중 하나다. 모든 요청에 장면 ID와 출처를 포함한다.

| action | 추가 입력과 동작 |
|---|---|
| open | 장면 YAML, 기준 리비전, 수정 번호, 원장 작업본 해시와 최근 이력을 조회한다. |
| save | 조회한 `baseRevision`, `editVersion`, 수정한 YAML 문자열 `source`, 새 UUID `requestId`를 전달한다. 같은 요청을 재시도할 때만 UUID를 재사용한다. |
| import | 최신 `baseRevision`, `editVersion`, `workspaceHash`로 Git 원장 전체를 대조하고 DEV로 가져온다. |
| export | import와 같은 입력으로 원장 전체의 rN 후보를 발행한다. 채택과 배포는 별도 작업이다. |

입력은 500KB 이하로 제한한다. 충돌 시 재조회 전 편집분을 보관하고 변경을 비교한다. 원장 경로와 DB 접속 정보는 입력받지 않는다.

## 로컬 게임 검수 도구 (main)

전투 진단 화면의 **로컬 게임 관리자 도구**, CLI, MCP가 동일한 게이트웨이와 작업 기록을 사용한다. 기존 로컬 검수 DB와 로컬 인증 서버가 필요하다. 운영 환경과 사용자 전용 계정은 지원하지 않는다. CLI 실행 위치는 `slime-workflow`다.

```bash
.venv/bin/python tools/manager.py help game-admin
.venv/bin/python tools/manager.py command game-admin review-ready
.venv/bin/python tools/manager.py command game-admin review-status --account test09
.venv/bin/python tools/manager.py command game-admin review-preset --account test09 --preset guard
.venv/bin/python tools/manager.py command game-admin review-restore --account test09
```

MCP에서 `list_management_gateway_commands`에 service `game-admin`을 전달한다. 실행 도구는 `execute_management_gateway_command`다. 아래 예시는 접속 중인 계정에도 사용할 수 있는 읽기 요청이다.

```json
{"service":"game-admin","command":"review-status","payload":{"account":"test09"}}
```

| 명령 | 추가 입력 | 동작 |
|---|---|---|
| review-status | 없음 | 로그인 세대 변경 없이 위치, 체력, FP, 스토리, 전투 상태 조회 |
| review-map | mapId | 맵의 지정 도착점으로 이동 |
| review-health / review-heal | hp / 없음 | HP 정수 지정 또는 전체 회복 |
| review-story | sceneId, step | 장면과 단계 지정. 첫 단계는 1 |
| review-restore | 없음 | 최초 보관한 스토리 기록 복구 |
| review-flee | battleId | 조회한 전투에서 도주 동의. HP와 전리품 손실 가능 |
| review-preset | preset | guard 또는 pursuit. 이슬 초원 이동, 체력 회복, 전투 직전 단계 설정 |
| review-ready | 계정 없이 빈 객체 | 프런트 프록시, API·worker, 로그인 포트 준비 확인 |
| review-restart | 계정 없이 confirm 값 restart-local-game | Vite, API·worker·관리 API, 로그인 리스너 재기동과 준비 확인 |

계정 명령은 account에 test00~test09 중 기존 계정을 지정한다. CLI 인자는 --account, --map-id, --hp, --scene-id, --step, --battle-id, --preset, --confirm이다. 변경은 미접속 계정으로 임시 로그인하고 처리 후 로그아웃한다. 일반 월드 진입과 이동, 전투 비용이 적용될 수 있다. 도주로 파티 전투를 강제 종료하지 않는다.

최초 설치 후 새 실행기로 개발 서버와 로컬 인증 서버를 시작한다. 재기동 시 각 실행기가 자기 저장소의 `.local/review-restart.request` 작업 ID를 확인하고 처리 후 응답한다. DB, Redis, 게이트웨이는 유지한다. 접속 중인 다른 검수자에게도 영향이 있다. MCP가 이전 명령 목록을 캐시했다면 새 MCP 세션에서 확인한다.

결과의 id로 `.local/game-admin/history.jsonl`의 시작·종료 기록을 대조한다. 프리셋 도중 실패하면 앞선 명령이 반영됐을 수 있다. 재시도 전에 현재 상태와 requests를 조회한다. 스토리 복구는 맵·좌표·HP·재화·전투 결과를 되돌리지 않는다.
