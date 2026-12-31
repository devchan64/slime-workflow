"""채택 대본에서 장면과 다음 장 연결만 추출해 개발 서버의 비공개 실행 입력을 만든다."""
import argparse
import json
import re
from pathlib import Path
from tempfile import NamedTemporaryFile

CHAPTER_FILE = "chapter-{:02}-main.md"
CHAPTERS = range(1, 59)
SCENES_PER_CHAPTER = 12
SCENE = re.compile(r"^### (\d\d\.\d\d) · (.+)$", re.M)
LINK = re.compile(r"\[([^\]]+)\]\(chapter-(\d\d)-main.md\)")
DURATION = re.compile(r"^[\d /]+분$")
CHOICE_MARKER = "[선택"
CHOICE_LINE = re.compile(r"^\[선택 (\d\d\.\d\d)\] (.+)$")
REQUIRES_CHOICE = "requiresChoice"
DIALOGUE = re.compile(r"^\*\*(.+?)\*\*\s*(.+)$")
SECTION = "## "
FOOTER = "\n---\n"
ENDING_CHAPTERS = {56, 57, 58}
CONDITIONAL = {15: {7: 16, 8: 17}, 55: {44: 56, 45: 57, 46: 58}}


# 장소가 바뀌는 첫 장면부터 적용한다. 회상이나 대사에 등장한 지명은 이동 목적지가 아니다.
MARKET, MOON, BANK, REEDS, LEDGE, VALLEY, SLOPE, HEARTH, ROAD, PASS = range(10)
PLACES = (
    ("waterknot", "물매듭"), ("moonstone-flat", "달돌밭"), ("rope-bank", "줄둑"),
    ("reed-knee", "풀무릎"), ("white-ledge", "흰턱"), ("upper-valley", "윗골"),
    ("stone-slope", "돌비탈"), ("first-hearth", "첫솥터"), ("basket-road", "광주릿길"),
    ("potpass", "솥고개"),
)
TRAVEL = {
    "01.01": MARKET, "02.03": MOON, "03.02": BANK, "03.03": REEDS, "04.05": LEDGE,
    "04.12": MOON, "05.12": MARKET, "07.01": MOON, "08.01": REEDS, "09.01": MARKET,
    "10.01": LEDGE, "10.06": VALLEY, "13.07": REEDS, "15.01": MARKET, "16.01": LEDGE,
    "17.01": REEDS, "18.01": MARKET, "19.01": HEARTH, "20.01": MARKET, "20.05": MOON, "20.10": MARKET, "22.05": MOON,
    "22.06": REEDS, "22.07": LEDGE, "22.09": VALLEY, "24.01": HEARTH, "25.02": MOON,
    "25.12": REEDS, "26.02": MOON, "26.12": REEDS, "27.01": REEDS, "29.04": VALLEY,
    "30.09": SLOPE, "31.01": MOON, "32.05": REEDS, "34.01": MARKET, "34.10": MOON,
    "35.01": MOON, "35.12": LEDGE, "36.01": MOON, "36.12": LEDGE, "37.01": LEDGE, "37.11": SLOPE, "38.01": VALLEY,
    "40.01": BANK, "41.01": LEDGE, "42.01": HEARTH, "43.06": MOON, "44.01": VALLEY,
    "45.01": MOON, "46.01": SLOPE, "47.01": HEARTH, "48.04": MARKET, "49.09": LEDGE,
    "49.10": HEARTH, "50.01": MARKET, "51.01": MOON, "52.01": REEDS, "52.05": BANK,
    "52.07": MOON, "52.12": LEDGE, "53.09": SLOPE, "53.12": HEARTH, "54.03": ROAD,
    "54.06": HEARTH, "56.01": VALLEY, "57.01": REEDS, "58.01": LEDGE,
}
# 한 접전의 후속 장면은 같은 전투의 퇴로와 결과를 다룬다.
FOX = ("ash-fox", "잿빛여우 저지")
CRAWLER = ("reed-crawler", "갈대등벌레 저지")
TRAP_GUARD_SCENE = "20.05"
FIGHTS = {
    TRAP_GUARD_SCENE: FOX,
    "04.07": FOX, "14.03": CRAWLER, "28.05": CRAWLER, "37.07": FOX,
    "39.07": FOX, "41.05": FOX, "44.03": FOX, "45.06": FOX, "46.07": FOX,
    "53.06": FOX, "58.07": FOX,
}
SAMPLES = {
    "01.02": "빈 통의 마른 잎과 흙띠", "02.10": "홈에 떨어진 잎 조각",
    "03.10": "갈대등벌레의 빈 껍질", "08.07": "속이 빈 흰 조각",
    "22.06": "물금이 남은 갈대", "28.08": "바구니 손잡이", "49.09": "흰턱의 재",
    "51.04": "마른 껍질", "54.03": "덧신 바닥의 재",
}
TRAP_STEPS = {
    "07.05": ("setup", "받침을 대고 접이식 덫 설치"),
    "07.06": ("capture", "그림자가 떨어질 때 두 번째 고리 닫기"),
    "07.07": ("handover", "두 핵을 확인하고 살아 있는 슬라임 인계"),
}
# 같은 생물을 계류하거나 통을 바꿔도 잡은 횟수는 늘지 않는다.
HUNTS = {
    "20.06": ("setup", "물에 비친 두 몸의 경계를 맞춰 덫 놓기"),
    "20.07": ("capture", "그물코와 신호를 맞춰 한 마리 잡기"),
    "20.09": ("release", "같은 물가에서 통문 열기"),
    "24.06": ("setup", "한 몸만 들어오는 자리에 연습 덫 놓기"),
    "24.07": ("capture", "손을 펴서 빗장에게 신호 보내기"),
    "24.08": ("release", "현장에서 놓아주고 빈 통 보이기"),
    "35.06": ("setup", "고정대를 낮춰 문턱 비우기"),
    "35.07": ("capture", "잠금쇠를 걸고 양옆 확인하기"),
    "35.09": ("release", "풀 그늘 쪽으로 통을 기울여 방사하기"),
    "38.09": ("setup", "덫을 닫을 줄을 그물코에게 넘기기"),
    "38.10": ("capture", "바깥 두 몸을 남기고 한 마리 가두기"),
    "38.12": ("release", "원래 그늘에 돌려보내기"),
    "56.05": ("setup", "좁은 홈 앞에 통 기울이기"),
    "56.06": ("capture", "양쪽 고리를 내려 한 마리 잡기"),
    "56.07": ("release", "좁은 홈 밖에서 놓아주기"),
}
# 오답은 장면에 머무른다. 정답은 서버에서만 판정한다.
CHECKS = {
    "09.01": ("그물코의 옷을 가려낼 단서는?", ["붉은 실의 색", "열쇠 주머니와 솔기의 폭"], 1),
    "20.02": ("안감 값은 어떻게 셀까?", ["재단·수선·마무리 값을 나눈다", "천 값만 센다"], 0),
    "23.06": ("가운데 돌이 낮아 둘이 함께 잡을 수 없다.", ["판자 위에 선다", "광주리를 내려놓고 건넨다"], 1),
    "27.06": ("수선감에서 같은 천을 찾아보자.", ["솔기 간격을 맞춘다", "젖은 무게만 잰다"], 0),
    "31.08": ("갈대등벌레가 먹는 자리를 확인하려면?", ["잎을 모두 거둔다", "흰 잎 하나를 눈으로 좇는다"], 1),
    "36.07": ("다리가 가려지는 동안 기록할 것은?", ["보이는 마디 수와 방향", "보이지 않는 몸의 크기"], 0),
    "42.06": ("실이 받침돌에 걸렸다.", ["실을 힘껏 당긴다", "주걱 끝을 낮춰 실을 벗긴다"], 1),
    "50.01": ("세 번째 소리가 어디서 났는지 확인하자.", ["수레바퀴를 피해 가게 사이로 돈다", "저울에 통을 하나 더 얹는다"], 0),
    "55.11": ("첫 거래 때 산 슬라임은 빼고 직접 포획한 횟수는?", ["세 번", "네 번", "다섯 번"], None),
    "56.10": ("먼저 남겨 둘 몫은?", ["바깥을 살피는 사람의 몫", "통을 판 값"], 0),
    "57.11": ("일주일의 순서를 누구에게 건넬까?", ["장터의 모든 손님", "맡은 세 집에 한 장씩"], 1),
    "58.10": ("바깥길을 그릴 때 남길 것은?", ["물이 불면 돌아설 자리", "걸어 보지 않은 지름길"], 0),
}

