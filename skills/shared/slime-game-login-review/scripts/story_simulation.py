"""별도 검수 프로세스에서 서버 전투 함수를 실행한다. 게임 DB에 연결하지 않는다."""
import json
import random
from copy import deepcopy
from functools import cache
from hashlib import sha256
from pathlib import Path
from statistics import mean, median
from types import SimpleNamespace
from unittest.mock import patch

import yaml
from slime_engine import spawn
from app import postgres_game_story as story, story_companions as party, story_journey, story_playback
from app.battle_commands import Action
from app.domain.game_states import BATTLE_LOSS, BATTLE_WIN
from app.domain.vitality import starting_health
from app.map_asset_source import open_verified_map_read_snapshot
from app.postgres_game_combat import player_auto_step, turn
from app.runtime_fields import loaded_fields

GEAR_ROOT = Path("ledger/items/equipment/items")
GEAR = {"main_hand": "iron-longsword", "body": "leather-vest"}
SWORD = "longsword_technique"
PHYSICAL = "physical_activity"
SKILLS = ("longsword_crushing_cut", "longsword_sweep", "longsword_cut")
RULES = [dict(condition="ALWAYS", action="SKILL", actionId=k) for k in SKILLS]
RULES += [dict(condition="ALWAYS", action=k) for k in ("ATTACK", "APPROACH", "END_TURN")]
INSERT = "INSERT INTO game.battles"
REPLAY = dict(current_request_id="test")
PLAYER = dict(id="hero", channel="test")
RANDOM_KEYS = ("movementRandom", "damageRandom")
LIMIT = "LIMIT"
MAX_TURNS = 30
MAX_ACTIONS = 500
STAT_MIN = {"hp": 1, "attack": 0, "defense": 0}
Stage = tuple[str, str]


class BattleCapture:
    """전투 생성문 하나만 메모리에 받는다. 서버 쓰기 계약이 바뀌면 중단한다."""
    battle = None

    def execute(self, query, args):
        if self.battle is not None or not query.startswith(INSERT):
            raise RuntimeError("예상하지 못한 전투 저장 요청")
        self.battle = args[-1].obj


def profiles():
    """기존 가람편 성장 표본과 같은 순서로 만들어 동점 선택도 재현한다."""
    slots = {}
    for slot, key in GEAR.items():
        item = yaml.safe_load((GEAR_ROOT / f"{key}.yaml").read_text())["data"]
        slots[slot] = dict(category=item["category"], currentDurability=item["maxDurability"],
                           weightG=item["weightG"], definitionId=key, definitionVersion=item["version"],
                           instanceId=key, **item["statBonus"])
    for body in range(1, 21):
        equipped = dict(list(slots.items())[:max(0, body - 2)])
        maximum = min(body, 6)
        for skill in range(max(1, maximum - 2), maximum + 1):
            data = dict(attributes=dict(body=body, spirit=1 if body < 3 else 2, intellect=1),
                        hp=starting_health(body), equipmentLoadout=dict(slots=equipped),
                        skills={PHYSICAL: skill}, battleSkillLoadout=[])
            if equipped:
                data["skills"][SWORD] = skill
                data["battleSkillLoadout"] = [SWORD]
            yield story.story_combat_power(data), data


def encounters(snapshot) -> dict[Stage, dict]:
    doc, graphs = snapshot
    result = {}
    for scene, graph in graphs.items():
        for step in graph.steps.values():
            if step["op"] == party.BATTLE:
                bindings = doc["scenes"][scene]["bindings"]
                result[scene, step["id"]] = story_journey.encounter_for_step(bindings, step)
    return result


def apply_candidate(original: dict, changes: list) -> dict:
    """장면·단계·적과 기존 수치가 모두 일치할 때만 복제본을 변경한다."""
    candidate = deepcopy(original)
    seen = set()
    for change in changes:
        key = change["scene"], change["step"]
        enemy = change["enemy"]
        opponents = candidate[key].get("opponents", [])
        matches = [o for o in opponents if o.get("ko") == enemy]
        if not enemy or len(matches) != 1 or (key, enemy) in seen:
            raise ValueError(f"적 식별 실패 또는 중복 {key} {enemy}")
        seen.add((key, enemy))
        stats = matches[0]["combatStats"]
        after = change["after"]
        if stats != change["before"] or set(after) != STAT_MIN.keys():
            raise ValueError(f"기준 수치 또는 변경 필드 불일치 {key} {enemy}")
        if any(type(after[k]) is not int or after[k] < low for k, low in STAT_MIN.items()):
            raise ValueError(f"잘못된 능력치 {key} {enemy}")
        stats.update(after)
    return candidate


