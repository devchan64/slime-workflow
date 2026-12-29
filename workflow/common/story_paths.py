"""가람편 분류표의 source는 작품 폴더 기준 상대 경로다."""
from pathlib import Path

CHARACTER_STORY = 'world/character-story'
STORY_WORKSPACE_PATH = Path('slime-lore') / CHARACTER_STORY
GARAM_MANUSCRIPT = CHARACTER_STORY + '/garam'
GARAM_WORKSPACE_PATH = Path('slime-lore') / GARAM_MANUSCRIPT
