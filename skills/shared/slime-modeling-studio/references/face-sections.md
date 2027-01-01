# 안면 골격·단면과 부분 교체 판단

## 화면 검수

모델 보기에서 **대칭 단면**을 사용한다. +X만 또는 −X만을 고르고 안쪽 보기를 누른다. 월드 X=0에서 시작하고 절단 위치를 0.1mm 단위로 이동한다. 중심선은 위치만 0으로, 전체는 양쪽 표시로 돌린다. 양쪽 안구가 Eye_L·Eye_R로 분리된 경우 해당 메시 중심을 지나는 단면으로 확대할 수 있다. 눈의 회전축이나 동공 위치를 자동으로 맞추는 기능은 아니다.

표준 재질의 주황은 뒷면, 청색은 안구 뒷면이다. 채워진 고체나 실제 조직 두께를 뜻하지 않는다. 단면에서 더블클릭하면 보이는 면으로 확대한다. 편집 정점을 고를 때는 전체로 돌린다. 단면은 장비와 골격, 원화 평가, GLB, 동작 출력에 적용하지 않는다.

[ZBrush Visibility](https://help.maxon.net/zbr/en-us/Content/html/reference-guide/tool/polymesh/visibility/visibility.html)와 [Blender Clipping Region](https://docs.blender.org/manual/en/5.0/editors/3dview/navigate/regions.html)의 가시성 제어를 참고했다. 구현은 [Three.js의 재질 클리핑](https://threejs.org/docs/pages/Material.html)을 사용하며 외부 조형 도구를 설치할 필요가 없다.

## 조형 방법 선택

1. **신규 두상**. [Loomis 방식의 두상 구성](https://www.proko.com/course-lesson/how-to-draw-the-head-from-any-angle/)처럼 구체의 측면을 잘라 관자면을 정하고 턱 덩어리를 연결한다. 머리 회전은 몸통과 따로 정합한다. 측면에서 이마·미간·코끝·코밑·입술·턱끝을 먼저 맞춘다. 양 사선에서 광대, 상악, 하악각과 턱 아래 전환을 확인한다. 실제 비율은 캐릭터 원화를 우선한다.
2. **원화에서 특징을 잡는 조형**. [ZBrushLIVE의 스타일 캐릭터 사례](https://pixologic.com/zbrushlive/shane-olson-sculpting-stylized-characters-broadcast-4/)처럼 큰 형태 이후 눈꺼풀·코·귀를 각각 검수한다. 조명, 눈썹, 아이라인으로 형상 오류를 가리지 않게 무채색과 재질 적용본을 함께 본다.
3. **기존 리그 재사용**. [Faceform Wrap](https://docs.faceform.com/Wrap/Nodes/Wrapping/Wrapping.html)의 기준 메시 대응 방식을 참고한다. 비율이 유사하면 정점 순서를 보존하고 중요점을 먼저 맞춘다. 반대 면으로 투영되기 쉬운 눈구멍·입안은 별도 취급한다. 비대칭 머리카락과 장비는 대칭 검사에서 뺀다.

| 부위 | 먼저 잡을 구조 | 확인할 화면과 실패 징후 |
|---|---|---|
| [귀](https://www.proko.com/course-lesson/how-to-draw-ears-anatomy-and-structure/) | 두상에 붙는 이개강, 귓바퀴 외곽, 안쪽 대이륜의 갈래, 이주와 귓불 | 정면에서 안쪽 노출 폭, 측면에서 기울기와 안쪽 주름, 뒤에서 부착선. 원통처럼 뚫린 구조나 관자놀이 패임을 확인한다. |
| [코](https://www.proko.com/course-lesson/how-to-draw-a-nose-anatomy-and-structure/) | 미간부터 코뼈와 연골의 면 전환, 코끝 덩어리, 양쪽 콧방울, 비주 | 중심선에서 돌출·높이, 아래 사선에서 콧방울의 후퇴와 코밑, 정면에서 폭. 중심선만 뾰족하게 당기는 변형을 피한다. |
| [안구와 눈꺼풀](https://www.proko.com/course-lesson/how-to-draw-eyes-anatomy-and-structure) | 눈확과 눈썹뼈, 독립 구형 안구, 위아래 눈꺼풀 두께, 안팎 눈구석 | 안구 중심 단면과 중심 양옆을 훑는다. 눈꺼풀이 구면을 감싸는지, 안구가 피부를 뚫는지 확인한다. 양안 정면과 시선 이동, 깜빡임 데이터가 있으면 닫힌 자세까지 본다. |

## MCP에서 확인하는 범위

`studio-inspect-surface`에 `part`와 아래 선택 항목을 전달한다. `studio-preview-geometry`는 `view`에 같은 항목을 넣는다. 아래 좌표는 표준 마네킨 검수 예시이며 다른 두상에 그대로 사용하지 않는다.

```json
{"part":0,"symmetryReview":true,"patchReview":{"center":[0,1.34,0.112],"radius":0.021}}
```

- [Maya의 좌표·토폴로지 대칭](https://help.autodesk.com/view/MAYAUL/2027/ENU/?guid=GUID-7EC940BA-4B3A-4DB2-AC6B-8CDBA800EC61)을 참고해 단일 메시의 X 반사 정점과 반사 후 감김을 뒤집은 삼각형을 각각 비교한다. `unmatchedVertices`에는 중복 또는 대응 실패가 포함된다. 이 정점을 포함한 면은 `uncheckedFaces`로 분리한다. `diagonalFaces`는 같은 네 정점의 다른 대각선으로 설명되는 면 수다. `otherFaces`는 그 밖의 연결·감김 차이다. 대각선 중점 거리는 형상 오차나 표면 간 최단거리가 아니다. 정점 일치만으로 제작 이력이나 웨이트 대칭은 증명되지 않는다.
- `patchReview`는 지정 중심에서 가장 가까운 면 중심을 시작으로 공유 변을 통해 인접한 면 중심까지의 경로를 누적한다. m 단위 반경은 공간상 구의 반지름과 다르다. 원래 열린 경계와 비다양체 변에 닿은 정점을 보호한다. `diskCandidate`는 경계 한 개와 오일러 특성 1 등 초기 조건만 뜻한다. UV, 스킨, 변형과 교차 안전은 별도 검사한다. 면을 삭제하지 않는다.

## 절제 후 재접합 선택 기준

- 기존 연결과 밀도가 충분하면 `sectionScale` 또는 `displaceVertices`로 먼저 변형한다. 최소 한쪽에서 중심과 외곽을 고정한다.
- 방사형 주름이 반복되거나 콧방울·귓바퀴를 만들 면 흐름이 부족할 때만 경계 고정 교체 후보를 만든다. 같은 원화, 카메라, 조명, 작업 범위에서 수정 시간·재시도 횟수·윤곽과 곡률·동작 오류를 비교한다. 비교 전에는 교체가 빠르다고 단정하지 않는다.
- [Maya Bridge](https://help.autodesk.com/cloudhelp/2025/ENU/Maya-Modeling/files/GUID-37DF6F1C-49F2-48C2-889C-ED0337E88307.htm)를 참고해 원래 테두리의 순서와 정점 위치를 고정하고 새 외곽의 변 수와 시작점·진행 방향을 맞춘다. 두 경계가 떨어져 있으면 브리지, 일치하면 동일 인덱스로 용접한다. 홀수 경계를 순수 사각형 패치로 메우려면 경계 재설계가 필요하다.
- [ZBrush DynaMesh](https://help.maxon.net/zbr/en-us/Content/html/zbrushcore/reference-guide/tool/geometry/geometry.html)의 결합·구멍 메우기는 정적 조형 후보에서 검토한다. 리깅된 원본의 눈구멍까지 일괄 봉합하지 않는다. [Maya Transfer Attributes](https://help.autodesk.com/view/MAYAUL/2026/ENU/?guid=GUID-76D5F064-C5A1-4310-B72A-788AB5C9A25B)처럼 공간 대응으로 UV·색을 옮기는 경우 이음매와 안팎 표면을 분리한다. 웨이트는 원본 삼각형에서 별도 보간·정규화하고 표정 모프를 재구축할 수 없으면 교체를 보류한다.
- 저장 전 경계 바깥 정점 불변, 새 열린 변·뒤집힌 면·자기 교차·추가 관통, 좌우 대칭, 8방향 평균 95% 하한, 부위별 원화 차이와 전체 동작을 확인한다. 실험은 같은 프로젝트의 미리보기에서 시작한다.

## MCP 작업 순서

1. 단일 부위에서 좌우 정점 대응이 유일한지 확인한다. `otherFaces` 중 역방향은 `reversedFaces`에 따로 센다. `{"operation":"alignMirrorFaces","part":0,"sourceSign":1}`은 +X를 기준으로 반대편 삼각형 대각선과 감김을 맞춘다. 중심을 가로지르는 면, 임의 연결 차이, 불명확한 대응은 중단한다. 기준 쪽의 바깥 방향은 법선 화면에서도 확인한다.
2. 교정으로 면 번호가 바뀔 수 있다. 교정 후 미리보기의 `view`에 `{"part":0,"patchReview":{"center":[0,1.34,0.112],"radius":0.015,"draft":true}}`를 전달한다. 원래 열린 경계에 닿으면 범위를 줄인다. 초안은 최대 1500면이다.
3. 반환된 `patchReview.draft`를 기존 편집 뒤에 추가한다. `replacePatch`의 `faceIndices`와 `rim`은 그대로 둔다. `triangles`는 테두리를 먼저 두고 삽입점을 이어 붙인 국소 번호다. 삽입점마다 원래 면 번호 `anchorFaces`, 해당 세 정점의 보간 계수 `barycentric`, 바인드 월드 변위 `offsets`를 지정한다. 변위는 점당 최대 0.05m다. UV·색·스킨을 이전하며 4개를 넘는 유효 본, 모프와 미지원 속성은 거절한다. 교체 뒤 정점 번호를 다시 조회한다.
4. 관절의 국소 압축은 `{"operation":"smoothSkin","part":3,"center":[0.14,1.18,-0.03],"radius":0.082,"iterations":48}`처럼 별도 후보로 시험한다. 좌우 X 대칭 범위에서 인접 웨이트를 확산하고 상위 4개를 정규화한다. 영역 내 다른 관절에도 영향이 갈 수 있다. 1~128회 범위에서 작은 값부터 시험한다. 모든 동작에서 압축·신장 극값, 영향 면 수, 체적, 자기 교차와 부품 접촉을 함께 기록한다.
5. 원본 해시를 고정한 `studio-preview-geometry`에서 검사하고, 비교 근거가 있는 후보만 [저장 절차](surface-tools.md)에 따라 같은 프로젝트에 추가한다. 실패하면 원본을 유지하고 요청과 경계를 다시 확인한다. 실루엣 평균 95%는 하한이며 귀·코·눈꺼풀·어깨를 별도로 판단한다.

### 몸을 고정한 안면 조형

원화와 카메라를 고정한 뒤 두상 영역의 목 포함 범위와 가시 기준점을 먼저 기록한다. 눈꺼풀 개구 중심과 동공을 구분한다. 골격 → 하악각·턱끝 → 코 → 입 → 안와·눈꺼풀 → 귀 순으로 원화 픽셀 단위의 부위별 오차를 대조한다. 평균 개선과 함께 악화된 부위도 남긴다.

입을 절개할 때 외곽 링을 보존하고 상하 입술 안쪽을 구강 벽까지 연장해 양 입꼬리에서 잇는다. 중앙 수직 단면과 입술 수평 단면에서 두께와 깊이를 확인한다. 삭제 후 정점 번호를 다시 매핑하고 입 중심은 대응하는 상하 경계의 중점으로 측정한다. 목 접합부의 대응 좌표, 양쪽 눈꺼풀과 안구 접촉 깊이, 경계 수, 대칭 연결과 자기 교차를 단계마다 확인한다.

## 부위 체크포인트와 보호 영역

- 동일 프로젝트의 등록 리비전에서 studio-inspect-surface에 part와 regionSnapshot을 지정한다. 영역은 바인드 월드 미터 좌표의 [[최소X,최소Y,최소Z],[최대X,최대Y,최대Z]]다. 반환된 regionSnapshot을 원본 revision, sourceHash, part와 함께 보관한다. 스냅샷은 위치·법선과 연결 확인용 해시를 담고 색·스킨은 대상에 유지한다.
- studio-preview-geometry에서 대상 sourceHash와 단일 edits 항목을 사용한다. operation은 regionTransfer, part는 대상 번호, regionSnapshot은 보관한 객체다. mode는 정점 순서와 면이 같을 때 restore, 동일 좌표계에서 연결이 다르면 project다. project는 3mm 이내의 최근접 정점 중 법선 내적 0.75 이상만 사용한다. 경계 3mm에서 감쇠하며 strength는 0 초과 1 이하다. 얇은 접힘은 반대 면과 오대응할 수 있으므로 단면 검수를 생략하지 않는다.
- +X 영역만 저장한 대칭 모델은 mirrorOffsets를 true로 지정한다. edit 안의 regionLocks는 보호할 상자 배열이다. 단일 연산에만 적용되므로 매번 전달한다. 위치와 연결 보존을 검사하며 채색 잠금은 제공하지 않는다. 절개가 필요하면 별도 replacePatch 검수를 거친다.
- 임시 후보의 steps, topology.matched 및 skipped, 자기 교차, 부품 관통, 양쪽 귀와 보호 영역을 확인한다. 8방향 원화와 무채색 비교에서 퇴행이 없고 실제 개선이 확인된 후보만 candidateHash로 적용한다. 등록되지 않은 검수 GLB는 로컬 surface.preview로 비교하고 등록 리비전 번호와 혼용하지 않는다.

## 생성 좌표와 구조선 편집

기존 MCP가 호출하는 studio-inspect-surface와 studio-preview-geometry에 다음 필드를 넣는다. 좌표는 바인드 월드 m이며 정점 번호는 part 내부에서만 유효하다.

| 기능 | 입력과 결과 |
|---|---|
| regionCorrespondence | inspect에 제어점 번호 배열을 주면 indices와 positions를 받는다. 해부학적 대응 순서를 직접 확인하고 대상 번호에 목표 위치를 연결한다. |
| geodesicMask | inspect에 seeds 배열과 radius를 가진 객체를 준다. 메시 변을 따른 최단 거리와 indices를 반환한다. |
| featureCurve | inspect에 2~32개 제어점 번호를 주면 연결된 최단 경로를 돌려준다. 편집할 경로의 목표점을 골라 regionCorrespondence로 전달한다. |
| regionParametricTransfer | regionTransfer의 mode를 parametric으로 지정하고 regionChart를 함께 전달한다. |
| surfaceProject | regionTransfer의 mode를 surfaceProject로 지정한다. triangles가 포함된 새 스냅샷이 필요하다. 법선 양방향 3mm 내에서 여러 층이 검출되면 제외한다. |
| transferConfidence | surfaceProject의 steps[].topology.transferConfidence에서 채택한 indices와 scores, 여러 층의 교차로 제외한 개수 ambiguous를 본다. 점수는 거리 감쇠와 법선 내적의 곱이며 정확도 확률이 아니다. |
| boundaryBlend | 단일 edit의 operation에 지정한다. regionCorrespondence와 radius로 제어점 사이 변위를 조화 보간한다. |
| arapDeform | 같은 입력에 iterations 1~20을 추가한다. 균일 가중치로 국소 회전과 위치를 번갈아 계산한다. |

regionChart에 원본과 대상의 topology_key를 sourceTopology와 targetTopology로 저장한다. grid는 원본 정점 번호의 직사각 격자, targets는 대상 번호, samples는 같은 순서의 격자 내부 실수 [행, 열], box는 대상 편집 범위다. 격자 정점을 모두 포함한 원본 regionSnapshot을 사용한다. 생성 시 정점 재번호화 결과까지 반영한 뒤 원래 생성본의 정점 위치와 면 연결을 재현해 확인한다. 원래 생성 시 추가된 조형 변위는 이전 형상 이식에 중복 적용하지 않는다.

두 변형 연산의 radius는 핸들로부터 메시 변을 따라 잰 거리다. 경계 밖은 고정한다. 자유 정점은 최대 2만 개다. 접힌 면의 잘못된 대응을 막으려면 구조선을 부위별로 분리하고 조형 전후의 단면과 보호 영역을 대조한다. 같은 strength라도 법선 투영과 3축 보간의 실제 이동량은 다르므로 maxMove를 함께 기록한다.

### 패스 높이 조절

Maxon [Curve Mode](https://help.maxon.net/zbr/en-us/Content/html/user-guide/3d-modeling/sculpting/sculpting-brushes/strokes/curve-mode/curve-mode.html)와 [Curve Modifiers](https://help.maxon.net/zbr/en-us/Content/html/reference-guide/stroke/curve-modifiers/curve-modifiers.html)의 경로 재편집과 강도·크기 변화 방식을 참고했다. 여기서는 메시 변을 따라 제어점을 연결한다. 경로를 옮길 때 같은 원본에서 다시 계산한다.

1. 편집 가능한 모델은 `studio-inspect-surface`의 `featureCurve`로 정점 순서를 확인한다. 2~32개의 중복 없는 제어점을 사용한다. 되돌아가거나 교차하면 경로를 나눈다.
2. `studio-preview-geometry`의 단독 edits 항목에 `operation: pathHeight`, part, featureCurve, heights, radii를 넣는다. 양수는 법선 방향, 음수는 반대 방향이다. 높이와 양의 반경은 제어점마다 하나씩 미터로 쓴다. 양끝 높이를 0으로 두면 끝점이 고정된다. 호 길이로 높이와 반경을 선형 보간하고 표면 거리에 따라 부드럽게 감쇠한다. 인접한 다른 메시로 번지지 않는다. 필요하면 regionLocks와 mirrorOffsets를 지정한다.
3. candidateBatch로 같은 경로·반경의 높이 후보를 비교하면 계산을 재사용한다. 채택 전 전체 미리보기에서 면 뒤집힘·충돌·대칭·실루엣을 확인한다. 기존 저장 절차를 유지한다.

r27.1 전용 검수본은 먼저 `studio-compare-contour-shape`에서 sourceHash를 읽는다. 다음은 r27.182에서만 유효한 MCP `execute_management_gateway_command` 예시다.

```json
{
  "service": "modeling-studio",
  "command": "studio-preview-path-height",
  "payload": {
    "project": "표준-마네킨-두상-정면적층",
    "reviewId": "head-profile-r27.182",
    "sourceHash": "dfb1a338622fac0d6a859f924ae85b0b175c1e7d4d98163c0585295d7886990a",
    "pathPreview": {
      "featureCurve": [50028,50317,56625,60227,60661],
      "heights": [0,0,-0.0004,-0.001,0],
      "radii": [0.004,0.006,0.012,0.012,0.008]
    }
  }
}
```

전용 명령은 +X 피부의 변위를 반대편에 복사하고 before·after에 각각 측면을 재정합해 반환한다. 이동량과 목 단면, 귀밑·턱·턱끝의 등고선을 함께 확인한다. 표정 타깃 이전, 자기 교차, 동작 관통과 8방향 검수는 수행하지 않는다. safeToApply는 항상 false이며 파일을 저장하지 않는다.

### 주변 높이 평탄화

전체 원화 깊이와 실제 단면에서 주변과 다른 패임·돌출을 찾는다. 하악각이나 이륜처럼 의도된 경계가 반경 안에 들어오면 반경을 줄이거나 정점을 잠근다. 표면을 따라 반경의 1~1.7배에 있는 띠에서 이차 곡면을 추정한다. 튀는 높이는 반복해서 가중치를 줄인다. 표본이 부족하거나 한쪽에 몰리면 중심을 옮긴다.

일반 모델은 `studio-preview-geometry`의 edit에 `operation: levelBrush`와 part를 넣는다. center는 바인드 월드 m, radius는 최대 0.1m, strength는 0 초과 1 이하, maxMove는 반경 이하이면서 최대 0.003m다. mode는 match로 양방향을 맞추거나 fill로 패임만, scrape로 돌출만 조절한다. 일반 연산은 지정한 쪽만 편집한다. locked는 고정 정점 번호다. 전체 미리보기와 저장 검증 절차를 따른다.

r27.1 정합 검수본의 전용 명령은 +X 피부에서 대칭 복사한다. 먼저 `studio-compare-contour-shape`의 sourceHash를 확인한다. 아래 입력은 r27.185 전용이다.

```json
{
  "service":"modeling-studio",
  "command":"studio-preview-level-brush",
  "payload":{
    "project":"표준-마네킨-두상-정면적층",
    "reviewId":"head-profile-r27.185",
    "sourceHash":"0470ed0a3eacd6dbcd534ae582de0a247247c9b2cfbc534c466047048da778a4",
    "levelBrush":{"center":[0.057463642209768295,0.7683455348014832,0.016508160158991814],"radius":0.009,"strength":0.75,"maxMove":0.001,"mode":"match"}
  }
}
```

heightFit의 중심 높이는 바깥 띠로 추정한 곡면에 비해 낮으면 음수, 높으면 양수다. 평균 절대 잔차는 편집한 쪽의 안쪽 정점 기준이다. before·after의 mandibleContrast, 등고선 방향과 곡률, 목 단면을 함께 확인한다. 전용 명령은 읽기 전용이다. 같은 payload를 JSON으로 보관하면 `scripts.head_profile_smooth --level-request`에 전달해 새 검수 후보를 만들 수 있다. 표정·관통·8방향 검수 후에만 등록한다.
