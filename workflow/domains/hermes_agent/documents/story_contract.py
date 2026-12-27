"""스토리 등록부의 계층 순서와 장면 식별자 규칙."""

STORY_LEVEL = 'story'
PART_LEVEL = 'part'
CHAPTER_LEVEL = 'chapter'
EVENT_LEVEL = 'event'
SCENE_LEVEL = 'scene'
ACTIVE_REGISTER_STATUS = 'active'

REGISTER_LEVELS = (STORY_LEVEL, PART_LEVEL, CHAPTER_LEVEL, EVENT_LEVEL, SCENE_LEVEL)


def ordered_scene_ids(records):
    """사건 이동 전후의 순서를 비교할 수 있도록 등록부에 나타난 순서대로 장면 ID를 반환한다."""
    return [row['classification_id'] for row in records if row['level'] == SCENE_LEVEL]
