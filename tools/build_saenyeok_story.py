"""새녘편 채택 원고의 장면과 경로별 대사를 비공개 실행 입력으로 발행한다."""
import argparse
import hashlib
import itertools
import json
from pathlib import Path
from copy import deepcopy
import re
from tempfile import NamedTemporaryFile

if __package__:
    from .saenyeok_events import bind_events, OBSERVE
    from .saenyeok_map import build_map
else:
    from saenyeok_events import bind_events, OBSERVE
    from saenyeok_map import build_map

CHAPTER_FILE = "chapter-{:02}-main.md"
SCENE = re.compile(r"^### (\d{2}\.\d{2}) · (.+)$", re.M)
SPEECH = re.compile(r"^\*\*(.+?)\*\*\s*(.+)$")
TIMING = re.compile(r"^(\d+) / (\d+) / (\d+) / (\d+) / (\d+)분$")
INTERVIEWS = {"샘": 2, "불": 3, "별": 4}
ORDERS = tuple(map("".join, itertools.permutations(INTERVIEWS)))
NIGHTS = {5: ("샘", "불", "별"), 6: ("샘불", "샘별", "불샘", "불별", "별샘", "별불"),
          7: ("불별샘", "별불샘", "샘별불", "별샘불", "샘불별", "불샘별")}
LEDGES = ("위턱", "아래턱")
ENDINGS = {"먼저 깨운다": 61, "함께 남는다": 62}
DECISIONS = ("01.18", "31.10", "60.11")
# 같은 작업이 이어지는 곳은 실제 직전 삽화를 유지하고, 인물·단서가 바뀌는 곳은 숨긴다.
HOLD_PICTURE = "hold"
HOLD_SCENES = {
    "08.02", "13.06", "15.01", "16.06", "19.11", "25.08",
    "49.05", "49.07", "51.01", "51.06", "54.02", "55.02", "55.06", "55.10",
    "56.01", "56.06", "57.02",
    "61.05", "62.09",
}
TEXT_ONLY_SCENES = {
    "08.11", "09.10", "11.03", "11.12", "14.03",
    "16.10", "17.03", "20.06", "21.04",
    "21.10", "22.04", "23.06", "24.10", "28.06", "30.11",
    "32.07", "37.02", "37.08", "39.11", "41.03", "41.09", "42.09",
    "45.07", "45.09",
}
TEXT_ONLY = "text-only"
DESTINATION = "destination"
DREAM_ENTRY = "46.01"
DREAM_RETURN = "48.01"
STAY_AT_ORIGIN = "stayAtOrigin"
MEMORY = "63.06"
SPRING_MEETING = "02.03"
WORKSHOP_REFLECTION = "03.07"
FIRST_NIGHT = "05.01"
INTERVIEW_ENVELOPE = "06.16"
WORKSHOP_MEMORY = "57.01"
ENVELOPE_CONDITION = "아직 샘을 찾기 전이라면 면담 자리까지 동행하고 이미 만났으면 마중이 찢은 종이의 남은 쪽을 가리킨다."
FIRST_DAY_WORKSHOP = "첫날 판이 비치던 공방처럼"
PAPER_SCENE = "63.01"
READING_BOOK = "63.08"
ACTION_PREFIX = {61: "먼저 깨운 경우 ", 62: "남은 경우 "}
SHARED_PREFIX = "양쪽 모두 "
FINAL_SMILE = "63.11"
# 첫 지문을 읽은 다음 발화부터 공개한다. 담 너머 손짓은 마지막 지문까지 기다린다.
AFTER_NARRATION = (
    "48.09", "48.10", "49.03", "53.03", "53.06", "54.08", "54.10", "56.03",
    "58.06", "58.08", "58.09", "59.05", "62.02", "62.07", "63.03", "63.09",
)
OFFERED_HAND = "59.02"
PAPER_ORIGINAL = "새녘이 마당에서 함께 서명한 종이 또는 채택 뒤 남긴 별지를 자기 쪽에만 넣는다."
PAPER_BY_CHAPTER = {
    61: "새녘이 마당에서 함께 서명한 종이를 자기 쪽에만 넣는다.",
    62: "새녘이 채택 뒤 남긴 별지를 자기 쪽에만 넣는다.",
}
SAMPLE_ORDER = "샘불별"
RETURN = {"12.07", "24.06", "35.07", "50.07", "63.05"}
FIRST_PARTY = "10.08"
PARTY = ("키란", "여울")
SPECIES = {"등성이 멧돼지": "ridge-boar", "덤불송곳니": "beast", "돌껍질게": "stone-crab",
           "갈대등벌레": "reed-crawler", "잿빛여우": "ash-fox"}
