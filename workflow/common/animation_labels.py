"""등록 라벨과 플레이어·동료의 동작 이름을 검색·검수에서 공유한다."""
from functools import lru_cache
from threading import Lock
import re
import yaml
from workflow.common.asset_registrations import RegistrationLoader

CHARACTER_NAMESPACE = 'character'
UI_DIRECTORY = 'assets/ui'
LABEL_CATALOG = 'animation-labels.yaml'
NEW_PROFILE_NAME = 'newProfileName'
PROFILE_PATH = re.compile(r'actors/(companion|player)-([a-z][a-z0-9_-]{0,63})\.yaml')
_companion_lock = Lock()


@lru_cache(maxsize=64)
def _companion_index(raw):
    doc = yaml.load(raw, Loader=RegistrationLoader)
    return {key: doc[key] for key in ('sprite_profiles', 'sprite_action_bindings', 'sprite_sheet_versions') if key in doc}


def companion_index(raw):
    """해시 검증을 마친 캐릭터 원장의 검색용 표를 읽기 전용으로 공유한다."""
    with _companion_lock:
        return _companion_index(raw)


ACTIONS = {"idle": "대기", "walk": "걷기", "attack": "공격"}


def find_animation_label(identifier, labels):
    if identifier in labels:
        return labels[identifier]
    # 동료 시트는 DB 등록 직후 별도 UI 카탈로그보다 먼저 발행될 수 있다.
    parts = identifier.split('.')
    if len(parts) == 3 and parts[0] == CHARACTER_NAMESPACE and parts[1] and parts[2] in ACTIONS:
        names = set()
        for action, title in ACTIONS.items():
            label = labels.get(f'character.{parts[1]}.{action}', '')
            name, separator, suffix = label.rpartition(' · ')
            if separator and suffix == title and any('가' <= char <= '힣' for char in name):
                names.add(name)
        if len(names) == 1:
            return f'{names.pop()} · {ACTIONS[parts[2]]}'
    return None


def valid_profile_name(name: object) -> bool:
    return (isinstance(name, str) and 1 <= len(name) <= 64 and name.isprintable() and name == name.strip()
            and any('가' <= char <= '힣' for char in name))


def add_character_labels(labels, asset_root, *, pending_id=None):
    """UI에 동작 이름이 없는 플레이어와 동료는 발행된 프로필과 바인딩으로 표시한다."""
    from hashlib import sha256
    import yaml
    from workflow.common.strict_yaml import UniqueConfigLoader

    ledger = asset_root / 'ledger'
    manifest = ledger / 'manifest.yaml'
    if not manifest.is_file():
        return
    actors = yaml.load(manifest.read_bytes(), Loader=UniqueConfigLoader).get('actors', {})
    for path, digest in actors.items():
        match = PROFILE_PATH.fullmatch(path)
        if not match:
            continue
        kind, actor = match.groups()
        prefix = f'{CHARACTER_NAMESPACE}.{actor}.'
        if all(prefix + action in labels for action in ACTIONS):
            continue
        file = ledger / path
        if file.resolve() != file.absolute():
            raise ValueError(f'캐릭터 원장 링크 오류: {actor}')
        raw = file.read_bytes()
        if sha256(raw).hexdigest() != digest:
            raise ValueError(f'캐릭터 원장 해시 불일치: {actor}')
        doc = companion_index(raw)
        profile, = doc['sprite_profiles']['rows']
        if profile[:2] != [actor, kind]:
            raise ValueError(f'캐릭터 프로필 불일치: {actor}')
        name = profile[2]
        if profile[4] is not False or not valid_profile_name(name):
            continue
        # 등록 검사에서만 아직 발행되지 않은 동작 한 건을 가정한다.
        if pending_id and pending_id.startswith(prefix):
            action = pending_id.removeprefix(prefix)
            if action in ACTIONS:
                labels.setdefault(pending_id, f'{name} · {ACTIONS[action]}')
        for owner, _, action, identifier, *_ in doc['sprite_action_bindings']['rows']:
            if owner == actor and action in ACTIONS and identifier == prefix + action:
                labels.setdefault(identifier, f'{name} · {ACTIONS[action]}')


# 기존 호출명 호환
add_companion_labels = add_character_labels
