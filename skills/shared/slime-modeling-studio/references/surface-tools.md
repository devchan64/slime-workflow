# 인체 메시 표면 편집

워크플로 루트에서 실행한다. 통합 MCP의 `list_management_gateway_commands`로 `modeling-studio`를 조회하고 `execute_management_gateway_command`에 service, command, payload를 전달한다. 명령 목록이 오래됐으면 다른 세션을 종료하지 말고 다음 예시로 이 체크아웃의 stdio 연결을 새로 연다. 게이트웨이 기동과 재시작은 별도 승인 범위를 따른다.

```bash
PYTHONPATH=.:skills/shared/slime-modeling-studio/scripts .local/hermes-mcp/bin/python - <<'PY'
import asyncio
from studio_session import studio_session

async def check():
    async with studio_session() as (commands, run):
        print(commands)
        project = "표준-마네킨-기본도형-표면개선"
        source = dict(project=project, revision=3)
        view = dict(part=10, pair=11, yaw=160, limit=40, center=[.165,1.098,-.045], radius=.036)
        before = await run("studio-inspect-surface", dict(**source, **view))
        edits = [
            dict(operation="fill", part=10, center=view["center"], radius=.022, strength=.3, maxMove=.0006),
            dict(operation="mirrorPair", part=10, pair=11),
        ]
        preview = await run("studio-preview-geometry", dict(**source, sourceHash=before["sourceHash"], edits=edits, view=view))
        print(preview["steps"], preview["candidateHash"], preview["view"]["mirrorMax"])
asyncio.run(check())
PY
```

## 조형 순서

1. `studio-read`에서 최신 revision, files.model, files.reference, structure.parts를 기록한다. part는 부위 배열의 0 기반 번호다. 월드 X=0, 바인드 자세, 미터 단위다. 정적 메시를 우선한다. 스킨 변형 상태와 애니메이션은 별도 검수한다.
2. `studio-inspect-surface`에서 boundary(경계 엣지), winding(방향 오류), nonManifold(세 면 이상 공유), badFaces(중복·퇴화), mirrorMax(양방향 최근접 반사 거리 최댓값)를 확인한다. pair 생략 시 자기 대칭을 검사한다. 눈꺼풀처럼 의도한 개구부는 유지한다.
3. yaw(도)를 주면 png에 곡률과 직교 깊이를 좌우로 붙여 base64로 반환한다. center와 radius로 확대 범위를 고정한다. 빨강은 양수, 파랑은 음수다. 법선 방향에 의존하며 limit(기본 80/m)에서 포화된다. 엣지 방향의 법선 변화를 평균한 근사치다. 깊이는 밝을수록 카메라에 가깝다. 전후에 같은 view를 쓴다.
4. `studio-preview-geometry`에서 아래 연산을 순서대로 1~16개 적용한다. 원본은 바뀌지 않는다. view는 선택 입력이다. changedP95는 이동한 정점에서 측정한 절대 곡률의 95백분위다. 연산별로 이동 정점 집합이 다르면 같은 영역에서 다시 비교한다. 곡률 감소만으로 채택하지 않는다.
5. 원화와 고정한 8방향 카메라, 깊이, 관절과 경계의 변화를 검수한다. 저장은 `studio-apply-geometry`에 project, base(미리 본 revision), sourceHash, 동일 edits, candidateHash, 고유 requestId(영숫자와 붙임표 권장, 64자 이내)를 보낸다. revision과 view는 제외한다. 응답 유실 시 이력을 확인한 뒤 완전히 같은 요청만 재시도한다. 기준이 바뀌면 다시 검수한다. 저장 후 files.model과 미리 본 modelHash가 같은지 확인한다.

## 연산 선택