POINTS = {
    TRAP_GUARD_SCENE: (15, 15),
    "02.03": (15, 15), "02.05": (14, 15), "02.07": (17, 15), "03.02": (15, 14),
    "03.03": (15, 17), "04.05": (14, 15), "07.05": (14, 15), "07.06": (14, 15),
    "07.07": (14, 15), "52.05": (15, 14), "53.09": (15, 17), "54.01": (14, 15),
}


def bind_field_events(scenes):
    for key, scene in scenes.items():
        if key in TRAVEL:
            place = TRAVEL[key]
        map_id, name = PLACES[place]
        event = dict(mapId=map_id, name=name)
        if key in CHECKS:
            question, answers, correct = CHECKS[key]
            scene.update(check=dict(question=question, answers=answers, correct=correct))
        if key in HUNTS:
            kind, label = HUNTS[key]
            event.update(kind=kind, label=label)
        elif key in FIGHTS:
            species, label = FIGHTS[key]
            event.update(kind="battle", species=species, label=label)
            if key == TRAP_GUARD_SCENE:
                event.update(label="덫 가까이 다가온 잿빛여우 쫓기", bypassLabel="여우를 피해 개울가로 돌아가기")
        elif key in SAMPLES:
            event.update(kind="gather", sample=SAMPLES[key], label=SAMPLES[key] + " 채집")
        elif key in TRAP_STEPS:
            kind, label = TRAP_STEPS[key]
            event.update(kind=kind, label=label)
        if key in POINTS or "kind" in event:
            column, row = POINTS.get(key, (18, 15) if key in FIGHTS else (15, 15))
            event.update(position=dict(column=column, row=row))
        scene.update(fieldEvent=event)


