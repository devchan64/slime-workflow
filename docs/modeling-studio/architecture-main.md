# 3D 모델링 스튜디오 구조

문서 버전 main

[인체 조형용 에이전트 도구 조사와 구현 계획](human-geometry-main.md)에서 현재 명령과 신규 제안을 구분한다.

## 등록 리비전과 작업 검수본

등록 리비전은 정수 번호로 관리한다. 같은 프로젝트의 읽기 전용 작업 검수본은 프로젝트 루트의 `studio-reviews.json`에서 찾는다. `studio-read`는 목록이 있을 때만 `workReviews`를 반환한다. `studio-file`은 `reviewId`로 목록의 모델과 비교 이미지를 읽고 각각의 SHA-256을 확인한다. 클라이언트가 직접 파일 경로를 지정하지 않는다.

목록은 검수 ID를 키로 사용한다. 항목마다 `label`, `meanIoU`(0~1), `model`, `comparison`을 둔다. 두 파일 객체에는 프로젝트 상대 경로 `path`와 원본 `sha256`이 필요하다. 허용 경로와 확장자는 [work_review.py](../../workflow/domains/modeling_studio/work_review.py)를 따른다. 첫 두 항목을 기준과 대표 후보로 정렬하면 화면의 빠른 전환 버튼에 표시된다. 목록 자동 생성은 개발 제안이다.

검수 URL에는 `project`와 `review`를 사용한다. 화면은 검수본 간 카메라를 유지하고 편집을 잠근다. 비교표는 원화·무채색·채색 순서다. 등록본 복귀는 검수 선택만 해제한다. 화면용 정적 GLB는 [display_glb.py](../../workflow/domains/modeling_studio/display_glb.py)에서 미사용 버퍼를 제외할 수 있다. 재현과 저장에는 원본을 사용한다. [검수 기준](verification-main.md)에서 선별 검사와 최종 검사를 구분한다.

## 경계

- React 화면은 `gui/ui/modeling_studio/`에 둔다. 편집 조작, 타임라인, 시점과 선택은 로컬에서 처리한다. 장면 전체를 매 프레임 서버로 보내지 않는다.
- GUI와 통합 CLI, MCP는 기존 명령 게이트웨이의 `modeling-studio` 서비스를 공유한다. 게이트웨이가 프로젝트 ID와 명령을 작업 서비스에 전달한다. 파일 시스템 경로와 실행할 코드를 외부 명령으로 받지 않는다.
- `workflow/domains/modeling_studio/`가 모델 검사, 리비전, 원본 관절 로딩, 리타기팅, 궤적 계산, IK와 베이크를 소유한다. 기존 AnimationGPT가 작업 접수와 추론, 원본 이력을 소유한다.
- 생성기 안내와 변경 기록의 원본은 `generators/modeling-studio/`다. 워크플로 도구와 비공개 검수 데이터는 게임 빌드와 분리한다.

## 편집 계약

원본 GLB와 모션의 해시를 기록한다. 수정은 기준 리비전을 명시하고 결과를 새 번호로 저장한다. 동시에 편집한 경우 이전 번호로 덮어쓸 수 없다. 실패한 계산은 기존 리비전에 영향을 주지 않아야 한다. 과거 리비전 복원 역시 새 변경이다. 게임 원장과 채택본은 별도의 사용자 선택과 소유 원장 절차를 따른다.

## 좌표와 시간

오른손 좌표계, m, Y 위, 쿼터니언 xyzw, 시각은 초다. 표시 프레임은 1부터 시작한다. AnimationGPT 원본 20fps에서 i번째 표본의 시각은 (i−1)/20초다. 원본의 축과 캐릭터의 기준 자세를 맞춰도 원본 기록은 보존한다. 발의 전진과 루트 이동은 유지한다.

무기 고유 축은 왼손 파지점에서 오른손 파지점으로 향한다. 검끝과 날 방향은 무기 로컬 공간에 둔다. 양손 간격이 짧을 때는 앞뒤의 신뢰 가능한 자세를 참조한다. 키 수정 시 원본과 자동 트랙을 보존하며 보간 뒤 길이가 일정한 강체 회전을 적용한다. 도달할 수 없는 자세는 오차를 노출한다. 팔 길이를 늘리거나 손의 이름을 바꿔 해결하지 않는다.

