"""새녘편의 장소 순서를 유지하고 전용 필드 지형과 조사 좌표를 별도 발행한다."""
import json
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

import yaml

TERRACE, RIDGE = "starwell-terrace", "dry-ridge"
# 전용 필드의 신규 전투에만 쓰는 고정 전장.
OPPONENTS = Path(__file__).with_name("saenyeok-opponents-main.json")
OPPONENT_DIRECTORY = "story-opponents"
SCENES, NAMES, BATTLE_STATS = "scenes", "names", "battleStats"
ENCOUNTERS = Path(__file__).resolve().parents[2] / "slime-server/ledger/monster_encounters/entries"
ENCOUNTER_STATS = {
    "boar.yaml": ("ridge-boar", 8),
    "fox.yaml": ("ash-fox", 6),
    "crab.yaml": ("stone-crab", 7),
    "aggro.yaml": ("beast", 6),
    "crawler.yaml": ("reed-crawler", 5),
}
ENTRY_DATA, SPECIES_ID, SIZE_CLASS = "data", "speciesId", "sizeClass"
SINGLE_CELL_SIZES = {"small", "medium"}
LAYOUTS = Path(__file__).with_name("saenyeok-battlefields-main.json")
SCENE_ARENAS = {
    "11.09": "saenyeok-11-09",
    "34.06": "saenyeok-34-06",
    "10.11": "boar-ridge-field-1",
    "11.04": "boar-ridge-field-3",
    "12.04": "boar-ridge-field-3",
    "22.09": "reed-crossing-field-1",
    "24.02": "ash-edge-field-2",
    "27.04": "boar-ridge-field-2",
    "29.08": "reed-crossing-field-1",
    "35.05": "reed-crossing-field-3",
    "37.10": "boar-ridge-field-5",
    "41.06": "reed-crossing-field-4",
    "50.02": "boar-ridge-field-6",
    "53.04": "reed-crossing-field-1",
}
SIZE = 32
KIRAN, MAEL, YEOUL = "kiran", "mael", "yeoul"
COMPANIONS = {
    KIRAN: dict(ko="키란", en="Kiran", role="defender", hp=10),
    MAEL: dict(ko="마엘", en="Mael", role="attacker", hp=16),
    YEOUL: dict(ko="여울", en="Yeoul", role="combatant", hp=14),
}
FORMATIONS = {
    "10.08": [KIRAN, MAEL], "22.07": [KIRAN, YEOUL], "27.01": [KIRAN, YEOUL],
    "37.08": [KIRAN, YEOUL], "53.01": [KIRAN, YEOUL],
}
LANDMARKS = (
    (TERRACE, 7, 5), (TERRACE, 10, 8), (TERRACE, 11, 16), (TERRACE, 6, 17),
    (TERRACE, 13, 4), (TERRACE, 4, 14), (TERRACE, 23, 5), (TERRACE, 25, 9),
    (TERRACE, 28, 15), (RIDGE, 9, 13), (RIDGE, 15, 19), (RIDGE, 6, 4),
    (RIDGE, 22, 4), (RIDGE, 27, 8), (RIDGE, 21, 14), (RIDGE, 18, 26),
    (TERRACE, 9, 23), (TERRACE, 24, 24), (TERRACE, 10, 27),
)
TREE, ROCK, PINE = "orchard-autumn-tree-v1", "mill-ridge-weathered-rock-v1", "conifer-tree-open-v1"
DECOR = {
    TERRACE: {TREE: [(9,24),(2,18),(5,10),(17,3),(30,10),(28,19),(3,3),(2,26)],
              ROCK: [(5,12),(18,23),(20,27),(29,24),(4,6)],
              "field-dry-wall-v1": [(6,2),(10,2),(21,2),(26,2),(8,18),(13,19),(6,29),(14,29)],
              "town-ground-lantern-v1": [(6,6),(15,6),(19,8),(21,8),(8,12),(14,12),(9,16),(13,16),(17,21),(22,22),(24,26)],
              "town-wood-bench-v1": [(5,15),(19,13),(26,22)],
              "town-iseulon-violet-garden-tuft-v1": [(3,8),(15,4),(21,6),(27,11),(7,14),(14,14),(4,18),(11,21),(5,25),(15,27),(22,25),(29,28)],
              "town-iseulon-round-rose-shrub-v1": [(3,13),(15,11),(24,12),(20,18),(4,24),(13,25),(18,29),(28,26)]},
    RIDGE: {ROCK: [(27,6),(29,11),(11,10),(20,11),(24,20),(12,23),(5,17),(8,6),(26,25)],
            "town-handcart-v1": [(6,2)],
            "town-rope-crates-v1": [(9,2),(19,2)],
            "town-grain-sacks-v1": [(22,2)],
            "field-mill-ridge-weathered-stones-4-v1": [(3,10),(13,13),(19,21),(4,22),(22,24),(11,29),(27,29)],
            "dry-grass-v1": [(10,6),(17,8),(5,13),(30,12),(10,22),(19,24),(5,28),(24,30)],
            "dry-grass-variant-2-v1": [(3,6),(14,12),(29,14),(8,17),(2,21),(28,24),(15,27),(9,30)],
            PINE: [(3,12),(5,6),(13,2),(25,2),(29,21),(7,23),(2,26)]},
}
STONE, DIRT, WATER, GRASS, EARTH, WALL = "I", "H", "w", "g", "e", "b"