# 한 문장에 두 조건을 함께 쓴 곳은 공유 서술어를 선택한 쪽에만 이어 붙인다.
LEDGE_TEXT = {
    "32.10": ("종이가 젖어 왼손에 붙는다.", "오른손 물을 묻혀 종이를 붙인다."),
    "33.01": ("검은 손 너비를", "검은 밑창 길이를", " 끈에 잡아 셋째 바위의 홈이 벌어진 폭과 맞춘다."),
    "33.07": ("찢겨 나간 빈칸을 따라 젖은 왼손을 얹는다.", "오른손의 물을 맨발 모양의 흰 곳에 붓는다."),
    "33.11": ("오른손이 목으로 왔고 왼손이 아래에 있었다.", "왼손이 목으로 왔고 오른손이 아래에 있었다."),
    "39.08": ("흰 손 너비의 젖은 부분을", "밑창 길이의 모래를", " 피하고 윗면을 친다."),
    "40.07": ("왼손의 빈 폭에 두 손가락을 남긴다.", "오른손을 발밑 높이에 내려 굽만큼 늘어뜨린다."),
    "43.07": ("위 홈의 물을 내보내 검은 자국을 드러낸다.", "밑창처럼 닳은 턱에서 모래를 걷는다."),
    "46.03": ("벽에 남은 왼손의 두 손가락 폭에", "오른손으로 물을 쥔 자국에", " 빛을 맞춘다."),
    "55.10": ("검은 손 너비에 맞춰 높은 쪽의 윗면을", "발이 닿는 낮은 면의 위를", " 친다."),
    "57.07": ("두 손가락을 벌려 찢긴 폭을 다시 찾는다.", "두 번 찍혔던 발자국 중 계단에 걸린 한 줄만 남긴다."),
    "59.03": ("글에 닿지 않았던 오른손을", "물을 쥐지 않았던 왼손을", " 앞으로 뻗는다."),
    "63.03": ("손 너비만큼 고랑을 비운다.", "밑창 아래 쌓인 자갈을 걷어 물을 원래 길로 돌린다."),
}
SPLIT_LEDGE = {"34.02": 1, "44.07": 2, "48.05": 2, "56.05": 1, MEMORY: 1}
ORDER_TEXT = dict(zip(ORDERS, (
    "손등으로 지워지는 원을 남긴다.", "혀 밑으로 돌이 옮겨 갔다.", "다시 차는 원을 남긴다.",
    "다문 입에서 새는 소리다.", "목 아래로 돌이 옮겨 갔다.", "물에 잠긴 숨이다.",
)))


def route(chapters, order, ledge, ending):
    """면담과 밤을 번갈아 방문하며 각 밤의 공통 사건을 앞뒤에 한 번씩 넣는다."""
    result = list(chapters[1])
    for night, place in enumerate(order, 5):
        result.extend(chapters[INTERVIEWS[place]])
        branches = NIGHTS[night]
        width = 3 if night == 5 else 2
        start = 2 + width * branches.index(order[:night - 4])
        scenes = chapters[night]
        result.extend(scenes[:2] + scenes[start:start + width] + scenes[2 + width * len(branches):])
    for chapter in (*range(8, 61), ENDINGS[ending], 63):
        scenes = chapters[chapter]
        if chapter == 32:
            start = LEDGES.index(ledge) * 4
            scenes = scenes[start:start + 4] + scenes[8:]
        result.extend(scenes)
    if len(result) != 673 or len(set(result)) != 673:
        raise ValueError((order, ledge, ending, len(result)))
    return result