## 명령과 저장

`.local/modeling-studio/projects/<프로젝트>/rN/`에 `project.json`과 입력·결과를 함께 저장한다. 프로젝트 이름은 한글·영문·숫자로 시작하고 밑줄·붙임표를 포함해 최대 64자다. 모든 쓰기는 직전 번호를 확인하고 프로젝트 단위 파일 잠금 안에서 임시 디렉터리를 완성한 뒤 공개한다. 리비전 번호는 정수다. GUI가 열려 있을 때 MCP에서 저장했다면 **최신 불러오기**로 읽는다.

| 명령 | 입력과 결과 |
|---|---|
| studio-list | 빈 객체로 프로젝트 이름과 최신 번호를 조회한다. |
| studio-create | project와 선택 입력 model에 내장 GLB의 base64를 전달한다. 둘째 입력을 생략하면 기본 인체를 만든다. primitive로 첫 도형을 직접 지정할 수도 있다. |
| studio-read | project와 선택 입력 revision으로 구조·해시·작업·지표·키 이력을 읽는다. |
| studio-file | 조회 입력에 kind를 더한다. model, reference, mask, motion, tracks, baked, report 중 저장한 파일의 해시를 점검하고 base64로 반환한다. |
| studio-model | project, base와 edit를 받는다. operation은 primitive, sculpt, weight, material, reduce, bone, pose, bind, equip을 지원한다. part는 0부터 센다. |
| studio-silhouette | project, base와 원화 PNG의 base64인 reference로 동일 자세에서 대조한다. |
| studio-optimize | project, base로 직전 원화에 맞춘 정점 변위를 계산한다. 개선이 없으면 새 리비전을 만들지 않는다. |
| studio-motion | project, base, 완료한 job과 선택 입력 mapping, fit을 받는다. mapping은 표준 본·소켓 이름에서 실제 노드 이름으로 가는 사전이다. 새 job은 기존 수정 키를 초기화한다. |
| studio-trajectory | 조회 입력과 start, end로 양 끝을 포함한 최대 360프레임의 원본 손목과 두 무기 트랙을 조회한다. |
| studio-curve | project, base와 curve를 받는다. fit은 양팔 도달 보정, clear는 이전 키 이력을 초기화한다. 원본 손목과 자동 트랙을 바꾸지 않는다. |
| studio-restore | project, 최신 base, 과거 번호 target을 지정한다. 과거 입력으로 다시 계산해 새 번호로 저장한다. |

### 에이전트 편집 예시

다음은 명령별 payload 예시다. 매번 실제로 읽은 최신 번호와 모델의 좌표를 사용한다.

```json
{"project":"연습","base":1,"edit":{"operation":"sculpt","part":0,"center":[0,1.52,0],"radius":0.12,"delta":[0,0,0.003]}}
```

```json
{"project":"연습","base":2,"job":"2026-12-31_08-38-11-824e5d68","fit":true}
```

```json
{"project":"연습","base":3,"curve":{"start":38,"end":48,"keys":[{"frame":43,"center":[0.05,1.12,0.31],"direction":[1,0,0],"roll":5}]},"fit":true}
```

위 예시의 좌표는 설명용이다. 원본에서 먼저 양손 간격과 검끝 경로를 읽고 준비·타격·복귀 키를 정한다. 회전은 direction 대신 정규화한 rotation을 줄 수 있다. 키가 없는 구간은 smooth로 가우시안 평활 폭을 지정한다. 1번부터 1,200번까지의 프레임을 지원한다. 프레임 사이를 새로 추정하지 않도록 GLB는 STEP 키를 사용한다.

