"""등록 스프라이트의 동작과 방향 및 동료 프로필의 재생 맥락."""

IDLE_ACTION = 'idle'
WALK_ACTION = 'walk'
READY_ACTION = 'ready'
ATTACK_ACTION = 'attack'
HURT_ACTION = 'hurt'
HIDE_ACTION = 'hide'
RELEASE_ACTION = 'release'
DOWN_LEFT_DIRECTION = 'down_left'
DOWN_RIGHT_DIRECTION = 'down_right'
BATTLE_CONTEXT = 'battle'
STORY_CONTEXT = 'story'
COMPANION_PROFILE = 'companion'
RETIRED_SPRITE_STATUS = 'retired'

COMPANION_SINGLE_SHOT_ACTIONS = (ATTACK_ACTION, HURT_ACTION)
COMPANION_BATTLE_ACTIONS = (READY_ACTION, *COMPANION_SINGLE_SHOT_ACTIONS)
COMPANION_ACTIONS = (IDLE_ACTION, WALK_ACTION, *COMPANION_BATTLE_ACTIONS)


def companion_context(action):
    """대기와 걷기는 이야기에서, 준비와 공격·피격은 전투에서 사용한다."""
    return BATTLE_CONTEXT if action in COMPANION_BATTLE_ACTIONS else STORY_CONTEXT


def sprite_clip_id(action, direction):
    return f'{action}.{direction}'
