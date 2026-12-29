"""편집기, 관리 CLI와 MCP가 공유하는 비공개 에피소드 검수 이력."""
import fcntl
import hashlib
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from workflow.common.story_paths import GARAM_WORKSPACE_PATH
from tempfile import NamedTemporaryFile

READ = 'hermes-story-review-read'
APPEND = 'hermes-story-review-append'
COMMANDS = (READ, APPEND)
EPISODE_PATTERN = r'^CS-GARAM-EP([0-9]{2})$'
MAX_NOTE = 16000
MAX_BYTES = 400000
ASSETS_ROOT = 'SLIME_ASSETS_ROOT'
EPISODES = 'episodes'
REVIEWS = Path('.qa/garam/character-story/reviews')
LOG_NAME = 'ep{}-illustration-review-main.md'


def log_path(episode, workspace: Path) -> Path:
    """작품 원고로 에피소드를 확인하고 로컬 검수 폴더만 반환한다."""
    root = workspace / GARAM_WORKSPACE_PATH
    match = re.fullmatch(EPISODE_PATTERN, episode) if isinstance(episode, str) else None
    if not match or not any((root / EPISODES).glob(match[1] + '-*.md')):
        raise ValueError('등록된 에피소드를 선택하세요.')
    folder = workspace / REVIEWS
    path = folder / LOG_NAME.format(match[1])
    if folder.resolve() != workspace.resolve() / REVIEWS or path.is_symlink():
        raise ValueError('검수 기록의 링크 경로를 사용할 수 없습니다.')
    return path


def snapshot(episode, raw):
    return dict(episode=episode, source_hash=hashlib.sha256(raw).hexdigest(), report=raw.decode())


def append_note(path, previous, payload):
    """기준 판본이 일치할 때만 새 기록을 더한다. 교체 전 실패하면 기존 파일을 보존한다."""
    note = payload['note']
    if not isinstance(note, str) or not note.strip() or len(note) > MAX_NOTE or '\x00' in note:
        raise ValueError('검수 내용을 1~16,000자로 입력하세요.')
    if payload['source_hash'] != previous['source_hash']:
        raise ValueError('검수 기록이 변경됐습니다. 새로 읽고 작성 내용을 확인하세요.')
    title = f"# {previous['episode']} 삽화 검수 기록\n\n문서 버전: main\n"
    stamp = datetime.now(timezone.utc).isoformat(timespec='seconds')
    raw = ((previous['report'] or title) + f'\n## {stamp}\n\n{note.strip()}\n').encode()
    if len(raw) > MAX_BYTES:
        raise ValueError('검수 기록 용량을 초과했습니다.')
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
        try:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)
    return snapshot(previous['episode'], raw)


def review_command(command, payload, *, root=None):
    """같은 디렉터리에서 비교와 추가를 직렬화한다. 호출자는 파일명을 지정할 수 없다."""
    fields = {'episode'} if command == READ else {'episode', 'source_hash', 'note'}
    if command not in COMMANDS or not isinstance(payload, dict) or set(payload) != fields:
        raise ValueError('검수 요청 필드를 확인하세요.')
    assets = Path(os.environ.get(ASSETS_ROOT, Path(__file__).resolve().parents[3] / 'slime-assets'))
    episode = payload['episode']
    path = log_path(episode, root or assets.parent)
    if command == READ and not path.parent.exists():
        return snapshot(episode, b'')
    if command == APPEND:
        path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX if command == APPEND else fcntl.LOCK_SH)
        previous = snapshot(episode, path.read_bytes() if path.exists() else b'')
        return previous if command == READ else append_note(path, previous, payload)
    finally:
        os.close(descriptor)