모델 노드 이름의 기준은 [계약 모듈](../../workflow/domains/modeling_studio/contract.py)이다. 손 중심은 Left.GripCenter와 Right.GripCenter, 검은 Longsword와 하위 LeftGrip, RightGrip, BladeTip, Crossguard가 필요하다. 손 중심은 각 손에 종속되어야 한다. 무기 방향을 정하는 두 파지점은 분리한다. 실제 리타기팅 결과는 뼈 길이 차이와 루트 축척을 반영한다. 원본 좌표는 별도 파일에 둔다.

### 원화 평가와 자동 재평가

통합 MCP에서 다음 요청을 순서대로 보낼 수 있다. 예시 번호는 가람 검수 시점의 값이다. 새 작업에서는 studio-read로 최신 번호를 확인하고 이전 응답의 revision을 다음 base로 사용한다.

```json
{"service":"modeling-studio","command":"studio-evaluate","payload":{"project":"가람-대기","base":3}}
```

```json
{"service":"modeling-studio","command":"studio-refine","payload":{"project":"가람-대기","base":4,"part":2}}
```

기본 원화는 studio-silhouette로 먼저 연결한다. studio-evaluate는 원본 모델을 그대로 두고 평가를 활성화한다. studio-refine은 평가 활성화 전에도 기준 렌더, 선택 부위 수정, 재렌더와 개선 판정을 한 요청으로 처리한다. part는 studio-read의 appearanceParts 배열에서 선택한다. 장비 제외 후 0부터 시작한다. 복제한 재질을 해당 프리미티브에만 연결한다. 원본 색 계수 대비 한 번에 0.7~1.3배, 최종 계수는 0~1이다.

studio-read의 appearance에는 기준 버전, 가중치, 방향별 값, 항목 평균, 가중합이 0~1 단위로 들어간다. 자동 수정본에는 beforeAppearance와 surfaceEdit도 포함된다. studio-file에서 kind를 comparison으로 지정하면 비교 PNG를 받는다. 수치와 수정 결과는 report에도 포함된다.

### 반복 개선과 모션 접촉 보정

`studio-improve`는 원화가 연결된 모델의 전체 윤곽과 지정 부위의 기본색을 순차적으로 편집한다. 다음 예시의 base와 part는 로컬 검수 당시 값이다. 이 명령은 계산 중 프로젝트의 쓰기 잠금을 유지한다. 1~3회로 제한하고, 한 회 동안 개선이 없으면 조기 종료한다. 각 단계의 직전 후보보다 종합 점수가 높고 실루엣이 낮아지지 않아야 반영한다. 마지막 GLB를 다시 읽어 검사하고 성공한 경우에만 한 리비전으로 공개한다. 결과의 improvements에 전후 값과 단계별 반영 여부가 남는다. 통신이 끊겼다면 재시도 전에 studio-read로 최신 번호를 확인한다.

```json
{"service":"modeling-studio","command":"studio-improve","payload":{"project":"가람-대기","base":5,"part":3,"rounds":2}}
```

`studio-curve`에서 contacts를 지정하면 수정 클립의 양팔 IK 이후에 발과 손가락을 보정한다. radius는 m 단위의 손잡이 반경으로 0.005~0.05를 지원한다. 설정을 생략하면 현재 리비전의 값을 유지한다. 빈 객체로 두 보정을 해제한다.

```json
{"service":"modeling-studio","command":"studio-curve","payload":{"project":"가람-가로베기-검수","base":5,"contacts":{"feet":true,"fingers":true,"radius":0.018}}}
```

발목·발끝의 최저 높이에서 2.5cm 이내의 연속 표본에 수평 고정점을 잡고, 인접 오차를 분산한 후 두 링크 IK로 무릎과 발목을 푼다. 목표 변위는 7.5cm로 제한한다. 발 회전과 골반 이동은 유지한다. 손가락은 각 손 노드 이름 뒤에 Index, Middle, Ring, Pinky, Thumb과 1~3이 붙는 체인을 찾는다. 셋째 본의 원점을 손잡이 반경에 9mm를 더한 원통 표면으로 유도한다. 첫째·둘째 관절은 기존 파지 회전에서 각각 최대 18°만 바꾼다. 손가락 끝의 피부 접촉까지 보장하는 물리 시뮬레이션은 제공하지 않는다.
