"""등록 라벨과 같은 동료의 동작 이름을 검색·검수에서 공유한다."""
from functools import lru_cache
from threading import Lock
import yaml
from workflow.common.asset_registrations import RegistrationLoader

CHARACTER_NAMESPACE = 'character'
_companion_lock = Lock()


@lru_cache(maxsize=64)
def _companion_index(raw):
    doc = yaml.load(raw, Loader=RegistrationLoader)
    return {key: doc[key] for key in ('sprite_profiles', 'sprite_action_bindings', 'sprite_sheet_versions') if key in doc}


def companion_index(raw):
    """해시 검증을 마친 동료 원장의 검색용 표를 읽기 전용으로 공유한다."""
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


def add_companion_labels(labels, asset_root):
    """UI에 동작 이름이 없는 신규 동료는 발행된 프로필과 바인딩으로 표시한다."""
    from hashlib import sha256
    import re
    import yaml
    from workflow.common.strict_yaml import UniqueConfigLoader

    ledger = asset_root / 'ledger'
    manifest = ledger / 'manifest.yaml'
    if not manifest.is_file():
        return
    actors = yaml.load(manifest.read_bytes(), Loader=UniqueConfigLoader).get('actors', {})
    for path, digest in actors.items():
        match = re.fullmatch(r'actors/companion-([a-z][a-z0-9_-]{0,63})\.yaml', path)
        if not match:
            continue
        actor = match[1]
        prefix = f'character.{actor}.'
        if any(prefix + action in labels for action in ACTIONS):
            continue
        file = ledger / path
        if file.resolve() != file.absolute():
            raise ValueError(f'동료 원장 링크 오류: {actor}')
        raw = file.read_bytes()
        if sha256(raw).hexdigest() != digest:
            raise ValueError(f'동료 원장 해시 불일치: {actor}')
        doc = companion_index(raw)
        profile, = doc['sprite_profiles']['rows']
        if profile[:2] != [actor, 'companion']:
            raise ValueError(f'동료 프로필 불일치: {actor}')
        name = profile[2]
        if (profile[4] is not False or not isinstance(name, str) or not name.isprintable()
                or name != name.strip() or not re.search('[가-힣]', name)):
            continue
        for owner, _, action, identifier, *_ in doc['sprite_action_bindings']['rows']:
            if owner == actor and action in ACTIONS and identifier == prefix + action:
                labels.setdefault(identifier, f'{name} · {ACTIONS[action]}')
