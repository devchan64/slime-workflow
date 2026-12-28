"""격리된 CLI 프로세스에서 필드 조우를 비교한다. 계정·게임 DB·원장 쓰기는 사용하지 않는다."""
import argparse
import json
import random
from collections import Counter
from copy import deepcopy
from functools import cache
from hashlib import sha256
from itertools import product
from pathlib import Path
from statistics import mean
from types import SimpleNamespace
from unittest.mock import patch
from uuid import UUID

import yaml
from slime_engine import spawn
from app import loan_formation, postgres_game_combat as combat, postgres_game_support as support
from app.application import battle_turn
from app.battle_commands import Action
from app.domain import game_states as states
from app.domain.battle_footprint import SIZE, UNITS, ID, POSITION
from app.domain.spawn_count import ENEMY_COUNT, roll_spawn_count, spawn_bounds
from app.domain.vitality import starting_health
from app.map_asset_source import open_verified_map_read_snapshot, read_verified_map_source_document
from app.postgres_game_world import (
    ENCOUNTER_VERSION, MAXIMUM_PARTY_MEMBERS, SPAWN_VERSION, load_worlds, validate_spawn_capacity,
)
from story_simulation import GEAR_ROOT, PHYSICAL, RANDOM_KEYS, LIMIT, profiles

INITIAL = Path("deploy/initial-player.json")
MAP_LABEL = "map_names/{}.yaml"
KOREAN = "ko"
HERO = "hero"
NOVICE = "novice"
DEFAULT_TEAM = "hero,novice"
TEAM_SEPARATOR = ","
TRAINING_SWORD = "training-longsword"
LOAN_WRITE = "UPDATE game.player_loans SET health_state="
FORMATION = "project_formation"
RANDOMIZER = "BATTLE_POSITION_RANDOMIZER"
WEAR = "wear_weapon"
ARENA = "arena"
MAX_ROUNDS = 60
SLOTS = "slots"
GROUP = "group"
ENCOUNTER = "encounter"
ENCOUNTER_ID = "encounterId"
KIND = "kind"
ARENAS = "arenas"
DATA = "data"
TURN = "turnId"
ACTOR = "actorIndex"
ACTIONS = "spectatorActions"
AP_COST = "apCost"
HP = "hp"
SEED = "seed"
SPAWN_SEED = "spawn-{}"
ATTRIBUTES = "attributes"
SKILLS = "skills"
BODY = "body"
NAME = "name"
GEAR_CATEGORY = "category"
DURABILITY = "maxDurability"
STAT_BONUS = "statBonus"
LOADOUT = "battleSkillLoadout"
SECRET_SOURCE = "secrets"
MONSTERS = "monsters"
OUTCOME = "outcome"
ENEMIES = "enemies"
HP_LOSS = "hpLoss"
MAX_HP = "maxHp"
AP_SPENT = "apSpent"
ROUNDS = "rounds"
TRIALS = "trials"


class LoanCapture:
    """대여 동료의 전투 참가 기록만 모의 처리한다."""
    def execute(self, statement, args):
        if not statement.strip().startswith(LOAN_WRITE):
            raise RuntimeError("예상하지 못한 저장 요청입니다.")
        return SimpleNamespace(rowcount=1)


@cache
def members():
    initial = json.loads(INITIAL.read_text())
    sword = yaml.safe_load((GEAR_ROOT / f"{TRAINING_SWORD}.yaml").read_text())[DATA]
    weapon = dict(definitionId=TRAINING_SWORD, category=sword[GEAR_CATEGORY],
                  currentDurability=sword[DURABILITY], **sword[STAT_BONUS])
    _, novice, _, skills = loan_formation.catalog()
    options = {
        HERO: dict(name="주인공", attributes=dict(initial[ATTRIBUTES], body=2),
                   skills=initial[SKILLS], battleSkillLoadout=initial[LOADOUT],
                   equipmentLoadout=dict(slots=dict(main_hand=weapon))),
        NOVICE: dict(name=novice[NAME], skills=skills,
                     attributes={key: novice[key] for key in initial[ATTRIBUTES]}),
    }
    for _, profile in profiles():
        key = f"{profile[ATTRIBUTES][BODY]}/{profile[SKILLS][PHYSICAL]}"
        options[key] = dict(profile, name=key)
    for profile in options.values():
        profile[HP] = starting_health(profile[ATTRIBUTES][BODY])
    return options


