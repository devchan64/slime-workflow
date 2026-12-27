# HTML 리포트 검수 (main)

워크플로 도구 목록의 **시스템 관리 → 리포트 검수** 또는 `/management/frame/hermes-agent/?page=reports`에서 리포트를 연다. 목록에서 제목이나 ID로 검색한다. 미응답·답변 중·답변 완료 옆의 숫자는 확정 건수와 전체 건수다. 승인과 반려 모두 답변에 포함하며 AI 처리 완료 비율은 승인 건만 기준으로 삼는다. 항목마다 승인·반려를 고르고 **선택한 답변 검토**를 누른다. 질문별 결정을 확인한 뒤 **답변 확정**을 누른다. 취소하면 선택을 유지한 채 수정할 수 있다. 미응답은 나중에 결정할 수 있다. 확정은 되돌릴 수 없으므로 변경안은 새 리비전으로 요청한다. 새로고침하면 저장 전 선택은 사라진다.

작업공간 루트의 `.qa/reports/reviews.sqlite3`에 HTML 원문, 질문, 답변 시각, 착수 ID, 처리 결과를 함께 저장한다. 별도 HTML 파일을 배포하지 않는다. 로컬 작업공간을 신뢰하는 구조다. MCP와 CLI는 답변을 차단하지만 공용 HTTP 명령은 사용자 신원을 별도로 인증하지 않는다. 서비스와 DB를 외부에 공개하지 않는다.

## HTML 리포트 작성 가이드

### 승인 범위부터 정하기

1. 제목에 검수 대상을 적고 첫 문단에 기준 파일·리비전, 검수 목적, 승인 후 바뀌는 곳을 밝힌다. 연습용이라면 결과 기록만 남긴다는 점을 명시한다.
2. 각 제안에 짧은 고유 ID를 붙인다. 본문에 **항목 ID, 현재 상태, 제안, 영향**을 같은 순서로 제시한다. 문구를 바꾸는 경우 채택할 문장을 그대로 인용한다. 긴 근거는 `details` 안에 넣고 결정에 필요한 차이와 위험은 펼치지 않아도 보이게 한다.
3. 본문의 ID와 `items[].id`를 일대일로 맞춘다. 질문은 목록만 읽어도 대상과 작업이 드러나게 쓴다. 예를 들어 “수정할까요?”보다 “도움말 첫 두 문단을 제안 문장으로 교체할까요?”가 명확하다.
4. 각 항목을 단독으로 승인해도 실행할 수 있는지 확인한다. 반드시 함께 적용할 변경은 한 질문으로 묶는다. 서로 배타적인 대안을 각각 승인하게 만들면 둘 다 승인될 수 있으므로 선택할 안을 먼저 정한다.
5. 등록 뒤 본문과 확정 답변은 수정할 수 없다. 변경본은 다음 rN으로 등록하고 이전 승인을 옮기지 않는다.

### 화면에 표시되는 HTML

`html`에는 본문 조각만 넣는다. 페이지가 제목과 검수 목록, 저장 버튼을 제공한다. 질문과 답변 입력은 `items`로 구성한다. 원문이나 코드에 들어 있는 `&`, `<`, `>`는 각각 `&amp;`, `&lt;`, `&gt;`로 이스케이프하고 전체 요청은 JSON 직렬화기로 저장한다.

| 용도 | 지원 태그 |
|---|---|
| 구획·제목 | `article section h1 h2 h3 h4 div span` |
| 문장·강조 | `p br hr strong em b i blockquote pre code` |
| 목록 | `ul ol li dl dt dd` |
| 표 | `table caption thead tbody tr th td` |
| 접기 | `details summary` |

### 질문별 변경 설명

공통 안내는 첫 문단에 두고 문항별 설명은 본문 최상위의 목록 하나로 작성한다. 각 `li`의 `data-item-id`를 해당 `items[].id`와 동일하게 쓴다. 아래 예시는 질문 ID가 `intro`와 `index`인 경우다.

```html
<p>도움말 초안 r1에서 승인한 부분만 수정합니다.</p>
<ul>
  <li data-item-id="intro">도입부 두 문단을 ‘설치 후 마을을 선택하세요.’로 교체합니다.</li>
  <li data-item-id="index">목차 첫 줄에 ‘설치’를 추가하고 본문은 유지합니다.</li>
</ul>
```

화면은 질문 아래에 설명을 놓고 비교 이미지와 답변을 이어서 표시한다. 기존 삽화 목록은 `644 · r3 → r5 · 설명` 형식의 번호를 `art-644`와 연결한다. ID가 중복되거나 일치하지 않는 목록은 공통 본문에 남긴다. 연결 가능한 목록이 여러 개면 모두 원래 위치에 둔다.