# 지문만 변경한 판본 쌍에 한정한다. 다른 원고가 발행되면 호환 승인을 상속하지 않는다.
PROGRESS_COMPATIBILITY = {
    "bc55246d0608f975737b5bb5cbae91ca23721f3c0d9264ee479dcf164ee1a461": [
        "01650e9dc46504a0d6f083e3df64be04fccc28bf2caa220369910a251edaece7",
        "c975e9acf11d7525c4b6ce70ca60a00ca8431cbe343a207c983a6e2a9092edbb",
        "fb1bd6a794ff0cdd42350d9515648dfb61fb6c801169a86a7de23e0ae2f2590a",
        "d2a2214e4d8ac8c6032447f862a4e216f27b62e89ec03ac25c2637605512e74a",
        "dd5b6049682fbbe34d8371d3c63e1dec0b2b8aa1a726a17502b9905ca1283f5b",
    ],
    "01650e9dc46504a0d6f083e3df64be04fccc28bf2caa220369910a251edaece7": [
        "c975e9acf11d7525c4b6ce70ca60a00ca8431cbe343a207c983a6e2a9092edbb",
        "fb1bd6a794ff0cdd42350d9515648dfb61fb6c801169a86a7de23e0ae2f2590a",
        "d2a2214e4d8ac8c6032447f862a4e216f27b62e89ec03ac25c2637605512e74a",
        "dd5b6049682fbbe34d8371d3c63e1dec0b2b8aa1a726a17502b9905ca1283f5b",
    ],
    "c975e9acf11d7525c4b6ce70ca60a00ca8431cbe343a207c983a6e2a9092edbb": [
        "fb1bd6a794ff0cdd42350d9515648dfb61fb6c801169a86a7de23e0ae2f2590a",
        "d2a2214e4d8ac8c6032447f862a4e216f27b62e89ec03ac25c2637605512e74a",
        "dd5b6049682fbbe34d8371d3c63e1dec0b2b8aa1a726a17502b9905ca1283f5b",
    ],
    "fb1bd6a794ff0cdd42350d9515648dfb61fb6c801169a86a7de23e0ae2f2590a": [
        "d2a2214e4d8ac8c6032447f862a4e216f27b62e89ec03ac25c2637605512e74a",
        "dd5b6049682fbbe34d8371d3c63e1dec0b2b8aa1a726a17502b9905ca1283f5b",
    ],
    "d2a2214e4d8ac8c6032447f862a4e216f27b62e89ec03ac25c2637605512e74a": [
        "dd5b6049682fbbe34d8371d3c63e1dec0b2b8aa1a726a17502b9905ca1283f5b",
    ],
}
MEETING_SYMBOLS = "샘불별"
MEETING_NARRATION = {'07.02': [('첫 모임이 샘이면 휘파람 반대편 삼각 구멍에서 실을 건져 고리를 돌리고, 불이면 물받이 아래 반달 홈의 알을 혀 밑에 끼우며, 별이면 흰 선 안쪽 문턱을 '
            '베고 원에 입김을 더한다.',
            0,
            ('휘파람 반대편 삼각 구멍에서 실을 건져 고리를 돌린다.',
             '물받이 아래 반달 홈의 알을 혀 밑에 끼운다.',
             '흰 선 안쪽 문턱을 베고 원에 입김을 더한다.')),
           ('샘은 실에서 나는 소리를 좇아 구멍을, 불은 물받이에서 굴린 알로 반달 홈 끝을, 별은 원 위로 그림자가 멎는 곳에서 흰 선 밑의 홈을 찾는다.',
            1,
            ('실에서 나는 소리를 좇아 구멍을 찾는다.',
             '물받이에서 굴린 알로 반달 홈 끝을 찾는다.',
             '원 위로 그림자가 멎는 곳에서 흰 선 밑의 홈을 찾는다.'))],
 '07.15': [('마지막 모임이 샘이면 끝의 휘파람, 불이면 목울대의 움직임, 별이면 턱을 닦는 손을 짚는다.',
            2,
            ('끝의 휘파람을 짚는다.', '끝의 목울대 움직임을 짚는다.', '끝이 턱을 닦는 손을 짚는다.'))],
 '14.06': [('마지막이 샘이면 관을 닫고 건조실과 물가에서 입을 다문 채 들린 휘파람의 방향을 찾는다. 불이면 마룻바닥 아래 굴러가는 작은 돌과 목에서만 들리는 소리를 '
            '손등으로 가른다. 별이면 찬 창과 데운 잔에 턱을 대었다 떼고 숨을 멈춘 뒤 원이 남는 시간을 견준다. 해당 조사 하나만 수행한다.',
            2,
            ('관을 닫고 건조실과 물가에서 입을 다문 채 들린 휘파람의 방향을 찾는다.',
             '마룻바닥 아래 굴러가는 작은 돌과 목에서만 들리는 소리를 손등으로 가른다.',
             '찬 창과 데운 잔에 턱을 대었다 떼고 숨을 멈춘 뒤 원이 남는 시간을 견준다.'))],
 '33.06': [('첫 모임이 샘이면 푸른 실 위로 물이 흐르고 불이면 반달이 가는 선을 그으며 별이면 흰 선에 종이 귀가 걸린다. 해당 선 한 곳을 따라 물이 솟는 곳까지 '
            '이동한다.',
            0,
            ('푸른 실 위로 물이 흐른다. 실을 따라 물이 솟는 곳까지 이동한다.',
             '반달이 가는 선을 그린다. 그 선을 따라 물이 솟는 곳까지 이동한다.',
             '흰 선에 종이 귀가 걸린다. 흰 선을 따라 물이 솟는 곳까지 이동한다.'))],
 '39.04': [('불이 첫째면 입구 물받이, 둘째면 반달 홈, 마지막이면 혀 밑 알이 물을 가르는 자리로 간다.',
            '불',
            ('입구 물받이로 간다.', '반달 홈으로 간다.', '혀 밑 알이 물을 가르는 자리로 간다.'))],
 '40.04': [('샘이 입구라면 실을 감은 고리, 가운데면 당긴 문 아래의 실, 마지막이면 목덜미 옆의 고리가 출발점이다.',
            '샘',
            ('실을 감은 고리가 출발점이다.', '당긴 문 아래의 실이 출발점이다.', '목덜미 옆의 고리가 출발점이다.'))],
 '47.02': [('별이 입구면 흰 선을 따라 그림자 끝에서 돌아서고 가운데면 문턱의 홈 위로 올라가며 마지막이면 목에 감긴 원을 떼어 위로 든다.',
            '별',
            ('흰 선을 따라 그림자 끝에서 돌아선다.', '문턱의 홈 위로 올라간다.', '목에 감긴 원을 떼어 위로 든다.'))],
 '48.04': [('샘이 첫 모임이면 입구 삼각 구멍으로 안을 살피고, 둘째면 안으로 휘어진 실을 풀며, 마지막이면 목의 세 점 사이에 바람을 보낸다.',
            '샘',
            ('입구 삼각 구멍으로 안을 살핀다.', '안으로 휘어진 실을 푼다.', '목의 세 점 사이에 바람을 보낸다.'))],
 '55.01': [('샘이면 푸른 실이 닿는 두 점, 불이면 물받이로 모이는 두 길, 별이면 흰 선 양끝에 서로 다른 손이 있다.',
            0,
            ('푸른 실이 닿는 두 점에 서로 다른 손이 있다.', '물받이로 모이는 두 길에 서로 다른 손이 있다.', '흰 선 양끝에 서로 다른 손이 있다.'))],
 '60.09': [('실이 풀리거나 물받이가 엎어지거나 흰 선이 갈라지는 변화 중 해당하는 하나가 보인다.',
            0,
            ('실이 풀린다.', '물받이가 엎어진다.', '흰 선이 갈라진다.'))],
 '62.02': [('입구가 샘이면 푸른 실을 아래로 내리고 불이면 물받이를 든 채 별이면 흰 선을 따라 옆걸음한다.',
            0,
            ('푸른 실을 아래로 내린다.', '물받이를 든 채 돌아간다.', '흰 선을 따라 옆걸음한다.'))]}