def fight(fields, key: Stage, encounter: dict, player_data: dict, seed: int) -> dict:
    data = deepcopy(player_data)
    capture = BattleCapture()
    field = fields[encounter["mapId"]]
    with patch.object(spawn, "BATTLE_POSITION_RANDOMIZER", random.Random(seed)):
        story.begin_battle(capture, dict(PLAYER, data=data), field, key[0],
                           SimpleNamespace(**REPLAY), deepcopy(encounter), 0, fields)
        battle = capture.battle
        for offset, name in enumerate(RANDOM_KEYS):
            if name in battle:
                battle[name]["seed"] = f"{seed * 2 + offset:064x}"
        units = battle["units"]
        for _ in range(MAX_ACTIONS):
            number = battle["turnId"]
            action = Action(battleId=battle["id"], turnId=number, endTurn=False, **player_auto_step(battle))
            outcome = turn(battle, action, data)
            if outcome or battle["turnId"] > MAX_TURNS:
                break
    if outcome and outcome not in (BATTLE_WIN, BATTLE_LOSS):
        raise ValueError(f"알 수 없는 전투 결과 {outcome}")
    return dict(seed=seed, outcome=outcome or LIMIT, turns=number, hp=units[0]["hp"],
                knockedOut=sum(u["hp"] == 0 for u in units[1:] if u["side"] == party.ALLY))


def trial(fields, catalog, route: tuple[Stage, ...], data, seed):
    """선행전 승리 후 주인공 HP만 넘긴다. 실패하면 후속 전투는 실행하지 않는다."""
    battles = []
    for index, key in enumerate(route):
        result = fight(fields, key, catalog[key], data, seed + 100 * index)
        battles.append(result)
        if result["outcome"] != BATTLE_WIN:
            break
        data = dict(data, hp=result["hp"])
    return battles


def summarize(trials):
    completed = [row for row in trials if row[-1]["outcome"] != LIMIT]
    wins = [row for row in completed if row[-1]["outcome"] == BATTLE_WIN]
    rate = len(wins) / len(completed) if completed else None
    return dict(wins=len(wins), losses=len(completed) - len(wins), limited=len(trials) - len(completed),
                winRate=rate, threeLossEstimate=(1 - rate) ** 3 if rate is not None else None,
                meanTurns=mean(sum(b["turns"] for b in row) for row in completed) if completed else None,
                medianWinHp=median(row[-1]["hp"] for row in wins) if wins else None)


def compare(fields, catalogs, route, percent, pool, seeds, sword):
    target = catalogs[0][route[-1]]["recommendedPower"]
    power, data = min(pool, key=lambda p: (abs(p[0] - target * (percent / 100)), -p[1]["skills"][PHYSICAL]))
    if sword:
        if SWORD not in data["skills"]:
            raise ValueError(f"장검 미장착 성장 표본 {route} {percent}%")
        data = dict(data, automaticPattern=dict(version=1, rules=RULES))
    results = []
    for catalog in catalogs:
        trials = [trial(fields, catalog, route, data, seed) for seed in seeds]
        results.append(dict(summary=summarize(trials), trials=trials))
    return dict(route=route, percent=percent, recommended=target, power=power, actualPercent=100 * power / target,
                player=data, baseline=results[0], candidate=results[1] if len(results) > 1 else None)


def review(output, *, routes=None, percentages=(70, 75, 80, 85, 100), start=0, count=32,
           changes=(), sword=False):
    """별도 단일 프로세스에서 호출한다. 생략한 경로는 발행본 전체를 단독전으로 검사한다."""
    path = Path(output)
    if path.exists():
        raise FileExistsError(path)
    if not percentages or count < 1 or start < 0 or any(type(p) is not int or p < 1 for p in percentages):
        raise ValueError("전투력 비율, 시작 시드, 횟수를 확인하세요.")
    with open_verified_map_read_snapshot():
        report = simulate_routes(routes, percentages, start, count, changes, sword)
    payload = json.dumps(report, ensure_ascii=False, indent=2)
    with path.open("x", encoding="utf-8") as stream:
        stream.write(payload)
    return report["rows"]


def board_key(encounter):
    return encounter["mapId"], encounter.get(story.FIXED_BATTLEFIELD)


def simulate_routes(routes, percentages, start, count, changes, sword):
    snapshot = story_playback.release()
    original = encounters(snapshot)
    if routes is None:
        routes = [(key,) for key in original]
    if not routes or any(not route for route in routes):
        raise ValueError("검수할 전투가 없습니다.")
    selected = {k: original[k] for route in routes for k in route}
    catalogs = [selected]
    if changes:
        catalogs.append(apply_candidate(selected, changes))
    fields = loaded_fields()
    pool = list(profiles())
    seeds = range(start, start + count)
    boards = {}
    for encounter in selected.values():
        key = board_key(encounter)
        if key not in boards:
            boards[key] = story.story_battlefield(fields[key[0]], encounter)

    def board_for(field, encounter):
        return boards[board_key(encounter)]

    with patch.object(story_playback, "release", lambda: snapshot), \
         patch.object(party, "encounter_party", cache(party.encounter_party)), \
         patch.object(story, "story_battlefield", board_for):
        stages = [dict(scene=k[0], step=k[1], arena=boards[board_key(e)]["id"], encounter=e,
                       companions=party.party_summary(k[0])) for k, e in selected.items()]
        rows = [compare(fields, catalogs, route, p, pool, seeds, sword)
                for route in routes for p in percentages]
    digest = sha256(json.dumps(stages, sort_keys=True).encode()).hexdigest()
    return dict(stagesSHA256=digest, stages=stages, changes=changes, start=start, count=count,
                  sword=sword, turnLimit=MAX_TURNS, rows=rows)