- `mirror`는 sourceSign 1 또는 -1 쪽을 남기고 중심선을 공유한다. 로컬과 월드 X축이 일치해야 한다. `mirrorPair`는 지정한 반대 부품 pair **전체**를 반사본으로 교체한다. 상대 부위의 별도 조형이 사라지므로 대응을 먼저 확인한다. 머리카락과 비대칭 장비에 사용하지 않는다.
- `fill`(홈), `scrape`(돌출), `match`(양방향)는 연결 거리 radius~1.7배의 기준 띠로 2차 곡면을 맞춘다. `fair`는 이웃 평균, `relax`는 접평면 방향으로 한 번 이동한다. center, radius, maxMove를 주고 strength는 0 초과 1 이하로 둔다. 기본 0.5다. 열린 경계와 locked 정점 번호를 제외한다. 반대면을 피하도록 시작점 법선을 확인한다.
- `clean`은 해당 부위 전체에서 중복·퇴화 면을 제거한다. 자동 구멍 메우기나 UV 용접은 하지 않는다. `split`과 `collapse`는 center, radius 안에서 edgeLength보다 길거나 짧은 내부 엣지를 한 패스씩 분할·축소한다. `flip`은 거의 같은 평면에서 더 짧은 대각선으로 바꾼다. 재구성 및 쌍 복사는 위치·법선만 있는 정적 부위에 사용한다. 정점 번호 변경 후 마스크를 다시 만든다. 연결 변경 연산은 기존 사각형과 루프 정보를 지우므로 연결을 먼저 정리한다.

## 사각형 자동 리토폴로지와 자기 교차

1. `studio-inspect-surface`의 selfIntersections.count와 examples(최대 12쌍)를 기록한다. faces는 해당 부위의 0 기반 삼각형 번호, center는 두 삼각형 중심의 평균 위치다. 교차점 자체를 의미하지 않는다. 동일 부위 내부의 분리된 껍질, 공면 중첩, 인접하지 않은 접촉도 검사한다. 정상 공유 변·점은 제외한다. 다른 부위와의 교차·내포는 partContacts에서 확인하고 애니메이션 중 충돌은 별도 검수한다. 정점이 분리된 UV 이음새 접촉과 미세한 교차는 오차 가능성이 있어 확대 확인한다.
2. 기존 미리보기의 edits에 아래 중 하나를 넣는다. 부위 번호는 structure.parts에서 다시 선택한다.

```json
[{"operation":"quadRetopo","mode":"pair","part":3,"maxAngle":25}]
```

- 기본 pair는 공유 변의 방향이 반대이고 볼록한 두 삼각형을 묶는다. maxAngle은 두 면 법선 사이의 최대 각도(0~60도)다. 각도와 변 길이를 평가하고 고립 삼각형을 줄이도록 인접 쌍을 재배치한다. 원래 정점·대각선은 보존한다. steps[].topology에서 quads, remaining, coverage를 비교한다. coverage는 GLB 렌더 삼각형 중 사각형에 포함된 비율이다.
- full은 삼각형마다 변 중점과 면 중심으로 사각형 세 개를 만든다. 공유 변 중점은 하나만 만든다. 위치와 법선만 있는 정적 부위에 사용한다. 렌더 삼각형이 6배가 되므로 파일 크기와 부위당 50만 삼각형 제한을 확인한다. 전신 변환보다 필요한 부위부터 시험한다. 두 방식 모두 눈·입·관절의 해부학적 루프를 자동 설계하지 않는다.
3. 미리보기 마지막에 수정한 부위별 selfIntersections와 safeToApply를 확인한다. 형상이 변경된 부위에 교차가 남으면 저장이 거절된다. 정점과 면이 원본과 동일한 경우에는 unchanged로 기존 교차를 보고한다. 이를 무결점으로 판정하지 않는다. 구멍·뒤집힘과 자기 교차를 확인하고 같은 카메라의 원화 실루엣, 사광, 깊이, 관절 굽힘을 별도로 비교한다.
4. GLB는 기존 삼각형 렌더링을 유지하고 primitive.extras.studioQuadTopology에 사각형 정점과 pair의 대응 면을 기록한다. 연결을 변경하면 사각형 정보를 다시 생성한다. 사각형 편집용 OBJ가 필요하면 워크플로 루트의 가상환경에서 아래 코드를 사용한다. source와 target은 검증한 GLB와 새 OBJ의 Path 객체다. OBJ에는 형상만 포함된다.

```python
import sys
sys.path.insert(0, "skills/shared/slime-modeling-studio/scripts")
from quad_obj import write_quad_obj
with target.open("x", encoding="utf-8") as stream:
    write_quad_obj(source.read_bytes(), stream)
```

## 부품 간 관통과 해부학적 루프