def reading_lines(body):
    for raw in body.splitlines():
        # 장 이동용 링크의 표시 문구만 읽기에 남긴다. 분기 대상은 footer에서 별도로 읽는다.
        line = LINK.sub(lambda match: match[1], raw.strip())
        if not line or line.startswith(SECTION) or DURATION.fullmatch(line):
            continue
        if line.startswith(CHOICE_MARKER):
            condition = CHOICE_LINE.fullmatch(line)
            if not condition:
                raise ValueError(f"잘못된 지문 선택 조건 {line}")
            yield dict(requiresChoice=condition[1], text=condition[2])
            continue
        dialogue = DIALOGUE.fullmatch(line)
        if dialogue:
            yield dict(actor=dialogue[1], text=dialogue[2])
        else:
            yield dict(text=line)


def validate_reading_choices(scenes):
    """같은 선택지 묶음의 모든 경로에 지문이 있어야 한다. 이후의 선택은 참조할 수 없다."""
    earlier_groups = {}
    for key, scene in scenes.items():
        conditions = [line[REQUIRES_CHOICE] for line in scene["lines"] if REQUIRES_CHOICE in line]
        for target in conditions:
            group = earlier_groups.get(target)
            if not group or not group.issubset(conditions) or target >= key:
                raise ValueError(f"{key} 선택 지문 누락 또는 잘못된 선행 선택 {target}")
        options = set(scene.get("options", {}))
        for option in options:
            earlier_groups[option] = options


PICTURE = "picture"
ALT = "alt"
LINES = "lines"
TEXT_ONLY = "text-only"
HOLD = "hold"
PICTURE_FIELDS = {PICTURE, ALT}
CUES = "pictureCues"
START_LINE = "startLine"
CHOICE = "choice"
CAPTURES = "captures"
OUTCOME = "outcome"
OUTCOMES = {"fight", "walk"}
CUE_FIELDS = PICTURE_FIELDS | {START_LINE, CHOICE, CAPTURES, OUTCOME}
OPTIONS = "options"
PICTURE_OPTION = "--pictures"


def picture_fields(record, location, *, stage=False):
    """그림 ID와 대체문은 함께 전달한다. 잠금 소유권은 서버에서 확인한다."""
    if PICTURE not in record and ALT not in record:
        return {}
    directive = record.get(PICTURE)
    if directive == TEXT_ONLY or (stage and directive == HOLD):
        if ALT in record:
            raise ValueError(f"{location} 표시 지시에 대체문을 붙일 수 없습니다.")
        return {PICTURE: directive}
    alt = record.get(ALT)
    if (not isinstance(directive, str) or not directive.strip() or directive == HOLD
            or not isinstance(alt, str) or not alt.strip()):
        raise ValueError(f"{location} 그림 ID와 대체문을 확인하세요.")
    return {PICTURE: directive, ALT: alt}


def validate_cues(scenes, key, cues):
    """분기 전 원고 위치와 선행 선택을 확인하고 겹치는 공개 조건을 거부한다."""
    lines = scenes[key][LINES]
    choices = {target for previous, scene in scenes.items() if previous < key
               for target in scene.get(OPTIONS, {})}
    if not isinstance(cues, list) or not cues:
        raise ValueError(f"{key} 빈 공개 지시")
    for index, cue in enumerate(cues):
        if not isinstance(cue, dict) or cue.keys() - CUE_FIELDS or ALT not in picture_fields(cue, key):
            raise ValueError(f"{key} 잘못된 그림 지시")
        start = cue.get(START_LINE)
        if type(start) is not int or not 1 <= start <= len(lines):
            raise ValueError(f"{key} 원고 행 범위 오류")
        if CHOICE in cue and cue[CHOICE] not in choices:
            raise ValueError(f"{key} 선행 선택 누락")
        if CAPTURES in cue and (type(cue[CAPTURES]) is not int or cue[CAPTURES] < 0):
            raise ValueError(f"{key} 포획 횟수 오류")
        if OUTCOME in cue and cue[OUTCOME] not in OUTCOMES:
            raise ValueError(f"{key} 전투 결과 오류")
        for earlier in cues[:index]:
            if all(field not in cue or field not in earlier or cue[field] == earlier[field]
                   for field in (CHOICE, CAPTURES, OUTCOME)):
                raise ValueError(f"{key} 중복 공개 조건")


