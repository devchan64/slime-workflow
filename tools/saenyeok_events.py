"""새녘의 조사 수첩. 증거와 동행은 새녘의 진행에만 귀속된다."""
from dataclasses import dataclass, asdict

SHIFT = "shift-table"
MIRROR = "mirror"
DRAWING = "nine-faces"
CLOTH = "cloth-ring"
OBSERVE = "observe"
COMPARE = "compare"
ITEMS = {SHIFT: "교대표", MIRROR: "손거울", DRAWING: "아홉 얼굴 그림", CLOTH: "천 고리"}
SKILLS = {OBSERVE: "관측", COMPARE: "흔적 대조"}
GRANTS = {"01.01": (SHIFT,), "01.03": (COMPARE,), "01.11": (MIRROR,),
          "01.14": (DRAWING,), "52.10": (CLOTH,)}
USE = {"01.02": SHIFT, "01.12": MIRROR, "01.15": DRAWING, "60.11": CLOTH}


@dataclass(frozen=True)
class Inquiry:
    prompt: str
    options: tuple[str, ...]
    answer: int
    hint: str
    skill: str = OBSERVE


INQUIRIES = {
    "01.01": Inquiry("의뢰인은 ‘다음 봄엔 꼭 돌아온다’고 써 달라고 한다. 딸에게 약속을 강요하지 않으려면 어느 말을 접어 가릴까?",
                    ("다음 봄", "꼭", "돌아온다"), 1, "딸이 오지 못했을 때 죄책감을 느낄 말을 찾자."),
    "01.02": Inquiry("교대표를 난간에 대니 구멍 아홉 개가 보인다. 위에서 내려다보니 그릇 안쪽은 보이지 않고 굽만 보인다. 돌계단 아래 어디로 내려갈까?",
                    ("엎어진 그릇 여섯 개", "바로 세운 그릇 아홉 개", "엎어진 그릇 아홉 개"), 2, "구멍의 수와 그릇이 엎어진 방향을 함께 보자."),
    "01.03": Inquiry("한 사람이 그릇 두 개를 들었다. 젖은 바닥의 테에서 무엇을 찾을까?",
                    ("밑굽이 깨진 자국", "손잡이 색", "남은 물의 양"), 0, "바닥에 닿은 부분을 살펴보자."),
    "01.12": Inquiry("손거울에 안료 자국을 비춘다. 무엇을 구분할 수 있을까?",
                    ("물의 온도와 깊이", "흰 머리카락과 번진 샘물"), 1, "관자놀이에서 안료가 흐른 방향을 따라가자.", COMPARE),
    "01.15": Inquiry("아홉 장의 얼굴을 겹치기 전에 어느 흔적을 맞춰 볼까?",
                    ("종이에 그린 얼굴의 위치", "종이의 가격"), 0, "그림이 이어지는 곳을 찾자.", COMPARE),
    "08.07": Inquiry("손 그림자를 다시 만든다. 먼저 내려야 했던 것은?",
                    ("반사판", "원래 손"), 1, "반사된 상이 늦게 사라진다.", COMPARE),
    "33.11": Inquiry("잠에서 깼다. 끝이 잡았던 손을 확인할 단서는?",
                    ("붉은 흙", "흘러내리는 물"), 0, "두 손바닥 모두 말라 있다.", COMPARE),
    "43.04": Inquiry("두 얼굴 사이의 문을 고정한다. 어깨가 눌리지 않게 하려면?",
                    ("손가락으로 문틈을 벌린다", "옆의 못을 빼 문을 붙든다"), 1, "볼 사이를 벌리면 문이 움직인다."),
    "63.10": Inquiry("첫날 잘라 낸 ‘꼭’은 이미 사라졌다. 어디서 글자 폭을 찾을까?",
                    ("종이를 눌렀던 받침", "새로 받은 답장의 봉투"), 0, "먹이 없어도 눌린 자국은 남는다.", COMPARE),
}


def bind_events(scenes):
    for key, grants in GRANTS.items():
        scenes[key].update(grants=grants)
    for key, item in USE.items():
        scenes[key].update(item=item)
    for key, inquiry in INQUIRIES.items():
        scenes[key].update(inquiry=asdict(inquiry))
    if {key for key, scene in scenes.items() if "enemy" in scene} != set(ENCOUNTERS):
        raise ValueError("원고의 전투 위치와 조우 목록이 일치하지 않습니다.")
    for key, turns in ENCOUNTERS.items():
        scenes[key].update(tactics=[dict(threat=cue, counter=action, hint=HINTS[action]) for action, cue in turns])
    return dict(items=ITEMS, skills=SKILLS, maneuvers=MANEUVERS)