1. `studio-inspect-surface`에서 part와 allParts=true를 주면 partContacts만 전신 부품 쌍으로 확장된다. 자기 교차·곡률은 지정 부위 결과다. parts는 부위 배열 번호 두 개, faces는 예시 면 번호다. crossing은 양쪽 면이 상대 평면을 가로지른 경우, contact는 경계 접촉·공면 겹침 등 나머지 표면 교차, contained는 표면 교차 없이 닫힌 외피 안에서 대표점이 검출된 경우다. 대표점 검사는 여러 껍질이 섞인 메시에서 일부 내포를 놓칠 수 있다. 접선이나 변 위에서만 만나는 교차는 확대 검수한다.
2. `studio-preview-geometry`의 partContacts.before와 after는 수정 부위가 포함된 쌍만 반환한다. newPenetrations에 새 crossing 또는 contained 쌍이 있으면 저장이 거절된다. 기존 쌍의 악화는 자동 차단하지 않는다. hits는 면 쌍의 개수이므로 밀도가 다른 후보의 관통 깊이를 뜻하지 않는다. 안구와 안와, 관절구처럼 결합한 부품도 숨기지 않는다.
3. 정자세에서 좌우로 독립된 팔다리가 X=0을 넘으면 양쪽에 각각 separateMidline을 미리 본다. gap은 목표 최소 간격, blend는 압축 전환 폭, maxMove는 이동 상한이다. 모두 m 단위다. 몸통, 의도적으로 이어진 중심선, 다리를 꼰 자세에 사용하지 않는다. 아래 번호는 표면개선 마네킨 r3에만 해당한다.

```json
[
  {"operation":"separateMidline","part":4,"gap":0.0002,"blend":0.003,"maxMove":0.012},
  {"operation":"separateMidline","part":5,"gap":0.0002,"blend":0.003,"maxMove":0.012},
  {"operation":"anatomyLoops","part":4},
  {"operation":"anatomyLoops","part":5}
]
```

4. anatomyLoops는 위치와 법선만 있는 정적 부위에 적용한다. 이름에서 좌우 접미사를 제외해 trunk, upperarm, forearm, thigh, shin, upperarmjoint, thighjoint를 선택한다. 이름이 다르면 profile로 지정한다. 가로로 뻗은 부위나 대응 부품을 찾지 못한 관절은 start와 end에 근위·원위 월드 좌표를 각각 [x,y,z]로 입력한다. 두 점은 부위 양 끝으로 잡는다.
5. 근복은 굵기와 앞면 돌출을 바탕으로 경계를 추정한다. 팔꿈치·무릎 등은 중심과 양쪽 보조선 세 개를 만든다. 별도 관절은 양쪽 팔다리 중심을 이은 축을 쓴다. steps[].topology.rings에서 region, center, edges를 확인한다. 실제 정점 순서는 검사 응답의 rings와 GLB 사각형 메타데이터의 anatomyRings에 있다. 분리된 단면과 열린 단면은 기준점을 조정한다. 기존 부위에 중복 삽입하지 않는다.
6. 원본과 양쪽 사선, 측면에서 루프 간격, 얇은 삼각형, 팔꿈치·무릎 굽힘 안쪽과 근육 방향을 확인한다. 자동 추정은 근육 섬유를 직접 측정하지 않는다. 기존 루프를 살리려면 pair로 재결합한다. 연결 변경과 위치 수정 후에는 정점 대응과 중심을 다시 확인한다. 리깅 후 접힘과 관통은 동작별로 검수한다.

## 연속 단면과 손목 조형