def render_meeting(key, line, order):
    """숫자는 모임 순번, 문자는 해당 모임이 열린 순서를 기준으로 지문을 고른다."""
    for original, selector, alternatives in MEETING_NARRATION.get(key, ()):
        if original not in line:
            continue
        if isinstance(selector, int):
            index = MEETING_SYMBOLS.index(order[selector])
        else:
            index = order.index(selector)
        line = line.replace(original, alternatives[index])
    return line


def render(key, line, order, ledge, ending):
    """제작 지시와 다른 경로의 기억은 플레이어에게 내보내지 않는다."""
    if line.startswith("|"):
        if not line.startswith(f"|{order}|"):
            return ""
        return "**끝**　" + line.split("|")[2]
    if key == DECISIONS[1] and line.startswith("높은 어깨를 고르면"):
        return ""
    if key == DECISIONS[2] and "](chapter-" in line:
        return line.split(" [")[0]
    line = render_meeting(key, line, order)
    sentences = re.split(r"(?<=\.) ", line)
    if key in LEDGE_TEXT and "위턱" in line:
        parts = LEDGE_TEXT[key]
        index = next(i for i, text in enumerate(sentences) if "위턱" in text)
        sentences[index] = parts[LEDGES.index(ledge)] + "".join(parts[2:])
    if key in SPLIT_LEDGE and line.startswith("위턱"):
        middle = SPLIT_LEDGE[key]
        sentences = (sentences[:middle] if ledge == LEDGES[0] else [sentences[middle]]) + sentences[middle + 1:]
    if key == MEMORY and line.startswith("먼저 깨운 길"):
        return sentences[int(ending == "함께 남는다")]
    if key == READING_BOOK and ACTION_PREFIX[61] in line:
        del sentences[2 if ENDINGS[ending] == 61 else 1]
    if key == "14.07" and line.startswith("샘불별은"):
        sentences = [ORDER_TEXT[order], *sentences[4:]]
    if key == "57.01" and "샘불별에서는" in line:
        sentences[-1] = ("바늘이 둘째 밤에 한 말을 대조한다." if order == SAMPLE_ORDER
                         else "달무리가 그린 손의 방향만 쓴다.")
    return " ".join(s.replace("샘불별에서만 ", "").replace("다른 순서에서는 ", "")
                    for s in sentences if not (s.startswith("샘불별에서만") and order != SAMPLE_ORDER)
                    and not (s.startswith("다른 순서에서는") and order == SAMPLE_ORDER))