연결용 속성은 분류에만 사용하고 화면에 그릴 때는 모든 속성을 제거한다. 색상, CSS, 셀 병합에 의미를 맡기지 않는다. 지원하지 않는 태그는 하위 텍스트까지 사라진다. 링크 문구는 일반 텍스트로, 참조 위치는 `code`로 쓴다. 이미지 검수는 각 질문 바로 위에 전후 그림을 표시한다. 본문에 넣은 이미지 태그는 지원하지 않는다.

### 삽화 비교 첨부

등록 전에 워크플로 저장소의 `.tmp/test/report-comparisons/<report_id>/<item_id>/`에 현행과 후보를 각각 `before.webp`, `after.webp`로 복사한다. 심볼릭 링크를 쓰지 않는다. 두 파일을 검수 시점 그대로 보존하고 변경 시 새 리포트 ID를 쓴다. 별도 HTML 검수표는 작업공간의 `.qa/`에만 보관한다.

등록 후 조회한 각 항목의 `comparison.before`와 `comparison.after`를 로컬 GUI의 `/management/assistant/hermes-media?path=`에 URL 인코딩해 요청하고 원본과 해시를 대조한다. 디렉터리가 없으면 일반 문항으로 표시하고 파일이 빠지면 오류를 표시한다. 그림을 누르면 새 탭에서 원본이 열린다. 두 이미지가 모두 로드되어야 승인할 수 있다. 한쪽이 누락되거나 비어 있으면 파일을 확인한 뒤 새로고침한다. 첨부 폴더 자체가 없으면 일반 문항으로 취급되므로 검수 링크를 보내기 전에 두 경로를 반드시 확인한다.

### 등록과 처리 확인

등록 후 같은 ID를 다시 조회해 본문·질문·순서와 초기 상태 `pending`을 대조하고 반환된 경로를 사용자에게 전달한다. 승인·반려·미응답의 의미와 확정 후 변경할 수 없다는 점을 안내한다.

예를 들어 제목과 첫 문장이 승인되고 맺음말이 반려되면 제목과 첫 문장만 각각 착수한다. 처리 결과에 채택 문구, 변경 위치, 검증 근거를 남긴다. 마지막으로 두 건이 `done`인지, 맺음말이 `rejected`로 유지되고 처리 결과가 없는지 다시 조회한다. 미응답은 그대로 둔다.

## AI 연동

[공용 스킬](../skills/shared/slime-report-review/SKILL.md)을 따른다. CLI는 slime-workflow에서 아래 형식으로 호출한다. 각 파일에 표의 입력을 JSON 객체로 저장한다. 목록은 빈 객체 `{}`를 쓴다.

```sh
python3 tools/manager.py help hermes-agent
python3 tools/manager.py command hermes-agent hermes-report-create --payload-file ../.qa/demo-r1.json
```

| MCP | CLI 명령 | 입력 필드 |
|---|---|---|
| create_review_report | hermes-report-create | report_id, title, html, items |
| list_review_reports | hermes-report-list | 없음 |
| get_review_report | hermes-report-get | report_id |
| claim_review_report | hermes-report-claim | report_id, item_id |
| finish_review_report | hermes-report-finish | report_id, item_id, claim_id, result |

```json
{
  "report_id": "demo-r1",
  "title": "도움말 개선안",
  "html": "<p>도움말 초안 r1에서 승인한 부분만 수정합니다.</p><ul>  <li data-item-id=\"intro\">도입부 두 문단을 ‘설치 후 마을을 선택하세요.’로 교체합니다.</li>  <li data-item-id=\"index\">목차 첫 줄에 ‘설치’를 추가하고 본문은 유지합니다.</li></ul>",
  "items": [
    {"id":"intro","question":"도움말 첫 두 문단을 제안 문장으로 교체할까요?"},
    {"id":"index","question":"설치 절을 목차에 추가할까요?"}
  ]
}
```

ID는 영문·숫자·밑줄·하이픈 1~80자, 항목은 1~100개다. UTF-8 기준 제목 300, 본문 200000, 질문 1200, 결과 2000바이트까지 허용한다.

목록 응답의 reports와 상세 응답의 path로 검수 페이지를 안내한다. GUI는 hermes-agent의 hermes-report-answer에 report_id와 answers 배열(항목별 id, decision)을 보낸다. pending에서 approved 또는 rejected로 확정하며 충돌 시 묶음 전체가 취소된다. 승인만으로 작업이 자동 실행되지는 않는다. AI가 승인 건에 착수하면 processing, 검증 결과를 기록하면 done이 된다. 처리 실패 시 processing을 유지한다. 담당 AI가 조회한 claim_id와 실제 적용 내역을 대조해 남은 작업만 복구한다. 재시도 전에는 항상 상세 상태를 조회한다.
