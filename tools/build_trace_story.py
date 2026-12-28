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
    "17.01": REEDS, "18.01": MARKET, "19.01": HEARTH, "20.01": MARKET, "22.05": MOON,
    "22.06": REEDS, "22.07": LEDGE, "22.09": VALLEY, "24.01": HEARTH, "25.02": MOON,
    "25.12": REEDS, "26.02": MOON, "26.12": REEDS, "27.01": REEDS, "29.04": VALLEY,
    "30.09": SLOPE, "31.01": MOON, "32.05": REEDS, "34.01": MARKET, "34.10": MOON,
    "35.01": LEDGE, "36.01": LEDGE, "37.01": LEDGE, "37.11": SLOPE, "38.01": VALLEY,
    "40.01": BANK, "41.01": LEDGE, "42.01": HEARTH, "43.06": MOON, "44.01": VALLEY,
    "45.01": MOON, "46.01": SLOPE, "47.01": HEARTH, "48.04": MARKET, "49.09": LEDGE,
    "49.10": HEARTH, "50.01": MARKET, "51.01": MOON, "52.01": REEDS, "52.05": BANK,
    "52.07": MOON, "52.12": LEDGE, "53.09": SLOPE, "53.12": HEARTH, "54.03": ROAD,
    "54.06": HEARTH, "56.01": VALLEY, "57.01": REEDS, "58.01": LEDGE,
}
# 한 접전의 후속 장면은 같은 전투의 퇴로와 결과를 다룬다.
FOX = ("ash-fox", "잿빛여우 저지")
CRAWLER = ("reed-crawler", "갈대등벌레 저지")
FIGHTS = {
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
POINTS = {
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
        if key in FIGHTS:
            species, label = FIGHTS[key]
            event.update(kind="battle", species=species, label=label)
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
        dialogue = DIALOGUE.fullmatch(line)
        if dialogue:
            yield dict(actor=dialogue[1], text=dialogue[2])
        else:
            yield dict(text=line)


def compile_story(source):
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
    bind_field_events(scenes)
    return scenes


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    story = compile_story(args.source)
    with NamedTemporaryFile(mode="w", dir=args.output.parent, delete=False) as stream:
        json.dump(story, stream, ensure_ascii=False)
    Path(stream.name).replace(args.output)
    print(len(story), "장면")