def with_pictures(scenes, pictures):
    """분기 필터 전 원문과 화자·선택 조건이 일치할 때만 사본에 그림 지시를 합친다."""
    if not isinstance(pictures, dict):
        raise ValueError("장면별 삽화 사전이 필요합니다.")
    result = scenes.copy()
    for key, spec in pictures.items():
        if key in scenes and isinstance(spec, dict) and set(spec) == {CUES}:
            validate_cues(scenes, key, spec[CUES])
            result[key] = {**scenes[key], CUES: spec[CUES]}
            continue
        if key not in scenes or not isinstance(spec, dict) or spec.keys() - PICTURE_FIELDS - {LINES}:
            raise ValueError(f"{key} 장면 또는 삽화 지시 형식을 확인하세요.")
        scene = scenes[key]
        updated = {**scene, **picture_fields(spec, key, stage=True)}
        if LINES in spec:
            lines = spec[LINES]
            if not isinstance(lines, list) or len(lines) != len(scene[LINES]):
                raise ValueError(f"{key} 발화 수가 다릅니다.")
            updated[LINES] = []
            for number, (original, row) in enumerate(zip(scene[LINES], lines), 1):
                if not isinstance(row, dict) or {k: v for k, v in row.items() if k not in PICTURE_FIELDS} != original:
                    raise ValueError(f"{key} {number}행의 원문 또는 선택 조건이 다릅니다.")
                fields = picture_fields(row, f"{key} {number}행")
                updated[LINES].append({**original, **fields})
        result[key] = updated
    return result


def compile_story(source, *, pictures=None):
    scenes = {}
    for chapter in CHAPTERS:
        path = source / CHAPTER_FILE.format(chapter)
        body, _, footer = path.read_text().partition(FOOTER)
        chapter_title = body.splitlines()[0].split(" · ")[-1]
        sections = list(SCENE.finditer(body))
        if len(sections) != SCENES_PER_CHAPTER:
            raise ValueError(path)
        for index, section in enumerate(sections):
            key, title = section.groups()
            if key != f"{chapter:02}.{index+1:02}":
                raise ValueError(key)
            end = sections[index+1].start() if index+1 < len(sections) else len(body)
            lines = list(reading_lines(body[section.end():end]))
            if not lines:
                raise ValueError(key)
            scenes[key] = dict(title=title, chapter=chapter_title, lines=lines)
            if index+1 < len(sections):
                scenes[key].update(next=sections[index+1][1])
        links = {number+".01": label for label, number in LINK.findall(footer)}
        if chapter in CONDITIONAL:
            routes = {f"{k:02}.01": f"{v:02}.01" for k,v in CONDITIONAL[chapter].items()}
            if set(routes.values()) != set(links):
                raise ValueError(path)
            scenes[key].update(routes=routes)
        elif len(links) > 1:
            scenes[key].update(options=links)
        elif links:
            scenes[key].update(next=next(iter(links)))
        elif chapter not in ENDING_CHAPTERS:
            raise ValueError(path)
    reached = set()
    for key, scene in scenes.items():
        targets = list(scene.get("options", {})) + list(scene.get("routes", {}).values())
        if "next" in scene:
            targets.append(scene["next"])
        if any(target not in scenes or target <= key for target in targets):
            raise ValueError(key)
        reached.update(targets)
    if set(scenes) - reached != {next(iter(scenes))}:
        raise ValueError("연결되지 않은 장면")
    validate_reading_choices(scenes)
    bind_field_events(scenes)
    return scenes if pictures is None else with_pictures(scenes, pictures)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(PICTURE_OPTION, type=Path, help="명시한 장면·발화의 그림 지시 JSON")
    args = parser.parse_args()
    pictures = json.loads(args.pictures.read_text()) if args.pictures else None
    story = compile_story(args.source, pictures=pictures)
    with NamedTemporaryFile(mode="w", dir=args.output.parent, delete=False) as stream:
        json.dump(story, stream, ensure_ascii=False)
    Path(stream.name).replace(args.output)
    print(len(story), "장면")