def party_members(team):
    keys = [key.strip() for key in team.split(TEAM_SEPARATOR)]
    policy, _, guilds, _ = loan_formation.catalog()
    if not 1 <= len(keys) <= policy[MAXIMUM_PARTY_MEMBERS] or keys[0] == NOVICE:
        raise ValueError(f"파티는 주인공부터 1~4명으로 지정하세요. {team}")
    if any(key not in members() for key in keys):
        raise ValueError(f"등록되지 않은 파티원입니다. --list로 확인하세요. {team}")
    hero = deepcopy(members()[keys[0]])
    selected = []
    for index, key in enumerate(keys[1:], 2):
        data = deepcopy(members()[key])
        owner = str(UUID(int=100 + index))
        source = owner
        if key == NOVICE:
            source, owner = loan_formation.NOVICE, None
            data.update(guildSource=dict(candidateId=source, guildId=next(iter(guilds))))
        loan = dict(id=str(UUID(int=index)), owner_account_id=owner, source_player_id=source,
                    snapshot=data, equipment_state=None)
        member = dict(name=data[NAME], sourceKind=loan_formation.source_kind(loan))
        selected.append((loan, dict(hp=data[HP]), member))
    hero.update(borrowedPartyLoanIds=[loan[ID] for loan, _, _ in selected])
    return hero, selected


def wear_copy(db, player, battle, now):
    unit = battle[UNITS][0]
    unit.update(baseStats=player[DATA])
    combat.wear_support_weapon(battle, unit)
    return False


def fight(field, monster, board, team, count, seed):
    """각 실험은 독립 사본으로 시작한다. 패치한 난수와 대여 처리기는 예외 때도 복구한다."""
    hero, loans = party_members(team)
    target = deepcopy(monster)
    target[ENEMY_COUNT] = count
    hero.update(mode=states.PLAYER_FIELD, position=target[POSITION])
    player = dict(id=str(UUID(int=1)), channel=field[NAME], data=hero)
    rng = random.Random(seed)
    with (patch.object(spawn, RANDOMIZER, random.Random(seed)),
          patch.object(loan_formation, FORMATION, return_value=(loans, [])),
          patch.object(combat, ARENA, return_value=deepcopy(board)),
          patch.object(combat, SECRET_SOURCE, SimpleNamespace(choice=lambda _: board[ID], randbelow=rng.randrange)),
          patch.object(battle_turn, WEAR, wear_copy)):
        battle = combat.start(player, field, target, 0)
        for key in RANDOM_KEYS:
            battle[key][SEED] = sha256(f"{key}{seed}".encode()).hexdigest()
        support.deploy(LoanCapture(), player, battle, 0, {field[NAME]: field})
        allies = battle[UNITS][:1 + len(loans)]
        if len(battle[UNITS]) != len(allies) + count:
            raise ValueError("전투 편성과 요청 인원이 다릅니다.")
        spent = 0
        outcome = None
        for _ in range(MAX_ROUNDS):
            turn = battle[TURN]
            action = Action(type=states.ACTION_AUTO_TURN, turnId=turn, battleId=battle[ID])
            outcome = battle_turn.perform(None, player, field, {}, battle, action, 0)
            spent += sum(event.get(AP_COST, 0) for event in battle[ACTIONS]
                         if event[TURN] == turn and event[ACTOR] < len(allies))
            if outcome:
                break
        return dict(seed=seed, enemies=count, outcome=outcome or LIMIT, rounds=turn,
                    hpLoss=sum(unit[MAX_HP] - unit[HP] for unit in allies), apSpent=spent)


def catalog(fields, worlds):
    result = {}
    for name, field in fields.items():
        if ARENAS not in field:
            continue
        label = read_verified_map_source_document(MAP_LABEL.format(name))[DATA][KOREAN]
        groups = {}
        for monster in worlds[name][MONSTERS]:
            slot = field[SLOTS][monster[ID]]
            group = slot[GROUP]
            key = group.get(ENCOUNTER_ID, group[KIND])
            groups.setdefault(key, (slot[ENCOUNTER], monster))
        result[name] = (label, groups, field[ARENAS])
    return result


def select_maps(index, names):
    lookup = {alias: key for key, (label, _, _) in index.items() for alias in (key, label)}
    if not names or any(name not in lookup for name in names):
        raise ValueError("--map에 필드 이름이나 ID를 지정하세요. --list로 조회할 수 있습니다.")
    return list(dict.fromkeys(lookup[name] for name in names))


