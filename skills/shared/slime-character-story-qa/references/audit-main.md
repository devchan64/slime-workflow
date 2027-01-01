# 캐릭터 스토리 오프라인 자동 검사 (main)

slime-workflow 루트에서 Python 3 표준 라이브러리로 실행한다. 명령 하나에 작품·판본·분기와 근거 종류가 같은 파일 하나를 사용한다. 입력과 출력은 비공개 QA 폴더에 보관하고 계정명·토큰은 넣지 않는다.

```bash
audit=skills/shared/slime-character-story-qa/scripts/story_audit.py
python3 "$audit" routes budget.json
python3 "$audit" images replayed.json
python3 "$audit" waits waits.json
python3 "$audit" restore restore.json
python3 -m unittest discover -s skills/shared/slime-character-story-qa/scripts -p 'test_story_audit.py'
```

표준 출력은 JSON이다. 종료값 0은 제공한 자료를 집계했고 확정 위반이 없다는 뜻이다. 1은 삽화 하한 위반이나 복원 불일치, 2는 입력 오류 또는 관측 누락이다. 위반과 누락이 함께 있으면 1을 반환한다. 입력 오류는 표준 오류에서 확인한다. 자료의 전체 경로 포함 여부와 판본 일치는 제출자가 별도로 확인한다.

## routes

한 행은 장면, 단계, 맵, 출발·도착 좌표, 보행 칸, 최소·기대·최대 FP 순서다.

```json
[[1,"go","hill",[1,1],[3,1],8,8,8.5,10],[2,"back","hill",[3,1],[1,1],2,2,2,2]]
```

전환은 출구까지와 다음 맵 도착 후로 나눈다. 무료 보행도 칸수에 넣는다. 같은 맵에서 격자 거리 6칸 이내이고 보행이 그 두 배 이상이면서 6칸 이상 더 길면 우회 후보로 표시한다. 연속 보행의 양 끝점이 뒤집히면 왕복 후보로 표시한다. 실제 통과 타일의 중첩이나 결함 여부는 지형·대사·조사 순서로 판정한다. 전투비와 현장 실측은 따로 기록한다.

## images

사건 ID를 키로 하고 정상 경로마다 실제 표시된 원본 SHA-256 문자열 배열을 images에 넣는다. 기존 replayed.json의 routes 등 부가 필드는 허용한다. 사건별 각 경로에서 서로 다른 원본이 2장 미만이면 사건과 1부터 시작하는 경로 순번을 반환한다. 같은 사건 내 분기 합집합 크기를 더한 eventSum과 작품 전체 중복 제거 수 unique를 구분한다. 평균 3장은 평가 참고값이다. 누락 경로 자체는 검출할 수 없다.

## waits

```json
[{"id":"A","elapsed":420,"fp":[[0,360]],"hp":[[0,120]]}]
```

구간 시작부터 초 단위로 기록한다. 실제 필수 대기의 시작은 포함하고 끝은 제외한다. 예시에서 FP 단독 240초, 동시 120초, 총 대기 360초다. 나머지 60초에는 관측하지 못한 시간도 포함될 수 있다. [대기 비교 기준](../../../../docs/story-editor/observation-main.md#이동과-회복-대기-비교)에 따라 대화·자리 비움은 대기 구간에서 빼고 충전 예상치는 실측과 분리한다.

## restore

```json
[{"id":"ending","before":{"position":[3,5],"ending":true,"pending":1},"after":{"position":[3,5],"ending":true,"pending":1}}]
```

같은 장면에서 재접속 전후 보존되어야 할 항목만 쌍으로 입력한다. 자연 회복이나 언어 변경으로 달라지는 값은 별도 대조한다. 누락 키와 null은 unknown으로 남긴다. 양쪽에서 생략한 항목은 검증할 수 없으므로 확인이 필요한 미노출 값도 null로 적는다. 완료 문구, 진행률, 보상, 선택, 자동 재생과 자동 전투를 따로 기록한다. 결과에는 차이가 난 기록 ID와 항목명만 남는다.
