# 새녘편 공통 게임 QA (main)

공통 게임 QA의 연속 플레이와 승인 범위를 따른다. 새녘 캐릭터의 완료된 선택을 되돌려 다른 분기를 채우지 않는다.

## 발행본과 경로

- [제작 도구](../../../../tools/build_saenyeok_story.py)의 입력은 slime-lore의 `world/character-story/saenyeok`이다. [서버](../../../../../slime-server/app/saenyeok_story.py)가 읽는 slime-server의 `.local/saenyeok-story.json`에서 revision과 decisions를 확인한다. 비공개 입력이 있으면 slime-workflow에서 `python3 -m unittest -v workflow.tests.test_saenyeok_story`로 원고를 메모리에서 검사한다. 건너뛴 테스트는 미확인이다. 발행 명령은 실행하지 않는다. 재구성 결과와 실제 발행본, 접속한 환경의 관찰 결과를 구분한다.
- 현행 63장·713개 장면에서 경로별 673개 장면을 확인한다. 01.18에서 샘·불·별 면담 순서 6가지 중 하나를 선택한다. 면담과 5~7장의 밤이 교대로 이어지고 누적 순서에 맞는 대사가 나오는지 본다. 31.10의 위턱은 32.01~04, 아래턱은 32.05~08을 거쳐 32.09에 합류한다. 60.11의 ‘먼저 깨운다’는 61장, ‘함께 남는다’는 62장을 거쳐 63장으로 이어진다.
- 24개 조합은 자동 검사 범위다. 선택 이력과 앞부분이 일치하는 첫 routes 항목에서 장면 순서를 읽는다. 공통 lines가 없으면 그 경로 인덱스의 variants를 대조한다. 63.06에서 앞선 선택의 흔적을 확인한다. 실플레이는 실제로 거친 조합만 보고한다.

## 미등록 장면 집계

