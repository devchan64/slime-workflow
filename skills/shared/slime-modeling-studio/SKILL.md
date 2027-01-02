---
name: slime-modeling-studio
description: SLIME 모델링 스튜디오에서 MCP로 게임용 인간형·마네킨을 제작하거나 검수할 때 사용한다. 정후면 원화와 깊이맵 정합, 등고선 초안, 실루엣과 입체 조형, 얼굴·신체 구조선, 리깅, 무기 장착과 모션 검수를 다룬다.
---

# 게임용 인간형 표준 제작 절차 · main

## 시작과 재개
가람 중립 조형은 X=0을 고정하고 +X 쪽에서 작업한다. 정면의 화면 오른쪽과 후면의 화면 왼쪽이 같은 쪽이다. 양쪽에 각각 브러시를 적용하는 대신 공유 중심선과 반사 정점 대응을 보존한다. [대칭 검수 절차](references/registration.md#중립-모델-대칭-검수)를 조형·리깅·재검수 단계마다 적용한다.

모든 작업을 시작하거나 재개할 때 원본과 왜곡 보정된 시트 캐시를 먼저 확보한다. 가람은 검수본의 sheetRegistration.verified, 원본·변환·시트 해시, 정후면 IoU와 각 방향의 잔차를 확인한다. 캐시 누락·변경 시 해당 자료에 의존하는 조형과 판정을 보류하고 원본에서 다시 정합한다. 원본을 가이드 대체재로 쓰지 않는다. 전후측면 실루엣이 확보된 뒤 전사선·후사선을 얼굴과 전신별로 독립 회전해 찾는다. 각도 검증 전 사선은 참고용이다.

1. MCP의 `execute_management_gateway_command`에 아래 인자를 보내고 `result.productionStages`를 읽는다. 단계별 `inspect`는 조회·미리보기, `write`는 새 프로젝트나 리비전을 만드는 명령이다. `requiresExternalInput`은 별도 준비물이 필요한지, `evidence`는 완료 판단에 필요한 기록을 나타낸다. 명령을 일괄 실행하지 않는다.

```json
{"service":"modeling-studio","command":"studio-list","payload":{"commandsOnly":true,"includeCapabilities":true}}
```

2. 같은 명령에 빈 payload를 보내 실제 프로젝트를 조회한다. 기존 작업은 `studio-read`로 project, revision, files, workReviews를 확인한다. 지정본이 없으면 중단한다. 새 작업은 입력부터 확인하고 빈 목록을 이유로 기본 샘플을 만들지 않는다. productionStages가 없으면 실행본의 명령 목록과 아래 절차를 대조하고 누락된 기능을 보고한다.
3. 요청 범위에서 증거가 없는 첫 단계부터 시작한다. 단계마다 기준 리비전, 원본·후보 해시, 시점별 차이, 미측정 영역과 다음 판단을 남긴다. 사용자 선택 전에는 검수본이다. 조형을 요청하지 않았다면 초안에서 멈춘다.

## 제작 순서

| 단계 | 실행과 중단 조건 |
|---|---|
| 1. 정합 | [정후면 정합과 실험 근거](references/registration.md)를 따른다. 같은 자세의 앞뒤 원화와 깊이맵을 전신·얼굴별로 준비한다. 변환 근거가 없으면 원본을 보존하고 불일치를 보고한다. |
| 2. 초안 | [초안 원형 보존](../../../docs/modeling-studio/head-mesh-main.md#초안-원형-보존)을 적용한다. 외부에서 결합·검증한 GLB만 새 프로젝트의 studio-create에 model로 전달한다. 재로딩 후 성분과 구멍, 높이, 배율이 달라지면 중단한다. |
| 3. 외곽 | [A포즈 검수 시트](references/a-pose.md)를 준비한 뒤 studio-silhouette로 연결한다. studio-evaluate의 fitCamera로 정합한 리비전을 고정한다. 이 두 명령은 각각 저장한다. 목·겨드랑이·다리 사이의 음영을 제외하고 윤곽과 빈틈을 비교한다. 누락 방향은 미검증이다. |
| 4. 입체 2차안 | [표면 도구](references/surface-tools.md)로 어깨·흉곽·골반·팔다리의 연속 단면과 측면 두께를 비교한다. 두상은 [연속 단층](references/production.md#연속-단층-mcp-검수)도 확인한다. 패임을 줄인 뒤 고정 외곽이 악화되면 후보를 보류한다. |
| 5. 구조선 | [원화 구조선](../../../docs/modeling-studio/head-mesh-main.md#원화-구조선과-전신-통합-검수)을 이용해 눈꺼풀·코·입·귀·턱과 쇄골·팔꿈치·무릎의 보이는 선을 표시한다. 선마다 시점, 시작·끝, 대응 표면, 가림을 기록한다. 대응이 모호하면 편집하지 않는다. |
| 6. 세부 조형 | [부위별 검수](references/specialized.md)에서 대상만 선택한다. 한 구조선씩 변위를 제한하고 동일 카메라에서 전후를 비교한다. [인체 위상](references/human-form.md)과 관절 루프를 확정한다. 위상을 바꾸면 정점 대응과 스킨 검사를 다시 한다. |
| 7. 리깅 | 미바인딩 표준 인체는 studio-model의 edit.operation에 bind를 쓴다. 분리형 마네킨은 [전용 조건과 시험 클립](references/motion-review.md)을 확인하고 bindMannequin을 쓴다. 기존 스킨에 중복 적용하지 않는다. 굽힘 시 관통·접힘과 가중치를 검사한다. |
| 8. 장착 | 표준 리그에서 장비가 없을 때 studio-model의 equip으로 기본 롱소드를 장착한다. 원래 몸체, 좌우 파지점과 검끝을 대조한다. 임의 무기 호환을 가정하지 않는다. |
| 9. 모션 | [입력 예시](../../../docs/modeling-studio/architecture-main.md)에 따라 studio-motion에 기존 작업 job을 연결한다. studio-trajectory로 손과 검끝을 읽고 필요한 구간만 studio-curve로 조정한다. 원본과 수정본의 같은 프레임에서 접지·손 이탈·관통을 다시 확인한다. 게임 발행은 별도다. |

가람 통합 메시의 턱을 다룰 때는 [하악 바인딩과 턱선 재현](references/face-sections.md#가람-통합-메시-하악-바인딩과-턱선-재현)을 적용한다. 외곽 유지, 내부 턱선, 본 회전 결과를 각각 판정한다.

## 저장과 재시도

- 3~6단계의 메시 수정은 studio-preview-geometry에서 먼저 검사한다. [후보 비교](references/production.md#같은-기준본에서-후보-비교)를 거친 후에만 studio-apply-geometry에 동일한 edits, sourceHash, candidateHash, requestId와 기준 base를 보낸다. requestId는 저장 시 정해 동일 요청 재시도에 유지한다.
- 저장마다 반환된 revision을 다음 base로 사용한다. 충돌이나 응답 유실 시 최신본과 해시를 다시 읽고 중복 저장을 피한다. 과거 두상 재생, 귀 실험, 자동 최적화는 명시적으로 요청한 경우에만 [상세 절차](references/specialized.md)를 연다.