1. 바인드 월드 좌표(m)에서 근위 `start`, 원위 `end`, 폭 방향 `widthAxis`를 정한다. 어깨와 손목을 따로 잡는다. 길이 축에 수직 투영한 폭 방향이 첫 축이고 길이와 폭의 외적이 둘째 축이다. 좌우 반사 시 외적의 부호가 바뀌므로 둘째 축의 양·음 배율을 교환한다.
2. `studio-inspect-surface`의 `sections`에 세 벡터와 `count`(3~96)를 넣는다. 절단면의 축에서 가장 가까운 경계가 속한 폐곡선의 폭·깊이·면적과 양축 최소·최대를 읽는다. `turnDegrees`는 각 내부 단면에서 네 외곽선 중 가장 큰 기울기 변화각이고 `peakIndex`는 원본 표본의 0 기반 번호다. 동일한 축과 간격에서만 비교한다. 몸통과 팔이 한 고리로 합쳐지는 겨드랑이나 손가락이 분리되는 지점에서는 외곽선이 바뀌므로 각도만으로 결함을 판정하지 않는다.
3. `studio-preview-geometry`의 편집 연산 `sectionScale`에 part, 세 벡터, radius(m), controls를 전달한다. 각 행은 [길이 비율, 음의 폭 배율, 음의 깊이 배율, 양의 폭 배율, 양의 깊이 배율]이다. 양 끝은 [0,1,1,1,1]과 [1,1,1,1,1]이고 중간 배율은 0.5~1.5다. 반경의 마지막 25%는 감쇠하며 이동이 30mm를 초과하면 거절한다. 같은 반경 안의 다른 표면도 변하므로 겨드랑이와 손가락은 영향 범위를 먼저 확인한다. view.sections에 같은 측정 설정을 전달한다.
4. 원위 전완→손목→중수골의 폭과 두께를 따로 보고 손목이 갑자기 꺾이거나 손바닥이 판처럼 커지면 다시 다듬는다. 견봉과 삼각근 외곽은 별도로 비교한다. 전후 무채색·법선·제브라·깊이와 고정된 원화 카메라 8방향을 비교한다. 관통 검사가 통과해도 손목, 어깨, 굽힘과 실루엣 판정은 따로 남긴다.

## 동일 프로젝트에서 고정 원화 검수

- 기존 프로젝트의 다음 리비전만 사용한다. 검수 중에는 기준 리비전과 입력을 덮어쓰지 않는다. 프로젝트 내부 `inputs/reference.png`에 4×2 원화를 두고 `inputs/baseline.json`에 기준 정수 `revision`, GLB의 `modelSHA256`, 원화의 `referenceSHA256`, 기존 정합 결과 `cameraFit.views` 8개를 보존한다. 신뢰한 기준본의 설정 해시도 전후 대조한다.
- `studio-inspect-surface`와 `studio-preview-geometry`에 `"fixedReview":{"0":{"shoulder":[246,124,310,192]}}`를 추가한다. 시점 번호는 0~7, 좌표는 414×620 화면의 좌상단 포함·우하단 제외다. 예시 영역은 표준 마네킨용이다. 기준 메시의 원화 마스크 정렬과 카메라를 고정한다. 양방향 윤곽 거리의 절댓값 평균과 95백분위, 바깥쪽이 양수인 평균 편차를 px로 비교한다. 한쪽 경계가 비면 null이다. 겹치는 부위와 내부 구조는 윤곽만으로 판정하지 않는다.
- 정점 인덱스를 유지하는 국소 조형은 `{"operation":"displaceVertices","part":3,"indices":[10,21],"offsets":[[0,0.001,0],[0,0.001,0]]}`처럼 오름차순 정점과 월드 변위(m, 연산당 최대 50mm)를 지정한다. 반쪽을 조형한 뒤 반대편 대응점에 X 부호를 반전해 복사하고 중심면을 고정한다. 비대칭 머리카락을 제외한다.
- 팔 축을 따라 단면의 중심·장단축을 연속적으로 보간한다. 정점 밀도가 달라지는 곳은 동일한 평활 반복 횟수로도 띠가 남을 수 있다. 무채색·법선·곡률을 상하 사선과 팔 축에서 대조하고 최대 거상 자세까지 자기 교차를 검사한다. 평균 IoU 95%는 하한이다. 부위별 퇴행과 동작 중 결함을 기록한다. 검증한 편집만 동일 해시와 요청 ID로 적용한다.

## 골격 축과 등고선 교차 검수

1. 원본에서 `studio-inspect-surface`에 project, revision과 아래 필드를 전달한다. 표준 마네킨 왼쪽 하완 예시다. 다른 모델에서는 메시 번호, 본 이름, 바인드 월드 좌표(m)를 다시 확인한다.

