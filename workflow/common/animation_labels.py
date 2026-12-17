"""등록 라벨과 같은 동료의 동작 이름을 검색·검수에서 공유한다."""

def find_animation_label(identifier, labels):
    if identifier in labels:
        return labels[identifier]
    # 동료 시트는 DB 등록 직후 별도 UI 카탈로그보다 먼저 발행될 수 있다.
    actions = {'idle': '대기', 'walk': '걷기', 'attack': '공격'}
    parts = identifier.split('.')
    if len(parts) == 3 and parts[0] == 'character' and parts[1] and parts[2] in actions:
        names = set()
        for action, title in actions.items():
            label = labels.get(f'character.{parts[1]}.{action}', '')
            name, separator, suffix = label.rpartition(' · ')
            if separator and suffix == title and any('가' <= char <= '힣' for char in name):
                names.add(name)
        if len(names) == 1:
            return f'{names.pop()} · {actions[parts[2]]}'
    return None
