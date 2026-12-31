# 인체 모델링용 에이전트 도구 조사와 구현 계획

문서 버전 main

신규 웹 편집 패널은 범위에서 제외한다. 기존 뷰포트는 결과 확인에 사용한다. 편집 계산과 검증은 모델링 서비스에 두고 MCP와 통합 CLI에서 같은 입력을 사용한다. 아래 설계의 구현 범위와 실행 예시는 [표면 도구 사용법](../../skills/shared/slime-modeling-studio/references/surface-tools.md)에 정리한다. 이중 라플라시안 보간, 적응형 재투영, 동작 중 충돌 검사와 얼굴·손의 세부 루프 생성은 후속 과제다.

## 지금 사용할 수 있는 경로

통합 MCP의 `list_management_gateway_commands`에 서비스 `modeling-studio`를 지정한다. 명령이 확인되면 `execute_management_gateway_command`에 서비스, 명령, payload를 전달한다. [명령과 저장 계약](architecture-main.md#명령과-저장)을 따른다. 목록에 없으면 연결된 MCP의 서비스 등록과 현재 체크아웃의 게이트웨이 등록을 대조한다. 미등록 오류만으로 원인을 단정하지 않는다.

같은 저장소의 통합 CLI에서 조회할 때는 아래처럼 실행한다. 프로젝트와 리비전은 실제 대상으로 교체한다. 저장 직전에는 리비전을 생략해 최신 번호와 기준 해시를 다시 비교한다.

```bash
request=$(mktemp)
printf '%s\n' '{"project":"표준-마네킨-기본도형-표면개선","revision":3}' > "$request"
.venv/bin/python -m cli command modeling-studio studio-read --payload-file "$request"
```

- 현재 `studio-model`의 `mirror`는 한 메시의 바인드 자세 로컬 X=0에서 반쪽을 복사한다. `sculpt`는 반경 내 정점에 거리 가중 이동을 적용한다. `reduce`는 격자별 정점 군집화다. 세 기능의 한계를 아래 설계와 구분한다.
- 기존 `depth_review --edits`는 `sculpt` 후보만 비교한다. `studio-evaluate`는 새 리비전을 기록하므로 읽기 전용 검사로 호출하지 않는다. 쓰기 응답 유실 시 최신 이력부터 확인한다.

## 1차 구현 제안 — 선택과 형상 복원

| 작업 | 계산 방법 | 보호·실패 조건 |
| --- | --- | --- |
| 대칭 생성 | 바인드 자세의 공통 중심면과 부품별 좌우 쌍을 지정한다. 중앙 부위는 한쪽만 만들고 교차 엣지를 절단해 중심선을 공유한다. 분리된 팔다리는 공통 좌표계에서 반사한 뒤 상대 노드의 로컬 좌표로 되돌린다. | 반사면의 삼각형 순서를 뒤집고 법선과 좌우 본 대응을 검증한다. 귀는 두상에 잇고 안구는 별도 피벗으로 둔다. 비대칭 머리카락과 장비는 제외한다. 쌍이 모호하면 저장하지 않는다. |
| 부위 선택 | 시작 삼각형에서 연결된 표면을 따라 거리와 법선 변화로 범위를 정한다. 편집 영역 밖에 별도의 기준 띠를 둔다. | 고정점, 마스크, 재질 및 관절 경계에서 멈춘다. 손가락 사이, 귓바퀴 뒤, 입술과 눈꺼풀의 맞은편을 검사한다. |
| 주변 높이 맞춤 | 기준 띠의 점들을 국소 접평면 좌표로 바꾸고 가중 최소제곱으로 2차 곡면을 맞춘다. 법선 방향의 높이 차이를 사용한다. 팔·다리의 긴 홈은 축에 수직인 단면 반경으로 교차 확인한다. | 중심 결함은 추정에서 제외한다. 표본이 한쪽에 몰리거나 해가 불안정하면 기준 영역을 다시 지정한다. 평면화는 명시한 경우만 쓴다. |
| 홈 채우기·돌출 깎기·양방향 맞춤 | 목표 높이에서 현재 높이를 뺀 값의 양수, 음수, 양쪽을 각각 사용한다. 변위 상한과 강도를 적용하고 경계에서 0으로 감쇠한다. | 어깨 볼륨, 손목의 잘록함, 복사뼈와 접지면을 보호한다. 불필요한 평탄화가 생기면 원상 복구한다. |
| 표면 다듬기 | 정점 연결을 유지한 국소 평활화와 경계 고정 이중 라플라시안 보간을 비교한다. | 부피 감소와 경계 굴곡을 함께 확인한다. 열린 표면은 단면적과 표면 변위로 비교한다. |

참고 근거는 [대칭 절단·병합](https://docs.blender.org/manual/en/4.5/modeling/modifiers/generate/mirror.html), [Maxon 뒷면 보호](https://help.maxon.net/zbr/en-us/Content/html/zbrushcore/reference-guide/brush/brush.html), [Nomad 조형 도구](https://nomadsculpt.com/manual/tools), [PCL 다항식 곡면 추정](https://pointclouds.org/documentation/tutorials/resampling.html), [CGAL 경계 고정 보간](https://doc.cgal.org/latest/PMP_Remeshing/group__PMP__local__remeshing__grp.html)이다. 이 구현은 Blender 실행을 요구하지 않는다.

## 2차 구현 제안 — 면 정리와 재구성

1. 중복 면, 면적이 거의 없는 삼각형, 방향 불일치, 비다양체 엣지, 예상 밖의 구멍과 자기 교차를 먼저 보고한다. 의도한 눈꺼풀 개구부와 UV 이음새는 자동 용접하지 않는다.
2. 표면 형태는 양호하고 면 간격만 불균일하면 접평면에서 정점을 재배치하고 원래 표면에 투영한다. 방향·최소각·종횡비와 위치 오차를 함께 본다.
3. 연결 변경이 필요하면 [CGAL의 국소 리메시](https://doc.cgal.org/latest/PMP_Remeshing/)를 참고해 엣지 분할·축소·뒤집기·재배치·재투영을 반복한다. 균일형과 곡률 적응형을 비교한다. 적응형은 노이즈 제거 후 눈·입과 관절에 밀도를 남기고 볼·등의 넓은 면을 성기게 한다. 복원한 곡면을 투영 대상으로 삼아 원래 홈이 되살아나는 것을 막는다.
4. 사각형 위주 흐름은 [Instant Meshes](https://igl.ethz.ch/projects/instant-meshes/)와 [QuadWild](https://github.com/nicopietroni/quadwild)를 후보로 비교한다. [ZRemesher 곡선 가이드](https://help.maxon.net/zbr/en-us/Content/html/user-guide/3d-modeling/topology/zremesher/using-curves/using-curves.html)처럼 눈·입·어깨·팔꿈치·무릎에 흐름을 지정하고 눈 감기와 굽힘 자세에서 루프를 검수한다. 사각형 원본과 대응표는 별도 보관하고 [glTF](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html)에는 삼각분할해 전달한다.
5. 연결 변경 시 정점 번호에 의존하는 마스크와 대칭 대응을 재생성한다. UV·웨이트·모프·재질을 이전할 수 없으면 저장을 차단한다. 외부 구현을 도입하기 전 라이선스와 의존성을 별도로 검토한다.

## 에이전트 계약

세 명령을 등록했다. 통합 MCP와 CLI가 같은 서비스를 사용한다.

| 등록 명령 | 입력 | 결과 |
| --- | --- | --- |
| `studio-inspect-surface` | 프로젝트, 리비전, 부위, 선택적 쌍·시점·확대 범위 | 대칭 쌍과 중심선 오차, 면 진단, 곡률·깊이 PNG, 수정 후보 영역 |
| `studio-preview-geometry` | 기준 리비전과 모델 해시, 시작 좌표, 보호 영역, 대칭 정책, 작업 목록, 반경·변위 상한(m), 강도 | 원본 미변경, 후보 해시와 연산 버전, 이동 정점 수·전후 면 수, 전후 지표와 실패 사유 |
| `studio-apply-geometry` | 기준 리비전·해시, 동일 작업 목록, 후보 해시, 중복 방지용 요청 ID | 저장 잠금 안에서 기준과 후보를 재검사한 후 한 리비전으로 기록한다. 기준 충돌 시 재평가하고 동일 요청 재시도는 기존 결과를 반환한다. |

에이전트가 임의 경로나 코드를 전달하지 않도록 등록된 연산과 프로젝트 내부 산출물만 허용한다. [Nomad 레이어](https://nomadsculpt.com/manual/layers)처럼 기준과 변위를 분리하고 [MetaHuman의 치수 고정](https://dev.epicgames.com/documentation/metahuman/metahuman-creator-body-params-tool-in-unreal-engine)을 참고해 신장·어깨너비·관절 위치 중 보존할 항목을 지정한다.

## 곡률 렌더와 합격 기준

- 기존 화면 셰이더는 시각 검수용이다. 현재 에이전트용 렌더는 부호 있는 법곡률 근사와 직교 깊이를 함께 출력한다. 수치 비교는 [메시 곡률 추정](https://doc.cgal.org/latest/Polygon_mesh_processing/Polygon_mesh_processing_2interpolated_corrected_curvatures_SM_8cpp-example.html)을 참고해 실공간 반경과 법선 부호, 표시 범위를 통일한다. [단면 곡률 그래프](https://help.autodesk.com/view/fusion360/ENU/?contextId=SLD-INSPECT-TOOLS)로 급변 지점을 확인한다.
- [공통 표본 비교 절차](../../skills/shared/slime-modeling-studio/references/evaluation.md#전신-깊이맵과-패임-검수)를 따른다. 8방향 정합 평균 IoU 95% 유지, 고정 시점과 기준 카메라 결과 별도 보고, 보호 영역 변위와 새 뒤집힘·관통 검사를 묶는다. 정점 수 감소만으로 채택하지 않는다.

## 성능 검토

표면개선 마네킨 r3 한 건의 로컬 예비 측정이다. 134,860정점과 269,524삼각형을 사용했다. 파일 읽기 이후 8방향 고정 마스크 투영만 4회 측정한 범위는 465~470ms다. 브라우저 지연이나 전체 평가 시간은 포함하지 않는다.

- 이 정적 GLB의 미참조 버퍼 뷰 66개를 메모리에서 제외하고 참조를 재연결해 직렬화했다. 14,361,416바이트에서 6,482,056바이트로 54.86% 감소했고 다시 읽은 월드 정점·삼각형과 8방향 마스크가 일치했다. 원본은 유지했다. 범용화 전 스킨·애니메이션·이미지·모프·확장 필드의 간접 참조를 검증한다.
- 실루엣과 외관 평가가 같은 투영을 다시 계산하는 경로부터 계측한다. 모델·카메라·마스크·평가 버전이 같을 때만 재사용한다. 조작 중에는 선택 부위만 갱신하고 완료 후 전체를 평가한다.
- 웹 검수 성능은 [three-mesh-bvh](https://github.com/gkjohnson/three-mesh-bvh) 기반 선택 가속과 [Three.js 부분 버퍼 갱신](https://threejs.org/docs/pages/BufferAttribute.html)을 후보로 둔다. 정점만 이동하면 공간 색인을 갱신하고 면 연결이 바뀌면 다시 만든다. 초기 로딩, 선택 응답, 후보 평가, 저장을 분리 측정한다.


## 마네킨 r3 사각형 변환 검증

표면개선 마네킨의 동일한 16개 부위에서 pair의 단순 우선순위 결합은 원본 삼각형 86.104%를 포함했다. 고립된 두 삼각형 사이의 기존 쌍을 재배치한 결과 87.837%로 개선됐다. 사각형 118,371개와 삼각형 32,782개를 얻었다. full은 사각형 808,572개로 세분화하므로 밀도가 크게 늘어난다. 두 후보 모두 고정 투영 79.820%, 기존 카메라 정합 95.249%를 유지했다.

자기 교차는 크기별 공간 색인으로 후보를 좁히고 분리축으로 검사한다. 공통 변은 같은 평면에서 같은 쪽에 있는 면만 겹침으로 판단한다. 두 후보 모두 부위 내부 교차 0건이었다. 현재 결과는 분리된 부품 간 관통과 리깅 후 굽힘 검사를 포함하지 않는다. GLB 렌더링과 사각형 편집용 OBJ 추출 절차는 [표면 도구](../../skills/shared/slime-modeling-studio/references/surface-tools.md)에 있다.


## 부품 간 관통과 해부학적 루프 검증

표면개선 마네킨 r3의 16개 부위에서 표면을 가로지르는 부품 쌍은 16개였다. 두상과 안구·목, 몸통과 허벅지·위팔, 팔꿈치·무릎 연결부 15쌍은 그대로 두고 좌우 허벅지의 중심선 관통을 보정했다. 관절 중앙을 포함한 후보의 루프는 67개다. 기준 정합 카메라의 평균 IoU는 95.249%, 고정 투영은 79.820%였다. 원본은 유지했다.

루프는 A 자세에서 부위의 장축, 굵기 변화, 앞면 돌출과 별도 관절 부품 양쪽의 중심을 이용한 추정이다. 사각형 결합 때 루프를 가로지르는 대각선을 제외한다. 관통 검사는 부품 쌍 단위라 기존 연결부 안에서 겹침이 심해지거나 위치가 달라진 경우 별도 관찰이 필요하다. [검수 순서와 예시](../../skills/shared/slime-modeling-studio/references/surface-tools.md#부품-간-관통과-해부학적-루프)를 따른다.
