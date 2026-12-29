"""가람편 외 다섯 편의 채택 원고만 편집기에 읽기 전용으로 제공한다."""
import os
from pathlib import Path
import re

from workflow.common.story_review_log import ASSETS_ROOT
from workflow.common.story_paths import STORY_WORKSPACE_PATH

MANUSCRIPT_ROUTE = '/management/assistant/story-manuscript/{story}'
SAENYEOK = 'saenyeok'
LEGACY_STORY_KEYS = {'mimyeong': SAENYEOK}
MANUSCRIPT_STORIES = frozenset({'meari', SAENYEOK, 'feinn', 'trace', 'signa'})
DEFAULT_ASSETS = Path(__file__).resolve().parents[3] / 'slime-assets'
INDEX_NAME = 'scenario-main.md'
REFERENCE_NAMES = ('routes-main.md', 'pacing-main.md')
ADOPTED_NAME = re.compile(r'[a-z0-9-]+-main\.md')
DOCUMENT_LINK = re.compile(r'\]\(([a-z0-9-]+-main\.md)\)')
VERSION = re.compile(r'^문서 버전:\s*main\b', re.MULTILINE)


def read_manuscript(story: str) -> list[dict[str, str]]:
    """한 편 안에서 색인, 기본 대본, 색인 순서의 확장 장, 분량표 순으로 읽는다."""
    story = LEGACY_STORY_KEYS.get(story, story)
    if story not in MANUSCRIPT_STORIES:
        raise ValueError('등록된 스토리를 선택하세요.')
    folder = Path(os.environ.get(ASSETS_ROOT, DEFAULT_ASSETS)).resolve().parent / STORY_WORKSPACE_PATH / story
    if folder.is_symlink():
        raise ValueError('원고 폴더 경로를 확인하세요.')
    documents = {}
    for path in sorted(folder.iterdir()):
        if not ADOPTED_NAME.fullmatch(path.name) or path.is_symlink() or not path.is_file():
            continue
        body = path.read_text(encoding='utf-8')
        if not VERSION.search(body) or not body.startswith('# '):
            raise ValueError('채택 원고의 제목과 버전을 확인하세요.')
        documents[path.name] = dict(name=path.name, title=body.splitlines()[0][2:], body=body)
    if INDEX_NAME not in documents:
        raise FileNotFoundError
    linked = DOCUMENT_LINK.findall(documents[INDEX_NAME]['body'])
    def order(name):
        if name == INDEX_NAME:
            return (0, 0)
        if name in REFERENCE_NAMES:
            return (3, REFERENCE_NAMES.index(name))
        if name.startswith(('chapter-', 'part-')):
            return (1, name)
        return (2, linked.index(name) if name in linked else len(linked))
    return [documents[name] for name in sorted(documents, key=order)]