# 북서쪽 짐터와 북동쪽 윗막에서 내려오는 산길이 여울을 건너 마른 터로 이어진다.
# 각 행의 양 끝 열을 포함한다. 지형과 이동 속성은 기존 흙길 타일을 따른다.
RIDGE_TRAIL_SPANS = {
    4: [(5, 8), (21, 23)],
    5: [(7, 7), (21, 21)],
    6: [(6, 7), (20, 21)],
    7: [(6, 6), (20, 20)],
    8: [(6, 9), (20, 27)],
    9: [(9, 9), (19, 20)],
    10: [(7, 9), (19, 19)],
    11: [(7, 7), (18, 19)],
    12: [(7, 8), (18, 18)],
    13: [(8, 10), (17, 18)],
    14: [(4, 6), (10, 11), (17, 21)],
    15: [(1, 4), (6, 7), (11, 15), (17, 17), (21, 21), (29, 30)],
    16: [(7, 11), (15, 17), (21, 21), (29, 29)],
    17: [(15, 16), (21, 29)],
    18: [(15, 16)],
    19: [(15, 16)],
    20: [(15, 16)],
    21: [(15, 15)],
    22: [(14, 15)],
    23: [(14, 16)],
    24: [(16, 17)],
    25: [(17, 17)],
    26: [(16, 19)],
    27: [(18, 18)],
    28: [(18, 20)],
    29: [(20, 20)],
}


# 별우물 북쪽 관측실과 기록실을 중앙 샘터에 잇고 남쪽 정원은 나무 둘레를 돈다.
TERRACE_STONE_SPANS = {
    3: [(7, 9), (22, 24)],
    4: [(6, 13), (21, 25)],
    5: [(6, 10), (13, 13), (21, 25)],
    6: [(9, 10), (13, 13), (23, 24)],
    7: [(10, 10), (13, 13), (23, 24)],
    8: [(10, 13), (23, 25)],
    9: [(11, 12), (17, 25)],
    10: [(11, 12), (17, 17), (25, 25)],
    11: [(10, 12), (17, 17), (25, 25)],
    12: [(9, 13), (16, 17), (25, 26)],
    13: [(8, 9), (13, 16), (26, 26)],
    14: [(4, 6), (8, 9), (13, 13), (15, 17), (26, 28)],
    15: [(6, 6), (8, 9), (13, 19), (23, 30)],
    16: [(6, 8), (10, 12), (14, 24)],
    17: [(6, 17), (23, 24)],
    18: [(10, 11), (16, 17), (23, 23)],
    19: [(10, 10), (17, 18), (23, 23)],
    20: [(9, 10), (18, 23)],
    21: [(8, 10), (23, 23)],
    22: [(8, 11), (23, 24)],
    23: [(7, 12), (23, 25)],
    24: [(7, 7), (11, 11), (23, 25)],
    25: [(7, 7), (11, 11)],
    26: [(7, 11)],
    27: [(9, 10)],
}


