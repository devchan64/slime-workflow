# SLIME OpenAI Images 호스트 CLI

`slime-workflow` 루트에서 실행한다. 아래 `$HERMES_PYTHON`에는 현재 호스트의 공식 Hermes Python을 지정한다. 새 유료 요청을 보내지 않고 명령 존재와 실제 입력을 먼저 확인한다.

1. 전체 전송 프롬프트를 UTF-8 파일에 준비한다. 그림마다 브리지의 `YYYY-MM-DD_HH-MM-SS-<소문자 16진수 8자리>` 형식을 만족하는 고정 `$JOB_ID`를 정하고 작업표에 연결한다. 승인된 일반 PNG의 절대 경로를 첨부 순서대로 `--reference`에 넣는다(최대 4회, 고정 인물이 등장하는 삽화·베이스라인은 인물 참조 필수). 지정 받은 크기·품질은 명시한다. 이전 판본을 참조하지 말라는 요청이 있으면 파일은 보존만 하고 인자에 넣지 않는다.
2. `$HERMES_PYTHON tools/manager.py help openai-image generate`로 계약을 확인한 뒤 사전 검증한다. 인증정보를 읽거나 작업 폴더를 만들지 않는 단계다.

   ```sh
   "$HERMES_PYTHON" tools/manager.py command openai-image generate "$JOB_ID" \
     --prompt-file "$PROMPT_FILE" --reference "$REFERENCE_PNG"
   ```

   출력의 `job_id`, `model`, `size`, `quality`, `n`, `prompt_sha256`, 순서 있는 `references`, `plan_sha256`을 준비 기록과 대조한다. 프롬프트 원문과 참조 역할은 검토용 로컬 기록에 남긴다.
3. 유료 제출이 승인되면 **동일한 명령**에 `--submit --expect-plan-sha256 "$PLAN_SHA256"`만 추가한다. 계획 해시에는 작업 ID, 요청 설정, 프롬프트와 순서 있는 참조 해시가 묶인다. 불일치를 해시만 새로 받아 넘기지 말고 변경된 입력을 다시 확인한다. CLI는 작업을 독점 예약하고, 브리지는 실제 전송할 바이트의 참조 해시를 다시 확인한다. 이 기능을 별도 유료 호출로 시험하지 말고 실제 사전 검증과 네트워크를 대체한 계약 테스트로 확인한다.
4. 응답 유실·중단·중복 거절 시 아래 명령으로 원래 ID만 조회한다. `reserved`는 예약은 있으나 브리지 영수증이 없다는 뜻이다. `submitted`나 `unknown`도 성공·실패 또는 새 ID 제출 승인으로 해석하지 않는다.

   ```sh
   "$HERMES_PYTHON" tools/manager.py command openai-image status "$JOB_ID"
   ```

   기록은 `.local/generation-history/openai-image/jobs/` 아래에 있다. JSON의 `job_path`, `receipt_path`, `image_path`를 사용하고 `completed`이면 원본의 SHA-256과 영수증을 대조한다. 이 상태는 화풍 검수·채택·원장 반영을 뜻하지 않는다. 납품 규격 변환과 등록은 승인된 프로젝트 절차로 따로 처리한다.