def read_lines(key, content, route_key):
    lines = []
    for line in content:
        text = render(key, line, *route_key)
        if not text:
            continue
        speech = SPEECH.fullmatch(text)
        speaker, words = speech.groups() if speech else ("", text)
        if key == DECISIONS[2] and speaker in ENDINGS:
            speaker, words = "", speaker + " · " + words
        if any(token in words for token in ("**", "](", "###", "|---")):
            raise ValueError((key, words))
        lines.append(dict(speaker=speaker, text=words))
    return lines


def paper_variants(lines, combinations):
    """합류 시 원고의 두 경우 중 직전 장에서 가져온 문서만 보여 준다."""
    first, *rest = lines
    if not first["text"].endswith(PAPER_ORIGINAL):
        raise ValueError("63.01 첫 지문과 분기별 종이 표현을 확인하세요.")
    prefix = first["text"].removesuffix(PAPER_ORIGINAL)
    return [
        [dict(first, text=prefix + PAPER_BY_CHAPTER[ENDINGS[ending]]), *rest]
        for _, _, ending in combinations
    ]


def show_reading_book_action(variants, combinations):
    """경로 선택이 끝난 첫 지문에서만 원고의 분기 안내를 걷어 낸다."""
    for lines, (_, _, ending) in zip(variants, combinations, strict=True):
        first = lines[0]
        prefix = ACTION_PREFIX[ENDINGS[ending]]
        intro, action, closing = first["text"].split(". ")
        if first["speaker"] or not action.startswith(prefix) or not closing.startswith(SHARED_PREFIX):
            raise ValueError("63.08 분기 지문의 위치를 확인하세요.")
        first.update(text=". ".join((intro, action.removeprefix(prefix), closing.removeprefix(SHARED_PREFIX))))