```json
{
  "part": 3,
  "anatomicalSlices": {
    "bones": ["LeftForeArm", "LeftHand"], "count": 33,
    "widthAxis": [0,0,1], "radius": 0.095
  },
  "depthContours": {
    "view": 0, "stepMm": 5, "local": true,
    "contourFlow": {
      "center": [0.347,0.947,0.018], "radius": 0.085,
      "protected": [[0.347,0.947,0.018,0.022]]
    }
  }
}
```

2. 정자세 단면은 bones 대신 start와 end를 사용할 수 있다. 64개 방사선의 첫 교점을 비교한다. 최대 반경을 넘으면 outsideRadius를 표시하고 전체 면적은 생략한다. 축이 바깥에 있거나 열린 고리는 제외한다. 유효한 방향 수와 contourSymmetry의 반사 오차를 함께 확인한다. 좌우가 모두 잘못돼도 대칭은 맞을 수 있다. 길이 축에 따른 단면 중심, 면적, 주축과 종횡비, 중간 단면의 반경 변화(bendMm), 근접 정점 곡률을 비교한다. 원에 가까우면 각도는 비운다.
3. 실제 메시만 검사하려면 depthContours에 meshOnly를 true로 지정한다. 고정 카메라는 필요하고 AI 깊이 자료는 생략할 수 있다. contourFlow는 2·5·10mm에서 선 간격과 접선 방향 분포를 계산한다. contourLandmarks에는 닫힌 등고선 중심과 열린 능선·골의 방향 미분 표본을 담는다. contourAnomaly는 두 간격 이상에서 3px 이내 반복되는 같은 종류의 중심이다. 보호 구체 내 후보는 protected로 표시한다. 나머지도 자동 결함 판정을 하지 않는다. 삼각근과 근복은 자연스러운 폐곡선을 만든다. 가림 경계, 겨드랑이, 손목뼈, 근육 부착점은 다른 방향과 단면으로 재검수한다.
4. contourCompare는 같은 가시 영역의 원화와 메시를 각각 5~95백분위로 정규화한다. 30·50·70% 이상 영역의 중심·면적·종횡비·주축·IoU·양방향 경계 거리를 비교한다. 공통 마스크가 같은 영역을 잘라내므로 중첩률이 과대평가될 수 있다. 조명 A의 무변형 표본에서 문턱을 정하고 조명 B에서 부위별 정밀도·재현율·오탐률·방향·검출 하한을 검증한다. 상대 등고선 차이만으로 변위 방향을 정하지 않는다.
5. 검증한 +X 영역에서만 아래 연산을 미리보기한다. 고정할 정점 번호는 locked로 지정한다. 분석용 protected 구체는 편집으로 자동 전송되지 않는다. 보호 영역의 정점을 먼저 locked에 추가한다. 국소 이차 곡면을 맞추고 법선 방향으로만 이동한다. 양측 고정점·열린 경계·등록된 해부학 링과 featureLimit 이상 절대 곡률 정점을 보호한다. 최대 반경 100mm, 최대 이동 3mm다. 반사 정점이 없거나 모호하면 중단한다.

```json
{"operation":"contourRelax","part":3,"center":[0.328,0.964,0.022],"radius":0.022,"strength":0.4,"maxMove":0.0006,"featureLimit":45,"locked":[]}
```

6. `studio-preview-geometry`에 같은 depthContours를 넣고 view에 part와 anatomicalSlices를 전달한다. 이동 정점만 집계하면 경계 악화를 놓친다. 중심·수정 범위·주변 띠의 고정 정점 집합에서 곡률 상위값과 인접 정점 차이, 단면과 실루엣을 비교한다. 고정 8방향 평균 95% 하한과 개별 방향 원화 오차를 확인한다.
7. `studio-inspect-motion`에는 anatomicalSlices를 최대 4개 객체의 배열로 넣는다. 각 객체에 part, bones, widthAxis, radius, count(3~33)를 지정한다. 근위 본을 따라 폭 축을 회전한다. frame별 paired, complete, maxShiftMm, minAreaRatio, maxAreaRatio와 관통·압축·신장·자기 교차를 대조한다. 팔이 몸통과 합쳐질 때는 다른 표면을 만날 수 있어 최대 변화량을 실제 변형량으로 단정하지 않는다. 키 사이의 충돌은 별도 검사한다.
