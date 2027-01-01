# SLIME 개인 스킬 관리

문서 버전: main

스킬 문서와 작업 자료의 채택·재채택, 후보 번호와 이력 보존은 [자료 버전 규칙](../AGENTS.md#자료-버전-규칙)을 따른다.

Codex, Hermes, Antigravity가 slime-workflow의 `skills/` 원본을 직접 읽는다. **기존 스킬을 수정하거나 Git으로 갱신한 뒤에는 다시 등록할 필요가 없다.** 실행 중인 세션에 변경이 보이지 않으면 새 세션에서 스킬 목록을 확인한다.

## 업무 경계와 공통 용어

`targets.json`은 에이전트별 진입점을 정한다. `domains/`는 여러 스킬이 공유하는 업무 기준이고, 한 스킬만 사용하는 절차는 해당 스킬의 `references/`에서 관리한다. 심볼릭 링크로 실행할 때 상대 경로는 원본 파일 위치에서 해석한다.

| 업무 | 판단을 맡는 문서 | 다음 단계로 전달할 결과 |
|---|---|---|
| 인물 식별 | [동일인과 화자 키](domains/character-identity-main.md) | 분기별 배역 ID, 설정 근거와 원화 불일치 |
| 배역 분류 | [서사 등급과 배역 교체](domains/character-role-main.md) | 실명 필요성, 재사용 범위와 집계 대상 |
| 인간형 적 | [상대·무장·전투 원화 대조](../docs/story-human-enemies-main.md) | 장면별 전투 키와 무장, 등록 요청 시 임시 시트 여부 |
| 영상 생성 | [slime-video-generation](shared/slime-video-generation/SKILL.md) | 원화·텍스트에서 새 동작 생성 및 검수 (FL2VA) |
| 영상 편집 | [slime-video-editing](shared/slime-video-editing/SKILL.md) | 기존 MP4의 동작을 참조해 장면 수정 및 비교 (Ref2VA) |
| 영상 대상 분리 | [slime-video-segmentation](shared/slime-video-segmentation/SKILL.md) | SAM 2.1로 투명 PNG·대상별 마스크 생성 |
| 전투 모션 생성 | [slime-animationgpt](shared/slime-animationgpt/SKILL.md) | AnimationGPT 22관절 CPU 모션 및 BODY18 검수 |
| 종 선정 | [몬스터 생태](domains/monster-ecology-main.md) | 종·장소·행동 근거와 보류 사유. 포즈 제작에는 외형과 동작만 전달 |
| 필드 편성 | [필드 배치](domains/field-placement-main.md) | 배치·조우별 변경안과 버전, 보호 중인 채널 |
| 이미지 질감 | [slime-image-texture](shared/slime-image-texture/SKILL.md) | 기준작과 영역별 밝기 차이, 투명 여백 제외 및 액션 카드 질감 검수 |
| 전투필드 검수 | [전투필드 검수](shared/slime-battlefield-review/SKILL.md) | 장면·영역별 재현 조건, 고저·빌보드·우회 경로와 검증 범위 |
| 난이도 비교 | [전투 밸런스](shared/slime-game-qa/references/balance-main.md) | 동일 조건으로 비교한 승률과 승리 비용. 수치 변경은 별도 요청으로 처리 |
| 캐릭터 스토리 구현 | [장면과 필드 연결](domains/character-story-implementation-main.md) | 분기·저장 검증, 필드별 이글아이뷰와 게임 연결 기록 |
| 에셋 등록·발행 | [저장 경로 결정](shared/slime-ledger-edit/SKILL.md#저장-경로-결정) · [소비자 파일](../docs/management-clients.md#에셋-원장-발행과-소비자-파일) | 소유 DB, 요청 ID, 세대·리비전과 발행 해시 |
| 리뷰 빌드 | [리뷰 로그 판정](shared/slime-game-qa/SKILL.md#리뷰-서비스-로그-점검) | 전체·부분 빌드 구분, 입력 해시, 게시 결과와 후속 발행 여부 |
| 공통 게임 QA | [범위와 판정](shared/slime-game-qa/SKILL.md#qa-범위와-판정-main) · [전투](shared/slime-game-qa/references/battle-play-main.md) | 일반 플레이와 관리자 재현을 구분한 관찰 결과, 수정 후 재현 조건 |
| 캐릭터 스토리 QA | [작품별 진행과 완결](shared/slime-character-story-qa/SKILL.md) · [대본과 삽화](shared/slime-character-story-qa/references/story-play-main.md) | 분기·저장·재개와 스토리 전투 검수 결과 |
| 오픈월드 QA | [기능별 판정](shared/slime-open-world-qa/SKILL.md) · [시즌 경계와 복구](shared/slime-open-world-qa/references/open-world-main.md#시즌-경계와-복구) | 월드·채널·시즌별 실적과 정산·승계 검증 결과 |
| 삽화 검수 | [전달 방식](../docs/story-image-review.md#검수-html-저장과-전달) · [항목별 승인](../docs/report-review-main.md) | 컷 ID와 후보 리비전, 선택 항목과 승인 범위 |
| 외부 도구 | [협업](domains/antigravity-main.md) · [크레딧 이미지](domains/image-credit-main.md) | 요청별 회신 또는 생성 결과와 미확인 항목 |

**후보**는 검수할 결과물이다. **승인**은 지정한 작업의 실행을 허용하고, **채택**은 사용할 후보를 정한다. 생성 승인만으로 후보가 채택되지는 않는다. 채택본은 `main`으로 관리하며 후보 리비전은 보존한다.

**등록**은 소유 시스템에 기록한 상태, **발행**은 해당 변경을 소비 가능한 원장에서 확인한 상태, **적용**은 소비 시스템에서 실제 사용을 확인한 상태다. **검증**은 각 단계의 결과를 기대값과 대조하는 일이다. 예를 들어 발행 후 전투 중인 채널이 갱신을 보류하면 발행 완료와 적용 보류를 함께 기록한다. 재시도 전에는 작업 ID와 저장 상태를 대조한다.

## 공개 범위

이 폴더는 공개 저장소에서 관리한다. 실제 계정명, 인증 정보, 개인별 승인 내역, 비공개 자료와 대화 내용은 포함하지 않는다. 전역으로 등록한 스킬은 다른 프로젝트에서도 사용될 수 있으므로 등록과 업데이트 전에 지침을 검토한다.

## 소스 코드 작성과 검수

[slime-code-onboarding](shared/slime-code-onboarding/SKILL.md)은 함수 단위 온보딩, 매직 스트링 제거, 단계별 리팩터링과 회귀 검증에 사용한다. [워크플로 코드 작성 규칙](../AGENTS.md#함수-단위-온보딩)을 함께 읽는다.

## 원장 편집과 역할 구분

- [로그인 플레이 QA](shared/slime-character-story-qa/SKILL.md#로그인-플레이의-시나리오삽화-qa)에서 플레이 경로별 대본 흐름과 재미, 삽화 지시·연결·생성·질감, 캐릭터 일관성을 확인하고 수정 구간을 다시 플레이한다.
- [필드 전투 실험](shared/slime-game-qa/references/field-simulation.md)에서 맵·전장·조우·스폰 인원과 파티를 선택해 서버 자동 전투 결과를 비교한다.

- [slime-story-dialogue](shared/slime-story-dialogue/SKILL.md)는 에피소드와 대본 검수, 대사·지문의 문학적 보강, 삽화의 감정 전달과 유사 구도 반복 검토, 선택한 수정안 반영, 채택 외형과 장면별 삽화 지시 대조를 담당한다.
- [slime-extra-management](shared/slime-extra-management/SKILL.md)는 조연·실명 단역·엑스트라의 서사 등급 구분, 재등장 조사, 기명 인물의 전용 원화와 익명 배역의 공용 원화 판정, 삽화용 인물 베이스라인 등록, 재사용과 장면 배치, 동작 수요 및 채택 목록을 관리한다.
- [slime-html-report](shared/slime-html-report/SKILL.md)는 필드·건물·에셋·문서·삽화의 HTML 비교표를 준비하고 채택 승인 절차를 안내한다.
- [slime-ledger-edit](shared/slime-ledger-edit/SKILL.md)는 콘텐츠·에셋 DB 선택, 중지 시 원장 편집, 재시작 전후 리비전 추적과 발행 검증을 담당한다. [캐릭터 스토리 원장 관리](shared/slime-ledger-edit/SKILL.md#캐릭터-스토리-원장-관리)에서 작품별 경로와 채택본 추적 범위를 확인한다. 건물·캐릭터·맵·시트·작가 스킬은 대상별 편집 조건을 담당한다.
- 이미지 생성의 도구별 실행 절차는 각 스킬에 둔다. [화풍과 장면별 검수](../docs/story-image-review.md)와 [삽화 재사용 및 번호 관리](../docs/story-illustration-rules.md)는 공통 문서에서만 갱신한다. Hermes의 공식 배포본과 작업용 진입점은 호출 환경이 달라 이름을 유지한다.

## 게임 배경음악

[slime-minimax-bgm](shared/slime-minimax-bgm/SKILL.md)은 필드·도시·미로·전투 BGM 생성, 원곡·MR 비교 검수, 재생성, 음량 보정과 채택본 등록에 사용한다.

## 지면과 배경

[slime-environment-art](shared/slime-environment-art/SKILL.md)는 [야외·도시·전투 필드 원화와 에셋 제작](domains/field-art-main.md)을 안내한다. 조감도·타일·빌보드·건물과 독립 오브젝트·몬스터·배경의 용도별 제작 및 검수 기준을 다룬다.

## 캐릭터 베이스라인

[slime-human-enemy-baseline](shared/slime-human-enemy-baseline/SKILL.md)은 인간형 NPC와 인간형 적에 공통으로 적용한다. [전신과 야외 대기 검수](../docs/character-baseline-body-first.md#전신과-야외-대기-검수)에서 측정과 재제작 범위를 확인한다. 일반 전투와 관전 화면에서 크기가 다르면 인간형 베이스라인 스킬의 배율 검수 절차를 따른다.

[slime-sprite-pose](shared/slime-sprite-pose/SKILL.md)는 정지·걷기 한 프레임의 포즈 전사, 외형 유지와 가려진 팔다리 보정에 사용한다.

## 처음 등록하기

Python 3.10 이상과 PyYAML을 준비한다. 아래 명령은 `slime-workflow` 루트에서 실행한다. Hermes 공식 스킬은 [기존 공식 폴더](../workflow/domains/hermes_agent/official_skills/)에서 따로 관리한다.

```bash
./scripts/workflow.sh skills check   # 읽기 전용 검사
./scripts/workflow.sh skills setup   # 누락된 경로와 링크 등록 후 재검사
```

기본 동작은 `check`다. 이전 외부 저장소를 사용했다면 Codex에서 기존 링크의 대상을 확인하고 이 저장소의 같은 스킬로 다시 연결한다. Hermes와 Antigravity에서는 이전 그룹 경로만 이 저장소의 `skills/<그룹>` 절대 경로로 교체한다. 기존 공식 폴더와 다른 사용자 설정은 유지한다.

## 원본을 편집할 위치

[targets.json](targets.json)이 각 도구에서 읽을 폴더를 지정한다.

| 원본 폴더 | 적용 대상 | 현재 스킬 |
|---|---|---|
| [shared/](shared/) | 세 도구 공통 | `slime-code-onboarding`, `slime-story-dialogue`, `slime-extra-management`, `slime-html-report`, `slime-ledger-edit`, `agent-hub-to-app-chat`, `hermes-instruct`, `openai-event-credit-balance`, `slime-game-qa`, `slime-building-renewal`, `slime-human-enemy-baseline`, `slime-sprite-pose`, `slime-video-generation`, `slime-video-editing`, `slime-video-segmentation`, `slime-animationgpt`, `slime-environment-art`, `slime-minimax-bgm` |
| [codex-antigravity/](codex-antigravity/) | Codex와 Antigravity | `antigravity-collaboration`, `openai-credit-image-generation` |
| [hermes/](hermes/) | Hermes 전용 | 위 두 스킬의 Hermes 전용 지침 |
| [codex/](codex/) | Codex 전용 | 비어 있음 |
| [antigravity/](antigravity/) | Antigravity 전용 | 비어 있음 |

예를 들어 Hermes의 이미지 생성 절차만 수정하려면 [Hermes 전용 지침](hermes/openai-credit-image-generation/SKILL.md)을 편집한다. [Codex와 Antigravity 공용 지침](codex-antigravity/openai-credit-image-generation/SKILL.md)은 두 도구에 함께 적용된다. 한 도구가 읽는 폴더 사이에 같은 이름을 중복 등록할 수 없다.

## 새 스킬 추가하기

1. 적용 대상에 맞는 폴더 바로 아래에 `스킬이름/SKILL.md`를 만든다. 이름은 영문 소문자, 숫자, 하이픈으로 구성하고 YAML 머리말의 `name`을 폴더명과 일치시킨다. `description`에는 용도와 호출 조건을 적는다.
2. Codex 대상이면 `./scripts/workflow.sh skills setup --target codex`로 새 링크를 만든다. Hermes와 Antigravity는 이미 등록된 폴더 안의 새 스킬을 다시 검색할 때 발견한다.
3. `./scripts/workflow.sh skills check`로 연결을 확인한다. `git status --short`로 신규 파일을, `git diff`로 기존 파일의 수정을 확인하고 의도한 원본만 커밋한다. 링크를 통해 편집해도 Git 원본이 바뀐다.

## 연결 검사와 복구

| 도구 | 등록 위치 | 확인할 내용 |
|---|---|---|
| Codex | `~/.codex/skills/<이름>` | 심볼릭 링크가 해당 원본 폴더를 가리키는지 확인한다. |
| Hermes | `~/.hermes/config.yaml`의 `skills.external_dirs` | 공통·전용 경로와 기존 공식 스킬 경로를 구분한다. |
| Antigravity | `~/.gemini/config/skills.json`의 `entries` | 공통·두 도구 공용·전용 경로를 확인한다. |

```bash
./scripts/workflow.sh skills check --target hermes --skill openai-credit-image-generation
./scripts/workflow.sh skills setup --target antigravity
python3 -m unittest -b workflow.tests.test_skill_registration   # 등록 도구의 단위 테스트
```

- **종료 0** — 선택 범위의 경로와 링크가 정상이다. 실제 세션 로딩과 Git 변경 여부는 별도로 확인한다.
- **종료 1** — 누락 또는 충돌이 있다. 누락은 `setup`으로 등록한다. Hermes와 Antigravity의 경로 등록에는 `--skill`을 생략한다. 충돌하면 기존 파일과 링크 대상을 먼저 확인한다. 도구는 기존 사본이나 잘못된 링크를 삭제하지 않는다.
- **종료 2** — 인자, 스킬 이름, 설정 형식이나 파일 접근 오류를 확인한다.

저장소를 옮기거나 스킬 이름을 바꾼 경우 이전 절대 경로와 링크도 검토한다. 기존 설정 파일을 수정할 때는 `~/.local/state/slime-workflow/skills/backup-*/`에 백업한다. 개인 설정과 백업은 Git에 추가하지 않는다.

## 로컬 게임 검수 계정

[공통 게임 QA](shared/slime-game-qa/SKILL.md)에서 검수 범위를 선택한다. [로그인 리뷰](shared/slime-game-qa/references/login-main.md)는 계정·인증·접속 복구를 담당한다. 일반 플레이에서는 같은 캐릭터의 진행을 유지하고 [수치 회복과 관리자 조작 범위](shared/slime-game-qa/references/admin-review-main.md#수치-회복)를 따른다.

서버 장애로 접속이 끊기면 준비 상태를 확인한 뒤 재접속한다. 검수 기록에는 계정별 역할, 조정 전후 값, 복구 여부, 남은 전투 상태와 실제 화면에서 확인한 범위를 적는다. 브라우저 검수 사전 승인과 개인·운영 계정 보호 규칙은 유지한다.

## 리포트 검수

[slime-report-review](shared/slime-report-review/SKILL.md)는 항목별 승인 요청과 승인된 작업의 착수·완료 기록에 사용한다.
