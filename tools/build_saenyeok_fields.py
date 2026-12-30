"""새녘편의 장소 순서를 유지하고 전용 필드 지형과 조사 좌표를 별도 발행한다."""
import json
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

TERRACE, RIDGE = "starwell-terrace", "dry-ridge"
# 전용 필드의 신규 전투에만 쓰는 고정 전장.
OPPONENTS = Path(__file__).with_name("saenyeok-opponents-main.json")
OPPONENT_DIRECTORY = "story-opponents"
SCENES, NAMES, BATTLE_STATS = "scenes", "names", "battleStats"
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
    TERRACE: {TREE: [(8,22),(4,21),(5,10),(17,3),(21,11),(28,19),(13,26),(26,27)],
              ROCK: [(7,12),(18,23),(21,26),(29,24),(5,6)]},
    RIDGE: {ROCK: [(27,6),(28,11),(11,10),(20,11),(24,20),(12,23),(5,17),(8,6),(26,25)],
            PINE: [(3,12),(5,6),(13,2),(25,2),(29,21),(7,23),(2,26)]},
}
STONE, DIRT, WATER, GRASS, EARTH, WALL = "I", "H", "w", "g", "e", "b"


def surface(town, x, y):
    if x in (0,31) or y in (0,31):
        return (STONE if town else DIRT) if (x,y) == (31 if town else 0,15) else WALL
    if town:
        if (x-11)**2 + (y-14)**2 <= 3:
            return WATER
        if (x in (7,15,24) or y in (5,9,15,17,23) or abs(x-y-2)<=1 or 8<=x<=12 and 21<=y<=27):
            return STONE
        return GRASS
    if (y in (18,19) and x not in (15,16)) or (x-25)**2+(y-13)**2 < 14:
        return WATER
    if y in (4,15,26) or x in (6,15,22) or x==16 and y>=17:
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
                battleStats={species:dict(hp=hp,attack=2,defense=0) for species,hp in (("ridge-boar",8),("ash-fox",6),("stone-crab",7),("beast",6),("reed-crawler",5))},
                places=[dict(mapId=key,column=x,row=y) for key,x,y in LANDMARKS])
    pack["fields"][RIDGE].update(sceneArenas=SCENE_ARENAS, storyBattlefields=json.loads(LAYOUTS.read_bytes()))
    target = Path(sys.argv[1])
    publish_opponents(target, pack[BATTLE_STATS])
    target.parent.mkdir(parents=True,exist_ok=True)
    target.with_suffix(".tmp").write_text(json.dumps(pack,ensure_ascii=False))
    target.with_suffix(".tmp").replace(target)
