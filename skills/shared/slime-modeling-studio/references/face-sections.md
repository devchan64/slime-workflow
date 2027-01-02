# 안면 골격·단면과 부분 교체 판단

두상은 [두상 초안과 직접 조형](../../../../docs/modeling-studio/head-mesh-main.md)을 우선한다. 아래에서 원화 추정 깊이·등고선을 이용하는 두상 절차는 과거 실험 재현에 한정한다. 일반 조형은 원화와 실제 메시 단면을 사용한다.

## 화면 검수

모델 보기에서 **대칭 단면**을 사용한다. +X만 또는 −X만을 고르고 안쪽 보기를 누른다. 월드 X=0에서 시작하고 절단 위치를 0.1mm 단위로 이동한다. 중심선은 위치만 0으로, 전체는 양쪽 표시로 돌린다. 양쪽 안구가 Eye_L·Eye_R로 분리된 경우 해당 메시 중심을 지나는 단면으로 확대할 수 있다. 눈의 회전축이나 동공 위치를 자동으로 맞추는 기능은 아니다.

표준 재질의 주황은 뒷면, 청색은 안구 뒷면이다. 채워진 고체나 실제 조직 두께를 뜻하지 않는다. 단면에서 더블클릭하면 보이는 면으로 확대한다. 편집 정점을 고를 때는 전체로 돌린다. 단면은 장비와 골격, 원화 평가, GLB, 동작 출력에 적용하지 않는다.