def experiments(args, fields, index):
    """모든 조합의 편성 가능 여부를 먼저 확인한 뒤 시드별로 파티와 적 수를 비교한다."""
    jobs = []
    for name in select_maps(index, args.map):
        label, groups, arenas = index[name]
        if not groups:
            raise ValueError(f"{label}은 배치 보류 중입니다.")
        for arena_id in args.arena or arenas:
            if arena_id not in arenas:
                raise ValueError(f"{label}에 없는 전장입니다. {arena_id}")
            board = combat.arena(fields[name], arena_id)
            for key, team in product(args.encounter or groups, args.party or [DEFAULT_TEAM]):
                if key not in groups:
                    raise ValueError(f"{label}에 없는 조우입니다. {key}")
                entry, monster = groups[key]
                minimum, maximum = spawn_bounds(entry)
                _, loans = party_members(team)
                counts = range(minimum, maximum + 1) if args.sweep else args.count or [None]
                for fixed in counts:
                    try:
                        validate_spawn_capacity(board, len(loans) + 1, entry[SIZE], fixed or maximum)
                    except ValueError as error:
                        raise ValueError(f"{label} {arena_id} {key} {team} {fixed or maximum}마리 · {error}") from error
                    jobs.append((name, key, monster, arena_id, board, team, fixed, entry))
    for name, key, monster, arena_id, board, team, fixed, entry in jobs:
        minimum, maximum = spawn_bounds(entry)
        trials = []
        for seed in range(args.seed, args.seed + args.runs):
            count = fixed
            if count is None:
                count = roll_spawn_count(entry, rng=random.Random(SPAWN_SEED.format(seed)))
            trials.append(fight(fields[name], monster, board, team, count, seed))
        wins = sum(t[OUTCOME] == states.BATTLE_WIN for t in trials)
        yield dict(map=name, arena=arena_id, encounter=key, party=team, fixedCount=fixed,
                   spawnVersion=fields[name][SPAWN_VERSION], encounterCatalogVersion=fields[name][ENCOUNTER_VERSION],
                   seed=args.seed, runs=args.runs, outsideLedger=fixed is not None and not minimum <= fixed <= maximum,
                   bounds=[minimum, maximum], counts=dict(Counter(t[ENEMIES] for t in trials)),
                   winPercent=round(100 * wins / len(trials), 2),
                   limits=sum(t[OUTCOME] == LIMIT for t in trials),
                   hpLoss=round(mean(t[HP_LOSS] for t in trials), 2),
                   apSpent=round(mean(t[AP_SPENT] for t in trials), 2),
                   rounds=round(mean(t[ROUNDS] for t in trials), 2), trials=trials)


def positive(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("1 이상이어야 합니다.")
    return number


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true", help="필드·전장·조우·파티원 목록")
    parser.add_argument("--map", action="append", help="필드 ID 또는 한글 이름")
    parser.add_argument("--arena", action="append", help="전장 ID, 기본은 선택 필드의 전체 전장")
    parser.add_argument("--encounter", action="append", help="조우 ID, 기본은 필드 전체 조우")
    counts = parser.add_mutually_exclusive_group()
    counts.add_argument("--sweep", action="store_true", help="조우별 원장 최소부터 최대까지 인원별로 비교")
    counts.add_argument("--count", action="append", type=positive, help="고정 적 수, 생략하면 원장 범위 추첨")
    parser.add_argument("--party", action="append", help="쉼표로 구분한 파티원, 첫 자리는 주인공")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--runs", type=positive, default=30)
    parser.add_argument("--output", type=Path, help="회차별 JSON 저장 경로")
    args = parser.parse_args()
    if not args.list and not args.map:
        parser.error("--list 또는 --map이 필요합니다.")
    try:
        fields = {}
        with open_verified_map_read_snapshot():
            worlds = load_worlds(fields)
            index = catalog(fields, worlds)
            if args.list:
                print("파티원", *members())
                for name, (label, groups, arenas) in index.items():
                    print(label, name, {k: spawn_bounds(v[0]) for k, v in groups.items()}, *arenas)
                return
            rows = list(experiments(args, fields, index))
        if args.output:
            with args.output.open("x", encoding="utf-8") as stream:
                json.dump(rows, stream, ensure_ascii=False, indent=2)
        for row in rows:
            print(json.dumps({k: v for k, v in row.items() if k != TRIALS}, ensure_ascii=False))
    except (ValueError, OSError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
