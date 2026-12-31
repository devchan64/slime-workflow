# 인체 메시 표면 편집

워크플로 루트에서 실행한다. 통합 MCP의 `list_management_gateway_commands`로 `modeling-studio`를 조회하고 `execute_management_gateway_command`에 service, command, payload를 전달한다. 명령 목록이 오래됐으면 다른 세션을 종료하지 말고 다음 예시로 이 체크아웃의 stdio 연결을 새로 연다. 게이트웨이 기동과 재시작은 별도 승인 범위를 따른다.

```bash
PYTHONPATH=skills/shared/slime-modeling-studio/scripts .local/hermes-mcp/bin/python - <<'PY'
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
- `clean`은 해당 부위 전체에서 중복·퇴화 면을 제거한다. 자동 구멍 메우기나 UV 용접은 하지 않는다. `split`과 `collapse`는 center, radius 안에서 edgeLength보다 길거나 짧은 내부 엣지를 한 패스씩 분할·축소한다. `flip`은 거의 같은 평면에서 더 짧은 대각선으로 바꾼다. 재구성 및 쌍 복사는 위치·법선만 있는 정적 부위에 사용한다. 정점 번호 변경 후 마스크를 다시 만든다. 부위 사이의 관통과 관절 루프는 별도로 검사한다.

## 사각형 자동 리토폴로지와 자기 교차

1. `studio-inspect-surface`의 selfIntersections.count와 examples(최대 12쌍)를 기록한다. faces는 해당 부위의 0 기반 삼각형 번호, center는 두 삼각형 중심의 평균 위치다. 교차점 자체를 의미하지 않는다. 동일 부위 내부의 분리된 껍질, 공면 중첩, 인접하지 않은 접촉도 검사한다. 정상 공유 변·점은 제외한다. 다른 부위의 관통, 완전 내포, 애니메이션 중 충돌은 별도 검수한다. 정점이 분리된 UV 이음새 접촉과 미세한 교차는 오차 가능성이 있어 확대 확인한다.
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