# 공략의 목적은 처치가 아니라 동료가 빠져나갈 때까지 퇴로를 지키는 것이다.
DODGE, COVER, OPEN = range(3)
MANEUVERS = ("옆으로 비키기", "동료 엄호", "퇴로 열기")
HINTS = ("정면의 힘을 흘리려면 공격선에서 벗어나야 한다.",
         "앞서 나가기보다 노출된 동료 쪽을 지켜야 한다.",
         "서로 물러날 공간이 없다. 한쪽 길을 비워 주자.")
ENCOUNTERS = {
    "10.11": ((DODGE, "멧돼지가 등잔 기둥을 향해 어깨를 낮춘다."), (COVER, "엄니가 마엘의 틀 쪽으로 돌아온다."), (OPEN, "뿌리 뒤로 물러나려는 멧돼지와 길이 겹쳤다.")),
    "11.04": ((DODGE, "젖은 덤불이 갈라지며 이빨이 얼굴 앞으로 튄다."), (OPEN, "물가로 밀려난 동료가 돌 사이에 끼었다."), (COVER, "두 번째 개체가 동료의 등 뒤로 돌아온다.")),
    "11.09": ((DODGE, "집게가 양옆으로 벌어지다 정면에서 닫힌다."), (COVER, "마엘이 이음쇠를 떼는 사이 다른 집게가 올라온다."), (OPEN, "굴로 돌아갈 자리를 셋이 가로막고 있다.")),
    "12.04": ((COVER, "그늘이 몸을 숨긴 돌담 앞으로 첫 개체가 뛴다."), (DODGE, "앞발이 새녘의 발목을 누르려 든다."), (OPEN, "남은 두 마리가 덤불 쪽으로 빠질 틈을 찾는다.")),
    "22.09": ((DODGE, "갈대등벌레가 정면을 향해 턱을 벌린다."), (COVER, "여울이 두 손으로 손잡이를 푸는 중이다."), (OPEN, "풀을 놓은 자리가 벌레의 먹이 길과 겹친다.")),
    "24.02": ((COVER, "잿빛여우가 한 발이 빠진 여울을 노린다."), (DODGE, "재 속에서 두 번째 여우가 새녘에게 뛴다."), (OPEN, "여울이 뺀 발을 디딜 바위가 가려졌다.")),
    "27.04": ((DODGE, "멧돼지의 어깨가 돌담을 스치며 다가온다."), (OPEN, "천이 팽팽해져 비탈 아래 길을 가로막는다."), (COVER, "키란이 비탈을 확인하는 사이 등 뒤로 흙이 튄다.")),
    "29.08": ((COVER, "키란이 마른 줄기를 살피는 발치에서 벌레가 솟는다."), (DODGE, "정면에서 턱 두 개가 포개진다."), (OPEN, "작은 무리가 빠져나갈 물길이 막혔다.")),
    "34.06": ((COVER, "줄을 풀고 있는 여울 옆으로 집게가 뻗친다."), (OPEN, "남은 천이 돌을 붙들어 지지대 쪽 길을 막는다."), (DODGE, "마지막 집게가 물 위로 튀어 오른다.")),
    "35.05": ((COVER, "키란이 돌을 등진 채 첫 제압에 묶인다."), (OPEN, "여울이 두 사람 사이로 빠질 곳을 찾는다."), (DODGE, "젖은 모래를 박차고 발목을 향해 달려든다.")),
    "37.10": ((DODGE, "멧돼지가 비탈 아래로 내달린다."), (COVER, "여울의 신이 뒤집힌 뿌리에 걸렸다."), (DODGE, "낮은 턱에서 두 번째 어깨받이가 올라온다."), (OPEN, "먹이 자리로 돌아가는 길이 막혔다.")),
    "41.06": ((OPEN, "서로 엉킨 무리가 얕은 턱으로 가는 길을 막았다."), (COVER, "먼저 물에 들어간 키란 옆으로 벌레가 붙는다."), (DODGE, "큰 턱이 새녘의 무릎 앞으로 다가온다.")),
    "50.02": ((COVER, "팔을 감춘 안내인에게 덤불송곳니가 뛴다."), (DODGE, "미끄러운 돌 위에서 새녘의 발목을 문다."), (OPEN, "안내인이 담에서 등을 뗄 틈을 찾는다.")),
    "53.04": ((OPEN, "여울이 양벽 사이에 갇혔다."), (COVER, "두 번째 개체가 여울의 발목을 노린다."), (DODGE, "고인 물이 정면에서 두 갈래로 갈라진다.")),
}