def restore_memory_handoff(variants, paragraph):
    """저장 호환용 해시 계산 후, 선택된 기록 뒤에 원고의 공통 인계 지문을 복구한다."""
    wake, stay, handoff = re.split(r"(?<=\.) ", paragraph)
    if not wake.startswith("먼저 깨운 길") or not stay.startswith("함께 남은 길"):
        raise ValueError("63.06 기록의 분기 순서를 확인하세요.")
    for lines in variants:
        first = lines[0]
        if first["speaker"] or first["text"] not in (wake, stay):
            raise ValueError("63.06 기록의 첫 지문을 확인하세요.")
        first["text"] = " ".join((first["text"], handoff))


def show_interview_history(scenes, routes):
    """세 밤의 실제 방문 순서에 맞춰 이미 본 단서와 공방 회상만 표시한다."""
    envelope = scenes[INTERVIEW_ENVELOPE]
    original = envelope.pop("lines")
    if not original[0]["text"].endswith(ENVELOPE_CONDITION):
        raise ValueError("06.16 샘 면담 조건을 확인하세요.")
    prefix = original[0]["text"].removesuffix(ENVELOPE_CONDITION)
    envelope["variants"] = []
    for route, memory in zip(routes, scenes[WORKSHOP_MEMORY]["variants"], strict=True):
        ids = route["scenes"]
        lines = deepcopy(original)
        if ids.index(SPRING_MEETING) < ids.index(INTERVIEW_ENVELOPE):
            lines[0]["text"] = prefix + "마중이 찢은 종이의 남은 쪽을 가리킨다."
        else:
            lines[0]["text"] = prefix + "마중과 샘 면담 자리까지 동행한다."
        envelope["variants"].append(lines)
        if ids.index(WORKSHOP_REFLECTION) > ids.index(FIRST_NIGHT):
            first = memory[0]
            if first["text"].count(FIRST_DAY_WORKSHOP) != 1:
                raise ValueError("57.01 공방 회상 위치를 확인하세요.")
            first["text"] = first["text"].replace(FIRST_DAY_WORKSHOP, "반사판을 기울이던 공방처럼")


def allow_dream_reading_at_origin(scenes, routes):
    """기존 목적지와 저장 리비전을 유지하고 출발 전 읽기를 허용할 장소만 덧붙인다."""
    origin = scenes[DREAM_RETURN][DESTINATION]
    for route in routes:
        ids = route["scenes"]
        start, end = ids.index(DREAM_ENTRY), ids.index(DREAM_RETURN)
        previous = next(scenes[key][DESTINATION] for key in reversed(ids[:start])
                        if DESTINATION in scenes[key])
        if previous != origin or start >= end or any(DESTINATION in scenes[key] for key in ids[start + 1:end]):
            raise ValueError("꿈 장면의 출발지와 복귀 지점을 확인하세요.")
    scenes[DREAM_ENTRY][STAY_AT_ORIGIN] = origin


