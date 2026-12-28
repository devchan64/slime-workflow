"""새녘편 채택 원고의 장면과 경로별 대사를 비공개 실행 입력으로 발행한다."""
import argparse
import hashlib
import itertools
import json
from pathlib import Path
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
MEMORY = "63.06"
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
    if key == "63.08" and "먼저 깨운 경우" in line:
        del sentences[2 if ending == "먼저 깨운다" else 1]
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


def compile_story(source):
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
    return dict(revision=fingerprint.hexdigest(), **game)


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
