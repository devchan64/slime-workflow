"""원고와 로컬 실행본을 읽어 작품별 분류 경로와 실행 ID의 대응을 출력한다."""
import json
import re
from collections import Counter
from argparse import ArgumentParser
from scripts.story_review import select_records

from scripts.story_review import GAME_RELEASE, WORKSPACE, review
from workflow.common.story_paths import STORY_WORKSPACE_PATH

ROOT = WORKSPACE / STORY_WORKSPACE_PATH
LOCAL = WORKSPACE / 'slime-server/.local'
GARAM = 'garam'
CHAPTER_STORIES = {'trace': '트레이스', 'saenyeok': '새녘', 'feinn': '페인'}
CHAPTER_FILES = 'chapter-*-main.md'
LOCAL_FILE = '{}-story.json'
PART_TITLE = re.compile(r'^# (.+?) 편 제(\d+)부 (\d+장(?: [가-힣])?) · (.+)$')
EVENT_TITLE = re.compile(r'^## 사건 (\d+) · (.+)$')
SCENE_TITLE = re.compile(r'^### (\d+\.\d+) · (.+)$')
EVENT_PREFIX = '## 사건 '
SCENE_PREFIX = re.compile(r'^### \d')
LEVELS = STORY, PART, CHAPTER, EVENT, SCENE = ('story', 'part', 'chapter', 'event', 'scene')
INDEX = 'index'
SCENES = 'scenes'
OPENING = 'opening'
KEY = 'classification_id'
PARENT = 'parent_id'
LEVEL = 'level'
ID_FILE = 'classification-ids-main.json'
ID_SUFFIX = {STORY: '', PART: r'-PT[0-9]{2}', CHAPTER: r'-CH[0-9]{3}',
             EVENT: r'-EV[0-9]{3}', SCENE: r'-SC[0-9]{4}'}
STORY_PREFIX = 'CS-'
SCENE_SCRIPT = 'script'
SCRIPT_ID = 'sceneId'
TEMPLATE = '{}/{}/{}'


def chapter_rows(name, title, files):
    """원고 순서로 계층을 생성한다. 지역 번호는 소속 장 안에서만 유일하다."""
    yield dict(classification_id=name, parent_id=None, title=title, level=STORY)
    parts = set()
    for file in files:
        lines = file.read_text(encoding='utf-8').splitlines()
        match = PART_TITLE.fullmatch(lines[0]) if lines else None
        if not match or match[1] != title:
            raise ValueError(f'작품·부·장 제목 오류: {file}')
        part = TEMPLATE.format(name, PART, match[2])
        if part not in parts:
            parts.add(part)
            yield dict(classification_id=part, parent_id=name, title=f'제{match[2]}부', level=PART)
        number = file.stem.split('-')[1]
        chapter = TEMPLATE.format(name, CHAPTER, number)
        yield dict(classification_id=chapter, parent_id=part, title=match[4], level=CHAPTER,
                   source=file.name, local_number=match[3])
        event = None
        for line in lines:
            if line.startswith(EVENT_PREFIX):
                match = EVENT_TITLE.fullmatch(line)
                if not match:
                    raise ValueError(f'사건 제목 오류: {file} {line}')
                event = TEMPLATE.format(chapter, EVENT, match[1])
                yield dict(classification_id=event, parent_id=chapter, title=match[2],
                           level=EVENT, source=file.name, local_number=match[1])
            elif SCENE_PREFIX.match(line):
                match = SCENE_TITLE.fullmatch(line)
                if not event or not match or match[1].split('.')[0] != number:
                    raise ValueError(f'장면 소속 오류: {file} {line}')
                yield dict(classification_id=TEMPLATE.format(name, SCENE, match[1]),
                           parent_id=event, title=match[2], level=SCENE, source=file.name,
                           local_number=match[1])


def checked_index(name, records, runtime):
    """부모·중복을 검증한다. 실행 파일 부재와 등록 키 누락을 구분한다."""
    nodes = {}
    parents = set()
    order = Counter()
    scenes = set()
    for record in records:
        key, parent, level = record[KEY], record[PARENT], record[LEVEL]
        if key in nodes or level not in LEVELS:
            raise ValueError(f'중복 키 또는 계층 오류: {key}')
        if level == STORY:
            if nodes or parent is not None:
                raise ValueError(f'본편 소속 오류: {key}')
        elif parent not in nodes or nodes[parent][LEVEL] != LEVELS[LEVELS.index(level) - 1]:
            raise ValueError(f'부모 오류: {key}')
        order[parent] += 1
        parents.add(parent)
        row = dict(record, order=order[parent])
        nodes[key] = row
        if level == SCENE:
            original = key if name == GARAM else row['local_number']
            scenes.add(original)
            row.update(source_id=original, runtime_id=original if runtime is not None and original in runtime else None)
    empty = [k for k, row in nodes.items() if row[LEVEL] != SCENE and k not in parents]
    if empty or not nodes:
        raise ValueError(f'빈 분류: {name} {empty}')
    return dict(story=name, counts=Counter(row[LEVEL] for row in nodes.values()),
                registered=None if runtime is None else len(scenes & runtime),
                runtime_only=None if runtime is None else sorted(runtime - scenes),
                index=list(nodes.values()))


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'실행본 키 중복: {key}')
        result[key] = value
    return result


def runtime_ids(path, name):
    if not path.is_file():
        return None
    data = json.loads(path.read_bytes(), object_pairs_hook=unique_pairs)
    records = data.get(SCENES, data)
    if name == GARAM:
        records.pop(OPENING, None)
        for key, scene in records.items():
            if scene[SCENE_SCRIPT][SCRIPT_ID] != key:
                raise ValueError(f'장면 내부 ID 불일치: {key}')
    return set(records)


def classified(name, rows, mapping):
    """발급된 관리 ID만 연결한다. 정렬이나 누락으로 기존 번호를 다시 매기지 않는다."""
    remaining = dict(mapping)
    for record in rows:
        source = record[KEY]
        key = remaining.pop(source, None)
        expected = STORY_PREFIX + name.upper() + ID_SUFFIX[record[LEVEL]]
        if not isinstance(key, str) or not re.fullmatch(expected, key):
            raise ValueError(f'분류 ID 누락 또는 형식 오류: {source}')
        parent = record[PARENT]
        yield dict(record, classification_id=key, parent_id=mapping[parent] if parent else None)
    if remaining:
        raise ValueError(f'원고에 없는 분류 키: {list(remaining)}')


def build():
    yield checked_index(GARAM, review()[INDEX], runtime_ids(GAME_RELEASE, GARAM))
    for name, title in CHAPTER_STORIES.items():
        files = sorted((ROOT / name).glob(CHAPTER_FILES))
        rows = chapter_rows(name, title, files)
        mapping = json.loads((ROOT / name / ID_FILE).read_bytes(), object_pairs_hook=unique_pairs)
        records = classified(name, rows, mapping)
        yield checked_index(name, records, runtime_ids(LOCAL / LOCAL_FILE.format(name), name))


def lookup(stories, identifier):
    """관리 ID로 상위 경로와 하위 분류를 함께 찾는다."""
    for story in stories:
        if any(row[KEY] == identifier for row in story[INDEX]):
            return select_records(story[INDEX], identifier)
    raise ValueError(f'미등록 관리 ID: {identifier}')


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--lookup', help='공통 관리 ID')
    args = parser.parse_args()
    try:
        stories = list(build())
        result = lookup(stories, args.lookup) if args.lookup else stories
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (ValueError, OSError) as error:
        parser.error(str(error))