def surface(town, x, y):
    if x in (0,31) or y in (0,31):
        return (STONE if town else DIRT) if (x,y) == (31 if town else 0,15) else WALL
    if town:
        if (x-11)**2 + (y-14)**2 <= 3:
            return WATER
        if any(left <= x <= right for left, right in TERRACE_STONE_SPANS.get(y, ())):
            return STONE
        return GRASS
    if (y in (18,19) and x not in (15,16)) or (x-25)**2+(y-13)**2 < 14:
        return WATER
    if any(left <= x <= right for left, right in RIDGE_TRAIL_SPANS.get(y, ())):
        return DIRT
    return EARTH


def field(key):
    town = key == TERRACE
    title = ("별우물", "Starwell") if town else ("마른 능선", "Dry Ridge")
    direction, back = ("east", "west") if town else ("west", "east")
    cells = range(SIZE)
    rows = ["".join(surface(town,x,y) for x in cells) for y in cells]
    heights = [[max(0, min(2 if town else 4, (11-y)//2, x-1, 30-x)) for x in cells] for y in cells]
    objects = [dict(id="ward-tower", kind="ward-tower", position=dict(column=16,row=16))]
    for texture, points in DECOR[key].items():
        for x,y in points:
            objects.append(dict(id=f"{key}-{x}-{y}", kind="decoration", position=dict(column=x,row=y),
                                textureKey=texture,tileAnchor="center"))
    gate = dict(id=direction, target=RIDGE if town else TERRACE, direction=direction, edgeOffset=15,
                targetWaypointId=back, name="능선 길" if town else "별우물 성문")
    return dict(names=dict(ko=title[0],en=title[1]), column=int(not town), row=0,
                terrain=dict(terrainMovementVersion=2, columns=SIZE, rows=SIZE, elevations=heights, blocked=[]),
                tiles=dict(rows=rows,objects=objects), connections=[gate], arenaSource="meadow" if town else "boar-ridge")


def battle_stats(entries=ENCOUNTERS):
    """일반 조우의 체급만 가져온다. 두 칸 이상을 차지하는 종은 전장 재검토 전까지 발행하지 않는다."""
    stats = {}
    for filename, (species, hp) in ENCOUNTER_STATS.items():
        entry = yaml.safe_load((entries / filename).read_bytes())[ENTRY_DATA]
        size = entry.get(SIZE_CLASS)
        if entry.get(SPECIES_ID) != species or size not in SINGLE_CELL_SIZES:
            raise ValueError(f"{filename}의 몬스터 종과 체급을 확인하세요.")
        stats[species] = dict(hp=hp, attack=2, defense=0, sizeClass=size)
    return stats


def publish_opponents(target, stats):
    """발행 전에 전장 누락과 미등록 종을 검사한다. 오류가 나면 기존 편성을 보존한다."""
    raw = OPPONENTS.read_bytes()
    ledger = json.loads(raw)
    scenes = ledger[SCENES]
    if scenes.keys() != SCENE_ARENAS.keys():
        raise ValueError("전장과 적 편성의 장면 목록이 다릅니다.")
    for scene, lineup in scenes.items():
        if not isinstance(lineup, list) or not lineup:
            raise ValueError(f"{scene} 적 편성이 비어 있습니다.")
        for key in lineup:
            if key not in stats or not isinstance(ledger[NAMES].get(key), str) or not ledger[NAMES][key].strip():
                raise ValueError(f"{scene} 몬스터 종류와 표시 이름을 확인하세요.")
    destination = target.parent / OPPONENT_DIRECTORY / OPPONENTS.name
    destination.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=destination.parent, delete=False) as stream:
        stream.write(raw)
    Path(stream.name).replace(destination)


if __name__ == "__main__":
    pack = dict(story="saenyeok", opponentLedger=True, companions=COMPANIONS, formations=FORMATIONS, fields={key:field(key) for key in DECOR},
                battleStats=battle_stats(),
                places=[dict(mapId=key,column=x,row=y) for key,x,y in LANDMARKS])
    pack["fields"][RIDGE].update(sceneArenas=SCENE_ARENAS, storyBattlefields=json.loads(LAYOUTS.read_bytes()))
    target = Path(sys.argv[1])
    publish_opponents(target, pack[BATTLE_STATS])
    target.parent.mkdir(parents=True,exist_ok=True)
    target.with_suffix(".tmp").write_text(json.dumps(pack,ensure_ascii=False))
    target.with_suffix(".tmp").replace(target)