def compile_story(source):
    memory_paragraph = ""
    chapters, scenes = {}, {}
    combinations = list(itertools.product(ORDERS, LEDGES, ENDINGS))
    fingerprint = hashlib.sha256()
    for chapter in range(1, 64):
        body = (source / CHAPTER_FILE.format(chapter)).read_text()
        fingerprint.update(body.encode())
        title = body.splitlines()[0].split(" · ")[-1]
        ids = chapters[chapter] = []
        matches = list(SCENE.finditer(body))
        for index, match in enumerate(matches):
            key, label = match.groups()
            if key != f"{chapter:02}.{index + 1:02}":
                raise ValueError(key)
            ids.append(key)
            end = matches[index + 1].start() if index + 1 < len(matches) else len(body)
            timing, *content = [s.strip() for s in body[match.end():end].splitlines()
                                if s.strip() and not s.startswith("## ")]
            _, _, _, fight, party = map(int, TIMING.fullmatch(timing).groups())
            scene = scenes[key] = dict(title=label, chapter=title)
            if fight:
                (enemy,) = [name for name in SPECIES if name in content[0]]
                scene.update(enemy=enemy, species=SPECIES[enemy])
            if party:
                scene.update(party=("키란", "마엘") if key == FIRST_PARTY else PARTY)
            if key in RETURN:
                scene.update(disband=True)
            if key == MEMORY:
                memory_paragraph = content[0]
            variants = [read_lines(key, content, choice) for choice in combinations]
            if not variants[0]:
                raise ValueError(key)
            if all(lines == variants[0] for lines in variants):
                scene.update(lines=variants[0])
            else:
                scene.update(variants=variants)
    routes = [dict(choices=choice, scenes=route(chapters, *choice)) for choice in combinations]
    if set(scenes) != {key for path in routes for key in path["scenes"]}:
        raise ValueError("어느 경로에서도 도달할 수 없는 장면")
    game = dict(decisions=DECISIONS, scenes=scenes, routes=routes, initial=[OBSERVE], atlas=build_map(scenes), **bind_events(scenes))
    fingerprint.update(json.dumps(game, sort_keys=True, ensure_ascii=False).encode())
    revision = fingerprint.hexdigest()
    if revision in PROGRESS_COMPATIBILITY:
        game.update(compatibleProgressRevisions=PROGRESS_COMPATIBILITY[revision].copy())
    # 표시 전용 변경은 진행 그래프와 저장 요청 키를 바꾸지 않는다.
    allow_dream_reading_at_origin(scenes, routes)
    show_interview_history(scenes, routes)
    restore_memory_handoff(scenes[MEMORY]["variants"], memory_paragraph)
    paper = scenes[PAPER_SCENE]
    paper.update(variants=paper_variants(paper.pop("lines"), combinations))
    show_reading_book_action(scenes[READING_BOOK]["variants"], combinations)
    for scene_id in AFTER_NARRATION:
        scene = scenes[scene_id]
        scripts = scene["variants"] if "variants" in scene else [scene["lines"]]
        for lines in scripts:
            if len(lines) < 2 or lines[0]["speaker"] or not lines[1]["speaker"]:
                raise ValueError(f"{scene_id} 첫 지문과 대화 위치를 확인하세요.")
            lines[0].update(picture=TEXT_ONLY)
    hand = scenes[OFFERED_HAND]["lines"]
    if len(hand) != 4 or hand[-1]["speaker"]:
        raise ValueError("59.02 마지막 손짓 지문을 확인하세요.")
    for line in hand[:-1]:
        line.update(picture=TEXT_ONLY)
    # 새녘의 대답까지는 그림을 숨기고 문이 다시 열리는 지문에서 공개한다.
    ending = scenes[FINAL_SMILE]["lines"]
    if len(ending) != 5 or ending[-1]["speaker"]:
        raise ValueError("63.11 마지막 지문 위치를 확인하세요.")
    for line in ending[:-1]:
        line.update(picture=TEXT_ONLY)
    for scene_id in HOLD_SCENES:
        scenes[scene_id].update(picture=HOLD_PICTURE)
    for scene_id in TEXT_ONLY_SCENES:
        scenes[scene_id].update(picture=TEXT_ONLY)
    return dict(revision=revision, **game)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    story = compile_story(args.source)
    with NamedTemporaryFile(mode="w", dir=args.output.parent, delete=False) as stream:
        json.dump(story, stream, ensure_ascii=False)
    Path(stream.name).replace(args.output)
    print(len(story["scenes"]), len(story["routes"]), story["revision"])