[공용 판정 기준](../../../../docs/story-editor/illustration-main.md#미등록-장면-재검수)을 적용하기 전에 `slime-workflow`에서 아래 읽기 전용 예시로 잔여 목록을 구한다. 같은 작업공간의 비공개 실행본과 잠금 목록이 필요하다. 파일이 없으면 미확인으로 남긴다. 그림만 바뀌면 진행 판본이 같을 수 있어 파일 해시도 비교한다.

```bash
python3 - <<'PY'
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
import json

root = Path("../slime-server/.local")
story_file = root / "saenyeok-story.json"
art_file = root / "field-story-art.lock.json"
story_data, art_data = story_file.read_bytes(), art_file.read_bytes()
book = json.loads(story_data)
lock = json.loads(art_data)
bindings = lock["bindings"]["saenyeok"]
scenes = book["scenes"]
contexts = defaultdict(set)
for route in book["routes"]:
    path = route["scenes"]
    for index, key in enumerate(path):
        previous = path[index - 1] if index else None
        following = path[index + 1] if index + 1 < len(path) else None
        contexts[key].add((previous, following))

reachable = set(contexts)
missing = reachable.difference(bindings)
held = {key for key in missing if scenes[key].get("picture") == "hold"}
remaining = missing - held
print("실행본", sha256(story_data).hexdigest(), "잠금", sha256(art_data).hexdigest())
print("경로", len(book["routes"]), "도달", len(reachable), "연결 없음", len(missing),
      "그중 유지", len(held), "재검수", len(remaining))
for key in sorted(remaining):
    print(key, scenes[key].get("picture", "미지정"), sorted(contexts[key], key=str))
PY
```

- 출력의 앞뒤 번호는 경로상 이웃이다. 번호만 보고 표시 원본을 정하지 않는다. 같은 번호 쌍이라도 경로별 `variants`와 실제로 복원한 `heldPicture`를 대조한다. 잠금에 연결이 있어도 글 전용 또는 유지 지시가 우선할 수 있다.
- 잔여 수는 전용 연결이 없는 도달 장면에서 그중 유지하는 장면만 뺀 값이다. 32.07처럼 의도한 글 전용도 이 목록에 남을 수 있다. 미지정 수·제작 필요 수·원본 수와 구분한다. 새 그림이 들어오면 바로 다음 장면의 유지 여부를 다시 판단한다.
- [변환기 검사](../../../../workflow/tests/test_saenyeok_story.py)에서 유지 대상과 출처 쌍, 첫 공개 발화 인덱스(0부터 시작)를 확인한다. 49.03·54.08·58.08·59.05는 첫 지문 뒤, 59.02는 네 번째 발화, 60.11은 처음부터 공개한다. 62.07은 ‘함께 남는다’ 경로에만 있다. `AFTER_NARRATION`은 첫 지문 뒤 바로 대화가 시작되는 경우에 쓴다.
- 서버 [필드 투영](../../../../../slime-server/app/field_story.py)의 장면 그림과 발화별 숨김을 함께 검사한다. 응답에 이미지 URL이 있어도 첫 지문에는 보이지 않을 수 있다. 마지막 발화가 계속 버튼과 합쳐질 때도 확인한다. 선택과 전투가 있는 단계는 미확정 입력을 그대로 둔다.

## 장면 삽화와 발화별 공개

- 24경로의 직전·현재·다음 장면을 실행 순서로 비교한다. 13.06은 13.05의 그림과 대체문을 유지하고 13.07에서 교체한다. 37.08은 그림을 숨기고 37.09에서 다시 표시한다. 이전 그림 출처가 없는 구 저장은 유지 장면에서 글만 표시한다. 화자 초상화가 보이는 것과 장면 삽화가 남는 것을 구분한다.
- 51.06(CS-SAENYEOK-SC0578)은 51.05의 물받이에서 귀를 기울이는 그림과 대체문을 유지한다. 51.06의 대사 화자는 숨으로 표시되고, 51.07에서 평상 아래를 살피는 그림으로 바뀐다.
- 54.02의 침상과 천 고리는 54.01에서 이어지며 마당으로 넘어가는 54.03에는 남지 않는다. 56.01은 장이 바뀌어도 55.11의 종이에 그린 입을 유지하고 56.02에서 새 그림으로 교체한다. 48.10은 깨어난 뒤이므로 48.09의 꿈 그림을 이어받지 않는다.
- 미등록 장면의 그림 유지는 실제 진입 경로로 확인한다. 55.02에서는 55.01의 아홉 자리 그림과 대체문이 이어지고 55.03에서는 해제된다. 마지막 선택에 따라 61.05는 61.04의 탁자, 62.09는 62.08의 기록표만 이어받는다. 유지한 그림은 새로운 원본으로 세지 않는다.
- 63.11은 앞 네 발화에서 그림을 숨기고 마지막 지문에서 미소를 공개한다. 중간 책갈피와 완결 재열람에서도 같은 시점을 확인한다. 화면의 글 전용 지시를 지워서 직전 그림 유지로 처리하지 않는다.
- 표시만 바꾼 경우에도 기존 저장으로 같은 요청과 선택을 이어갈 수 있는지 검사한다. 사건마다 정상 경로에서 실제로 보인 서로 다른 원본이 최소 두 장인지 확인한다. 등록 수와 화면 전환 횟수는 따로 기록한다.

## 증언과 결말 기록 대조

[별우물의 기록 범위](https://github.com/devchan64/slime-lore/blob/main/world/society/saenyeok-observation-main.md)를 기준으로 원고 번호와 `classification-ids-main.json`의 관리 ID를 함께 남긴다. 대사·삽화·대체문·수첩 중 실제 제공되는 항목에서 다음을 대조한다.

- 01.18의 여섯 순서마다 각 밤까지 완료한 면담을 대조한다. 두 모임의 방문 순서를 바꾼 경로를 짝지어 첫 등장과 이후 변화를 구분하고, 뒤에 얻는 단서가 먼저 보이지 않는지 확인한다.
- 08.10과 49.09에서 기록의 출처·작성 시점·사용 허락 범위를 원문과 대조한다. 나중에 작성된 내용을 최초 증언에 소급하지 않는다.
- 60.11(`CS-SAENYEOK-SC0682`)의 양쪽 선택을 각각 63.06(`CS-SAENYEOK-SC0708`)까지 추적한다. 선택한 경로의 기록만 표시되고, 공통 지문과 면담 순서에 맞는 발화가 한 번씩 이어지는지 확인한다.

## 삽화와 다시보기

[핵심 단서 대조](../../slime-html-report/SKILL.md#핵심-단서-대조)를 적용한다. 자동 검사로 확인한 장면 연결·이미지 응답과 승인된 브라우저에서 본 노출 시점·표시 결과를 나눠 기록한다. 다시보기를 지원하면 시작 전과 종료 후 원래 진행·선택·좌표·HP·FP·소모품을 대조한다. 자원 변화와 원래 진행 복귀를 따로 판정하고 [복구 절차](../../slime-game-qa/references/admin-review-main.md#복구와-재시도)를 따른다.

## 전용 필드판 이동과 전투

1. [필드 제작 도구](../../../../tools/build_saenyeok_fields.py)의 실행 입력은 서버의 `.local/story-fields/saenyeok.json`이다. [별우물](../../../../baseline/field/starwell-terrace/README.md)과 [마른 능선](../../../../baseline/field/dry-ridge/README.md)의 원화, 실제 고도와 배치, 출구를 대조한다. 일반 QA 중에는 발행하지 않는다.
2. 서버의 `storyPrologue.characterStory`와 현재 캐릭터를 확인한다. 필드판 저장은 `fieldStoryProgress`에 캐릭터별로 분리된다. 이전 장면판 기록과 혼동하거나 이전 완주자를 초기화하지 않는다.
3. 목표 위치가 다르면 필드 이동 명령으로 한 칸씩 이동한다. 별우물 동쪽 (31,15)과 마른 능선 서쪽 (0,15)에서만 서로 전환한다. 현재 맵과 좌표가 모두 일치하기 전에는 장면 행동이 차단되는지 확인한다.
4. 동행 선택 후 10.11부터 전투 시작 명령으로 실제 전장에 진입한다. 전투 ID와 버전, 턴, HP, 승패, 복귀 위치를 기록한다. 자동 턴도 전투 명령으로 처리한다. 패배와 도주 시 다음 장면으로 넘어가지 않는지, 승리 후 중복 정산이 거절되는지 확인한다. 동행 기록과 실제 참전 유닛을 구분한다.
5. [공통 수치 회복](../../slime-game-qa/references/admin-review-main.md#수치-회복)에 따라 HP·FP를 회복하고 횟수를 기록한다. 63.11 종료 후 재접속해 진행·선택·소지품·전투 승리 수와 필드 좌표를 비교한다.

[필드 동행자 가림 검수](../../slime-game-qa/SKILL.md#필드-동행자-가림-검수)의 새녘편 예시 경로는 별우물 (25,9) → 마른 능선으로 향하는 별우물 동쪽 출구 (31,15)다. 출구 앞에서 멈춰 이름표와 표지판을 확인하고, 전환 후 마른 능선 (0,15)에서 동행자 배치를 다시 확인한다.

## 이전 장면판 이동·조사·접전

전용 필드 입력이 없는 이전 장면판의 회귀 검사에만 적용한다.

1. 19개 장소의 양방향 연결과 시작점 도달성을 확인한다. 목적지가 다르면 현재 장소의 출구를 따라 이동하고 경유지·도착지를 기록한다. 도착 전에는 다음 장면으로 넘어가지 않는다.
2. 같은 장면에 조건이 겹치면 도착 → 소지품 사용 → 조사 → 동행 확정 → 접전 → 선택 또는 읽기 순으로 해당 단계만 확인한다. 01.02에서 소지품과 조사 기술을 대조하고 오답 후 힌트와 재시도, 정답 후 진행을 구분한다. 보상은 장면을 마친 뒤 한 번만 얻는다.
3. 10.08 동행 확정 후 10.11 첫 접전에서 상대의 수와 대응 선택을 대조한다. 오답 3회면 패배 횟수가 늘고 같은 접전 첫 수로 돌아간다. 승리 후 재진입해 중복 승리나 보상 누락이 없는지 본다. 경로별 조사 9건·접전 14건은 재시도와 별도로 센다.
4. 63.05의 동행 해제와 63.11 완료 후 선택지 종료를 확인한다. 재접속 전후 장면·선택 이력·장소·소지품·동행·승패를 비교한다. 이전 요청이나 다른 리비전의 저장본이 거부되면 기존 진행을 보존하고 마지막 정상 단계와 차단 사유를 기록한다.