[ZBrush Visibility](https://help.maxon.net/zbr/en-us/Content/html/reference-guide/tool/polymesh/visibility/visibility.html)와 [Blender Clipping Region](https://docs.blender.org/manual/en/5.0/editors/3dview/navigate/regions.html)의 가시성 제어를 참고했다. 구현은 [Three.js의 재질 클리핑](https://threejs.org/docs/pages/Material.html)을 사용하며 외부 조형 도구를 설치할 필요가 없다.

## 조형 방법 선택

1. **기본 도형을 이용한 골격 참고**. [표준 절차](production.md#두상-제작-표준-순서)의 기본형을 확인할 때 활용한다. [Loomis 방식의 두상 구성](https://www.proko.com/course-lesson/how-to-draw-the-head-from-any-angle/)처럼 구체의 측면을 잘라 관자면을 정하고 턱 덩어리를 연결한다. 머리 회전은 몸통과 따로 정합한다. 정후면을 보호하면서 측면에서 이마·미간·코끝·코밑·입술·턱끝의 관계를 확인한다. 양 사선에서 광대, 상악, 하악각과 턱 아래 전환을 확인한다. 실제 비율은 캐릭터 원화를 우선한다.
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

### 넓은 면의 평면 정리

턱선 재구성 직후의 메시와 고정 카메라를 비교 기준으로 남긴다. 투영 조형에서 큰 패임과 거짓 돌출을 바로잡은 뒤에도 등고선을 쌓은 흔적이나 부분 편집의 경계가 넓은 면에 남을 수 있다.

1. 원화와 단색 렌더에서 이마 앞면과 옆면, 관자놀이, 광대 아래 볼, 하악 옆면과 턱밑을 나눈다. 각 면의 주된 방향과 인접 면으로 넘어가는 위치를 표시한다. 광대 꼭짓점, 눈썹뼈·안와 테두리, 콧등, 귀 뿌리, 하악각과 턱끝, 턱과 목의 경계는 보호한다.
2. 면 내부를 가로·세로로 잘라 큰 곡률과 국소 요철을 구분한다. 넓고 완만한 구간은 주변의 정상 표면으로 기준 곡면을 잡고, 방향이 바뀌는 경계 양쪽은 따로 맞춘다. 볼의 볼륨과 이마의 둥근 흐름을 하나의 평면으로 누르지 않는다.
3. [주변 높이 평탄화](#주변-높이-평탄화)로 면 안쪽부터 낮은 강도로 정리한다. 솟은 띠는 scrape, 얕은 홈은 fill, 양쪽 잔물결은 match를 사용한다. 경계에 접근하면 반경과 강도를 줄인다. 대칭 피부는 대응 정점에 변위를 반사하고 고정한 구조선을 유지한다.
4. 같은 범위에서 편집 전후 단면과 곡률 렌더, 단색 음영을 비교한다. 잔굴곡이 줄면서 면의 기울기와 볼륨이 유지되는지 확인한다. 정후면·측면 실루엣과 측면 하악 등고선을 다시 대조한다. 턱선이 흐려지거나 볼이 꺼지고 면 사이에 새 단차가 생기면 해당 구획만 되돌린다.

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

### 귀 내부 조형 재현

전체 두상에서 정면 이륜 폭을 고정하고 측면 대이륜의 갈래, 이개강 바닥과 아래쪽 폭, 얼굴에서 이어지는 이주를 각각 확인한다. 앞 사선에서 이주가 이개강을 과도하게 가리는지 검수한다. 전체 실루엣이 같아도 이 항목은 달라질 수 있다. 원화와 동일 시점의 단색 렌더를 대조하고 실제 정점 이동 방향도 확인한다.

정면 적층 실험 전용 MCP `studio-replay-head`에서 `profileHelixSequence`는 head-profile-r27.236의 이륜 4단계를, `profileInnerEar`는 head-profile-r27.240의 내부 조형을 재현한다. 기본 amountMm은 각각 3이다. 미리보기에서는 reviewRevision과 previewHash를 생략한다. 두 단계의 파라미터 의미가 다르며 다른 두상에는 원본 좌표를 복사하지 않는다.

정면 적층 두상의 귀 안쪽이 밋밋해 보이면 선택 도구 `scripts.head_ear_light`로 같은 메시와 카메라의 단색 기본광, 환경광 차폐, 보조광을 비교한다. 전체 두상에서 계산하며 원화·실제 단면을 같이 본다. 조명에 따라 사라지는 음영 차이만으로 깊이를 늘리지 않는다. 이 도구의 귀 위치와 차폐 반경은 r27.242 기준이다.

### 두상 비례가 맞은 뒤의 국소 편집

원화와 같은 시점에서 외곽과 구조선 위치를 먼저 비교하고 단색 조명을 바꿔 확인한다. 등고선은 패임이나 변형이 의심될 때 보조로 사용한다. 평활화 전후의 최소 모서리 길이를 대조하고 등록 전에 반사 위치의 첫째·둘째 이웃 거리를 확인한다. 반사 오차가 작아도 여러 정점이 한 점에 겹치면 편집 강도를 낮춰 원본에서 다시 계산한다.

전체 두상에서 귀 후연을 다시 만들 때는 `studio-replay-head`의 `profileEarSequence`와 `resumeReviewId=head-profile-r27.244`를 사용한다. 표면 보정 4 mm, 정면 원화 정합과 후연 기본 후퇴 0.65 mm를 거쳐 마지막 평활 반경만 amountMm으로 지정한다(1~3 mm, 기본 1.5 mm). 중간 검수본을 만들지 않는다. 기본값으로 r27.248의 SHA-256을 재현했다. 개별 단계는 각각 r27.244, r27.245, r27.246의 고정 해시가 필요하다. earProfile은 측면 후연 24점만 측정하므로 귀 안쪽과 뒤 사선은 따로 검수한다.

r27.248 전체 두상에서 이개강 주변을 조형할 때는 studio-replay-head의 profileConcha를 사용한다. amountMm 기본값 3으로 r27.250을 재현한다. earSections의 Y 808·810 mm 이주와 바닥 높이 차이는 변형 확인용이다. 높이 차이가 커졌다고 원화 재현도가 좋아졌다고 판단하지 않는다. 단색 측면과 앞 사선의 하단 경계와 인접 면각도 확인한다.

profileConchaBase는 head-profile-r27.250에서 이개강 하단을 확장한다. 구조가 이동하면 고정점 earSections와 단면 극값 earLandmarks를 함께 본다. boundary가 참이면 탐색 구간 끝에 걸린 값이므로 위치를 확정하지 않는다. head_ear_surface_review.concha_shadow는 측면 Y 803~815 mm에서 Z −22~−6 mm 구간의 녹색 채널 최저점을 두 조명으로 대조한다. 원화 색이나 광원에 민감해 자동 조형 목표에서 제외한다.

profileTragus는 head-profile-r27.251에서 이주와 얼굴의 연결을 조정한다. amountMm은 한도이며 기본값은 4다. tragusProfile의 얼굴 대비 돌출과 기울기, earLandmarks의 바닥 대비 높이를 함께 확인한다. 연결 범위를 얼굴 앞쪽까지 넓히면 이주 앞에 홈이 생길 수 있어 높이별 실제 단면에서 역경사와 패임도 확인한다.

r27.248에서 대이륜과 이개강을 거쳐 이주를 조형할 때는 profileConchaSequence를 쓴다. amountMm은 마지막 이주 후퇴 한도다. tragusProfile.before와 earLandmarks.before는 r27.248 기준이다. 이주 단독 효과를 확인하려면 r27.251에서 profileTragus를 실행한다. 캐시는 프로세스 내 마지막 원본에만 적용된다.

### 등록된 두상 재검수와 시간 측정

기존 육안 판정의 sourceHash가 등록 GLB와 일치할 때만 다음 명령으로 검사를 재현한다. 새 조형본은 원화와 렌더를 보고 별도로 판정한다. Numba가 있는 모델링 환경에서 미사용 출력 경로를 지정한다.

```bash
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python -m scripts.head_complete_review "$project" "$camera" "$previous" "$review_id" "$judgement" "$out" --parallel
```

camera는 기준 카메라 폴더, previous는 동일 연결 구조의 비교 GLB 폴더다. --parallel은 동작 세 구간에서 각각 최대 4개 프로세스를 사용하고 연속 폐안과 렌더를 동시에 실행한다. 메모리가 부족하면 옵션을 생략한다. --benchmark는 별도 프로세스에서 두 경로를 차례로 실행하고 필수 파일 15개와 전체 출력 해시를 대조한다. 실패 시 benchmark.json을 성공 기록으로 사용하지 않는다. 동작만 재개할 때는 scripts.head_motion_audit의 --resume과 --concurrent를 함께 쓸 수 있다. 완료된 구간의 모델 해시가 다르면 재개하지 않는다.

r27.253의 턱 아래 접힘은 profileNeckTransition으로 복원한다. 이미 접힌 면은 원래 법선을 유지하는 평활만으로 펴지지 않는다. 아래로 향하는 것이 확인된 좁은 영역에서만 수평 투영 부호를 복원하고 좌우 대칭, 원본과 같은 면 집합의 neckAngles, 목 하단 neckBase, 표정 중 교차를 다시 확인한다. 다른 부위에 같은 투영 방향을 강제하지 않는다.

profileIrisTone은 r27.254에서 홍채 색 보정 반경만 바꾼다. pupilProjection은 눈꺼풀이나 반사광을 사용하지 않고 정면 기본 시선의 안구 중심에서 +Z 방향 구면 끝점을 투영한다. 원화 동공 중심은 수동 근사값이다. 정면과 양 사선의 오차가 다르면 카메라 정합, 원화 시선, 안구 중심과 가림을 따로 확인한다. 색 오차 개선을 동공 위치 개선으로 기록하지 않는다.

r27.255의 profileEyeSpacing은 각 안구의 외측 이동량을 지정하고 그 1.5배만큼 뒤로 옮긴다. 눈꺼풀의 중립 위치를 바꿀 때 감은 형태와 속눈썹 뿌리에도 같은 공간 변환을 적용한다. 원래 모프 변위만 더하면 폐안 틈이 생길 수 있다. 양쪽 사선의 동공 오차와 개안 IoU 외에 eyeReview.closed의 bareSamples, styledSamples를 모두 확인한다.

### 눈꺼풀 후보의 정면 우선 판정 (r27.258 이후)

정면을 먼저 대조한다. profileLidRefit의 lidTolerance는 정면 두 눈과 사선 1·7의 각 두 눈 순서로 개안, 눈앞머리, 아이라인 IoU 변화를 기록한다. 사선 하락이 각각 1.2, 4, 1%p 이내면 경고로 남긴다. 정면 하락만 review에 넣는다. 사선 허용폭 초과는 mappingRequired로 분리하며 미정합 점수는 후보 순위에 쓰지 않는다. 사선별 양 눈에서 각각 예비 기준점 8개씩의 평균 거리 오차가 감소하고 눈 영역에 매핑 접힘이 없을 때만 보조 근거로 쓴다. 판정 보류를 통과로 간주하지 않는다. 세 목록의 좌표는 0부터 시작하는 눈 번호와 지표 번호다. 이 값은 r27.256에서 탐색한 32개 조합에 대한 잠정 기준이다. 원점수와 기존 하락 목록을 보존하고 평균 실루엣 96%, 대칭, 폐안 및 관통 검사와 육안 등급은 별도로 유지한다.

profileLashRefit은 r27.257에서 속눈썹 뿌리와 눈앞머리를 고정하고 끝단만 양측 대칭으로 편집한다. 폐안 101단계에서 각 띠의 자기 교차를 검사하고 별도로 부품 간 관통을 확인한다. r27.258은 정면 개선에도 사선 7의 두 번째 눈이 1.91%p 하락해 재검토한다.

### 사선 윗속눈썹 오차 분리

정면만 무왜곡 기준이다. r27.1의 사선 1·7은 `python -m scripts.head_eye_camera 프로젝트 카메라자료 검수본 출력폴더`로 검사한다. 출력폴더는 미리 만든다. camera-eye.png의 열은 고정 투영, 두상 외곽 매핑, 외곽과 개안 경계 동시 매핑, 별도 기준점으로 검증한 매핑 순이다. 마지막 열은 검증 실패 시 원시 투영을 다시 표시한다. validation.accepted를 확인한다. 행은 사선 1 가까운 눈·먼 눈, 사선 7 먼 눈·가까운 눈 순서다. 주황은 원화에만, 청록은 모델에만 있는 영역이다. camera-eye.json에는 별도 카메라 탐색과 역매핑 제어점을 기록한다. 두 실험은 독립이며 국소 보정된 개안 점수는 정합에 사용했으므로 조형 등급에 쓰지 않는다. 비공·귀·입 등은 이 검사로 검증되지 않는다.

아래 눈꺼풀의 밝은 경계는 정면 원화 하단선의 안쪽 1px·바깥쪽 3px을 두 조명에서 측정하고 4배 재렌더로 확인한다. profileLowerRim은 r27.258의 눈꺼풀 정점색만 바꾸고 amountMm으로 눈꼬리 감쇠 폭을 정한다. 색 오차 개선을 형상 판정에 합산하지 않는다.

아래 눈꺼풀 곡률(profileLowerArc)과 윗아이라인(profileFrontLiner)은 독립 평가한다. 윗선은 정면 좌우 IoU와 눈앞머리를 각각 기록하고, 끝단만 조정한 경우와 윗눈꺼풀 회전을 함께 적용한 경우를 비교한다. 눈앞머리의 띠가 접히면 첫 구간 깊이 계수를 줄인 뒤 폐안 101단계와 두상 동작 검사를 반복한다. 사선 검증은 수정 전후 각각 실시한다.

### 정면 내안각

profileCanthus는 r27.261에서 눈앞머리 피부와 아래 경계만 편집한다. 코 쪽이 화면 오른쪽에 오도록 각 눈을 정규화한다. 가장 안쪽 열의 노출 중심과 바깥쪽 5px 단면의 상하 끝점을 연결한 화면상 각도를 원화와 대조한다. 이 수치는 실제 해부학적 각도나 다른 캐릭터의 목표값으로 쓰지 않는다. 끝점의 높이·가로 오차, 코 쪽 20% 개안 IoU, 윗속눈썹, 폐안 노출과 관통을 따로 기록한다. indentPx가 0이어도 사선으로 패인 부분을 놓칠 수 있으므로 4배 재렌더에서 위아래 접선을 확인한다.

profileLashDepth는 r27.262에서 정면 XY와 내안각을 유지하고 윗속눈썹 끝단 깊이만 조정한다. mappedLiner에서 수정 전후 매핑 제어점 일치와 두 눈 검증을 모두 확인한다. comparable이 false이면 사선 점수를 비교하지 않는다. 고정 매핑에서 좋아져도 해당 시점에 맞춘 결과이므로 독립적인 형상 검증을 대신하지 않는다.

profileCornerArc는 r27.263의 내안각 아래 경계에서 끝과 측정 단면 주변의 정점을 고정하고 기울기 변화를 줄인다. 정면 XY 최대 꺾임과 누적 각도를 함께 기록한다. 측정 범위 바깥으로 굴곡이 옮겨가지 않았는지 4배 확대와 폐안 검사로 확인한다.

사선 내안각은 scripts.head_canthus_projection으로 양 눈 코 쪽 두 열을 보정과 검증에서 제외하고 측정한다. 흰자 끝과 피부 접합점 투영은 따로 기록한다. 화면상 흰자 외곽의 각도는 눈꺼풀 접합각과 다를 수 있다. 피부·속눈썹 가림과 안구 투영 밖 누락을 구분하고, 고정 카메라에서 원본과 비교한다.

귀 조형이 반복될 때 scripts.head_ear_history로 고정 시점과 동일 정점 집합의 변위·꺾임·구조선을 함께 확인한다. r27.245에서 45도 초과 모서리가 0이었지만 후면 가로 주름이 늘었다. r27.265는 r27.240의 귀를 r27.264에 복원한 진단본이다. 정점 평활도나 명암으로 구조 손실을 판정하지 않는다.

### 복원 귀를 유지하는 내안각 검수

정면적층 프로젝트에서 `studio-replay-head`를 검수 번호 없이 호출한다. `studio-list`의 `profileStages`에서 시작 검수본과 범위를 읽는다.

- `profileInnerDepth`는 `head-profile-r27.265`의 윗눈꺼풀과 속눈썹 뿌리를 함께 당긴다. 기본 0.25mm로 r27.269를 재현한다. r27.267은 뿌리 대응 오류, r27.268은 개안 시 자기 교차로 제외한다.
- `profileSocketTrial`은 `head-profile-r27.269`의 안와와 안구 본을 함께 후퇴시키는 비교 실험이다. 기본 0.3mm의 r27.270은 독립 정합에서 개선이 재현되지 않아 보류한다.

미리보기에서 보호 정점 수와 속눈썹 양쪽 부착 및 개폐 21단계를 확인한다. 정면을 고정하고 내안각은 왜곡 제어점에서 제외한다. 고정 맵과 각 후보별 독립 정합을 비교한다. `requiresIndependentMapping`은 독립 정합을 요구하는 단계임을 표시한다. `cornerConsistency`가 있으면 고정 맵과 독립 맵을 이미 계산한 결과다. `oppositeCornerIndices`에 포함된 눈은 개선으로 판정하지 않는다. 원화 안쪽 20%의 상단·하단·끝 너머를 구분하고, 피부와 속눈썹 가림 및 안구 밖 영역을 따로 기록한다. 확장 동작 검사 전에는 통과로 판단하지 않는다.

## 전신에 정렬한 가람 얼굴 측면 검사

전신·두상 main 시트가 연결된 검수본에서 아래 요청을 MCP의 `execute_management_gateway_command`로 보낸다. `sideProfile`은 읽기 전용이며 표정 검사와 별도로 호출한다.

```json
{"service":"modeling-studio","command":"studio-inspect-face","payload":{"project":"가람-중성형-A포즈","reviewId":"r27.14","sideProfile":{"compareReviewId":"r27.13","settings":{"body":0,"head":42,"lines":80,"horizontal":0,"vertical":0,"scale":100}}}}
```

- 단일 검수는 `sideProfile: {}`을 쓴다. `studio-list`의 기능 조회에서 `faceInspection.sideProfile`로 허용 범위를 읽는다. 전신 정렬은 고정하고 두상 앞뒤·상하를 mm, 배율과 각 레이어 불투명도를 % 정수로 지정한다.
- `result.current.viewPath`를 8770에서 열면 같은 설정으로 두상 측면을 볼 수 있다. `sourceHash`와 `referenceHashes`를 확인한 뒤 `regions`에서 부위별 평균 절대 오차와 최대 오차 지점을 읽는다. 양의 `improvementMm`은 이전 검수본보다 평균 오차가 줄었다는 뜻이다.
- `guideRows`는 이목구비 높이에서 본 가장 앞쪽 외곽이다. `moveZMm`이 양수면 앞쪽, 음수면 뒤쪽이 원화 방향이다. 눈꺼풀 자체의 깊이나 정점별 변위로 해석하지 않는다. `includeSamples: true`로 480px 가이드 좌표의 155~407행 전체를 받을 수 있다. 턱끝 아래 경계, 귀, 내부 구조와 사선은 별도로 확인한다.

### 두상 측면 실루엣

`current.headSilhouette.iou`는 전신 기준 배치를 고정한 두상 투영 면적의 교집합/합집합이다. 두상 원화의 뒷목에서 턱밑까지 같은 절단선(`neckCut`)을 적용한다. 위치·배율을 조정한 앞선 검사와 분리하며, 기존 등록 점수는 유지한다. `headIoUChange`에 100을 곱하면 이전 대비 변화량(%p)이다.

`maxDistanceMm`은 정수리·뒤통수·얼굴 앞선·턱선 구간에서 양방향 최근접 외곽 거리의 최댓값이다. 공통 절단선은 거리 계산에서 제외한다. 구간은 두상 칸의 픽셀 좌표로 나누므로 해부학적 경계와 차이가 있을 수 있다. `studio-file`의 `headSilhouette.differencePng`에서 빨간 돌출부와 파란 부족부를 함께 확인한다. 이 지표로 귀 내부나 눈꺼풀 깊이를 판정하지 않는다.

### 정수리·뒤통수 보정 검수

측면 가이드는 회전 중에도 같은 배율로 표시한다. 사선에서 참고용 표시가 뜨면 두상 측면 보기로 돌아와 판정한다. 원화가 카메라 회전에 맞춰 다른 시점으로 바뀌지는 않는다.

등록 시 `crownBaseline`에 비교할 검수본 ID를 지정하면 검수 화면에 전후 수치가 표시된다. MCP에서는 `sideProfile.compareReviewId`로 비교 기준을 지정한다. 정수리·뒤통수 작업의 `crownReview.passed`는 두상 IoU가 높아지고 정수리와 뒤통수 최대 오차가 각각 원화 1픽셀 이내이며 네 구간 모두 최대 오차가 커지지 않은 경우에만 참이다. 누락된 구간은 보류한다. 이 기준은 측면 보정만 평가한다.

### 가람 두상 유지 기준

후속 조형은 고정 배치에서 `current.headSilhouette.retention`을 먼저 확인한다. 기준은 r27.15의 GLB 해시와 측정값이며 `side_profile.json`의 `retention`에 고정한다. 기준과 같은 IoU와 구간별 최대 거리는 허용한다. 일치도가 낮아지거나 정수리·뒤통수·얼굴 앞선·턱선 중 한 곳이라도 오차가 커지거나 누락되면 보류한다. 표시 자릿수로 반올림하기 전의 수치를 비교한다. `compareReviewId`를 바꿔도 유지 기준은 바뀌지 않는다. 정수리·뒤통수 보정의 개선 판정은 별도로 확인한다.

### 턱각과 목 사이의 표면 경계

가람 중립 검수본의 `studio-inspect-face` 응답에서 `current.headSilhouette.jawBoundary`를 확인한다. 고정된 월드 Z 0~38mm에서 2mm 간격으로 좌우 표면을 따로 읽는다. Y 1428~1492mm 범위에서 위아래 6mm 사이의 폭 감소율이 가장 큰 높이를 추정한다. 빈 표본, 약한 변화, 경쟁하는 봉우리와 탐색 끝점은 미측정이다. 원화는 추정 후에만 대조한다.

음영 진입부를 수동 표시한 원화와 −X 표면의 높이 차이, 양쪽 표면 높이 차이를 구분한다. 20개 단면에서 양쪽 모두 검출되고 인접 높이 변화가 6mm 이하이며 원화 대비 평균 2mm, 최대 4mm, 좌우 최대 2mm 이내를 잠정 기준으로 둔다. 가람용 경험값이므로 정면과 양쪽 사선 확인을 병행한다. 골격 위치나 얼굴 외곽 IoU와 별개의 결과다.

`samples`의 `negativeAnchor`와 `positiveAnchor`는 장비를 제외한 월드 메시의 삼각형 번호, 세 꼭짓점의 가중치, 월드 위치(mm)다. 동일한 정점 순서와 삼각형 연결에서만 가중치를 다시 사용한다. 리깅 시 턱 회전축과 피부 기준점을 분리한다. 참고 자료는 [MetaHuman 관절 구분](https://dev.epicgames.com/documentation/en-us/metahuman/metahuman-dna-rig-definition-and-rig-operation), [SMPL-X 표면 기준점](https://github.com/vchoutas/smplx/blob/main/smplx/lbs.py), [FLAME 관절과 보정 변형](https://flame.is.tue.mpg.de/)이다.

### 가람 통합 메시 하악 바인딩과 턱선 재현

1. `studio-list`의 `faceInspection.jawReplay`에서 원본과 회전 범위를 확인한다. 아래 요청은 `execute_management_gateway_command` 미리보기다. 등록된 r27.16의 GLB 해시와 두 시트 해시가 일치해야 한다. 다른 체형에 같은 월드 좌표나 가중치를 적용하지 않는다.

```json
{"service":"modeling-studio","command":"studio-replay-head","payload":{"project":"가람-중성형-A포즈","stage":"garamJaw"}}
```

2. 중립 단면에서 턱각과 턱밑의 높이 변화를 완화하고 정면 폭을 확인한다. Head 아래 Jaw, 그 아래 Chin과 JawAngle_L/R을 추가한다. 기존 Head 지분을 분배한 뒤 정점당 영향 본을 네 개로 제한한다. 피부 표면 위치는 스킨 변형 후 삼각형의 세 꼭짓점에 기준 가중치를 적용해 추적한다. 턱 본의 원점을 표면점으로 사용하지 않는다.
3. `headSilhouette.retention.passed`, `headSilhouette.jawBoundary.passed`, `jawRig.passed`와 `reversedFaces=0`을 확인한다. 좌우 20쌍이 모두 검출되고 40개 기준점이 회전할 때 이동해야 한다. 네 본별 영향 정점 수, 중립 오차 0.001mm 미만, 0~4° 매 1°의 면 방향을 확인한다. 시선과 표정 → 턱 회전에서 정면·전사선·측면을 비교하고 중립으로 복귀한다. 닫힌 입의 변형 시험이며 입술 절개, 구강 내부, 발음 동작이나 연속 회전의 무관통은 검증하지 않는다.
4. 새 검수본이 필요할 때만 같은 payload에 사용하지 않은 `reviewRevision`을 명시한다. 기존 번호는 덮어쓰지 않는다. 응답 유실 시 검수 목록과 모델 해시를 먼저 확인한다. 미리보기와 저장 응답의 `candidateHash` 및 재조회한 `sourceHash`를 대조한다. 결과를 확인할 때는 아래 예시의 reviewId를 저장한 번호로 바꾼다.

```json
{"service":"modeling-studio","command":"studio-inspect-face","payload":{"project":"가람-중성형-A포즈","reviewId":"r27.17","sideProfile":{"compareReviewId":"r27.16"}}}
```

r27.17 실측에서 외곽 IoU는 두 버전 모두 99.797%였다. 내부 선의 좌우 검출은 18쌍에서 20쌍으로 늘었고 원화와의 평균 높이 차이는 6.14mm에서 1.10mm, 최대는 10.18mm에서 3.53mm로 줄었다. 이전 값은 측정 가능한 19개 단면의 집계다. 좌우 최대 차이는 2mm로 허용 상한에 닿았다. 후속 작업에서는 검출 수와 좌우 차이를 함께 보고 같은 20쌍을 유지한다. 정수리 보정 전용 `crownReview`는 IoU 상승이 필수여서 동점인 턱 조형의 합격 기준으로 쓰지 않는다.

### 가람 후면 목 접합부 다중 등고선 실험

정후면 보정 캐시 r27.6과 후면 원화의 상대 깊이 해시를 먼저 확인한다. 프로젝트의 `experiments/multi-contours-r27.1/multi.py`와 `samples.csv`가 초기 비교 자료다. 402행 양쪽 목 경계에서 안팎 4px 간격으로 7개씩 추적한다. 동일 위치를 지나는 원화와 모델 각각의 등고선을 비교하며, 서로 다른 깊이 단위를 직접 빼지 않는다. 시작점을 좌우 1·2px 이동해 반복한다.

360–402행에서 선별 평균 수평 거리의 중앙값은 r27.17 3.63mm, r27.18 2.12mm였다. 원화 선 위 모델 깊이 표준편차의 중앙값은 4.33mm에서 3.73mm로 줄었다. 반면 기준선의 최대 인접 행 깊이차는 좌우 3.01·2.63mm에서 5.61·11.10mm로 증가했다. 가려진 표면의 전환인지 단면과 삼각형을 확인한 뒤 조형한다.

실험 목표는 위치 오차 2mm 이하, 깊이 표준편차 3mm 이하, 300행 도달률 90% 이상, 유효 표본률 95% 이상이다. 원화는 14개 모두 도달했지만 모델은 각각 0개와 1개였다. 등고선 종료와 표면 단절을 구분하고 관측 불가 구간을 외삽하지 않는다. 자동 합격 기준으로 사용하기 전 좌우 기준선과 표본 누락을 별도 검토한다.

후속 검수본 r27.19는 r27.18의 턱과 맞닿는 면을 고정하고 귀 뒤쪽과 뒷목 바깥쪽을 최대 1.73mm 이동했다. `experiments/multi-contours-r27.2`에 두 후보의 동일 조건 비교표와 140개 표본을 보존한다. 기준 402행에서 602/602개 위치가 대응했다. 위치 오차 중앙값 1.63mm, 깊이 표준편차 중앙값 2.77mm, 기준선 좌우 최대 인접 행 깊이차 2.31·5.07mm다. 300행 도달은 2/14로 보류한다. 전체 14개 선의 최대 인접 행 깊이차 중앙값은 1.19→1.20mm였다. 별도 404행에서 1px 안쪽으로 옮겨 측정한 깊이 표준편차 중앙값은 3.62→3.66mm로 증가했다. 표면 가림 전환 구간의 최대값과 이웃 등고선을 함께 확인하고 기준선 하나에만 맞추지 않는다.
