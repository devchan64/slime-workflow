"""공식 장면 대본과 에피소드별 제작 지시에서 읽기 전용 검수 자료를 구성한다."""
import hashlib
import json
import os
import re
from collections import defaultdict
from pathlib import Path

from workflow.common.story_paths import GARAM_WORKSPACE_PATH

import yaml


GAME_RELEASE = Path('slime-server/ledger/story/garam-main.json')
HOLD_PICTURE = 'hold'
TEXT_ONLY = 'text-only'
TEXT_ONLY_FLAG = 'textOnly'
MAIN_SUFFIX = '-main'
LEGACY_SUFFIX = '-v1'
ARCHIVED_ROUTES = 'routes.json'
EPISODE_INDEX = Path('episodes/README.md')
EPISODE_PREFIX = 'CS-GARAM-EP'
EPISODE_TITLE_ROW = re.compile(
    r'^\|[ \t]*CS-GARAM-PT([0-9]{2})[ \t]*\|[ \t]*\[([^\]\n]+)\]\(', re.MULTILINE
)
CHARACTER_NAMES = 'cast/garam-character-names-main.md'
NAME_ROW = re.compile(r'^\| ([^| ]+) \| ([^| ]+) \| `[^|]+` \|$', re.MULTILINE)
SCENE_SOURCE = re.compile(r'scenes/(CS-GARAM-SC[0-9]{4})\.md')
ASSET_MANIFEST = Path('ledger/manifest.yaml')
REGISTRATION_TABLE = 'asset_registrations'
ASSET_CATALOG = Path('ledger/catalog')
STORY_CATALOG_PATTERN = 'story-garam-ep*.yaml'
STORY_PREFIX = 'cs-garam-'
ASSET_MISMATCH = 'asset_mismatch'
ARCHIVED_REVIEW_EPISODE = 'CS-GARAM-EP01'
RETIRED_STATUS = 'retired'
EXCLUDED_FRAME_LABELS = {'별도 제작 제외', '재생 및 제작 대상 제외'}
FRAME_ID_LINE = re.compile(r'^`(cs-garam-ep\d+-art-\d+)`([^\n]*)', re.M)
INSERTED_SCREEN = re.compile(r'(.+)\.\d+')


class EpisodeReviewError(ValueError):
    """편집기에 표시할 수 있는 검증 오류만 담는다."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def reference_root():
    value = os.environ.get('SLIME_SERVER_REFERENCE_ROOT')
    return Path(value).resolve() if value else Path(__file__).resolve().parents[3] / '.private/content-studio/reference'


def published_pictures(root: Path) -> dict[str, str]:
    """오프닝 별칭도 실제 파일 ID로 대조한다. 배포본이 없는 작업공간은 보관 잠금을 쓴다."""
    release = root.parents[len(GARAM_WORKSPACE_PATH.parts) - 1] / GAME_RELEASE
    if not release.is_file():
        return {}
    pictures = {}
    for key, entry in json.loads(release.read_bytes())['assets'].items():
        filename, digest = entry['path'], entry['sha256']
        if key.startswith(STORY_PREFIX) and Path(filename).stem != key:
            raise EpisodeReviewError(ASSET_MISMATCH, f'{key} 발행본의 삽화 경로가 다릅니다.')
        if filename in pictures and pictures[filename] != digest:
            raise EpisodeReviewError(ASSET_MISMATCH, f'{filename} 발행본의 삽화 해시가 중복됩니다.')
        pictures[filename] = digest
    return pictures


def resolve_locked_picture(filename: str, digest: str, registered: dict[str, str],
                           published: dict[str, str], *, catalog_releases: dict[str, str] | None = None) -> str:
    """구버전이 정리된 검수 전용 삽화는 에셋 발행 매니페스트로 채택본을 확인한다."""
    path = Path(filename)
    key = path.stem
    current = key.rsplit('-', 1)[0] + MAIN_SUFFIX
    target = str(path.with_name(current + path.suffix))
    if key.endswith(MAIN_SUFFIX):
        digest = published.get(filename, digest)
    elif key.endswith(LEGACY_SUFFIX) and filename not in registered and filename not in published:
        # 게임 발행본이 있으면 에셋 발행 정보로 불일치를 덮지 않는다.
        if digest:
            asset_digest = (catalog_releases or {}).get(target, digest)
            digest = published.get(target, asset_digest)
        filename = target
        key = current
    if not digest or registered.get(filename) != digest:
        raise EpisodeReviewError(ASSET_MISMATCH, f'{key} 삽화 등록 원장과 발행본 또는 잠금 해시가 다릅니다.')
    if key.endswith(MAIN_SUFFIX) or filename in published or target not in published:
        return key
    if not published[target] or registered.get(target) != published[target]:
        raise EpisodeReviewError(ASSET_MISMATCH, f'{current} 발행본과 삽화 등록 경로·해시가 일치하지 않습니다.')
    return current


def asset_catalog(root, *, verify_files=False):
    registered, locked, _ = review_catalog(root, verify_files=verify_files)
    return registered, locked


def verify_picture_file(assets: Path, item: dict) -> None:
    """폐기 이력은 파일을 삭제해도 남는다. 남아 있는 실물은 폐기 여부와 관계없이 대조한다."""
    filename = item['path']
    path = (assets / filename).resolve()
    if not path.is_relative_to(assets.resolve()):
        raise ValueError(f'삽화 등록 경로 오류 {filename}')
    try:
        body = path.read_bytes()
    except FileNotFoundError:
        if item.get('source', {}).get('lifecycle_status') == RETIRED_STATUS:
            return
        raise
    if hashlib.sha256(body).hexdigest() != item['sha256']:
        raise ValueError(f'삽화 실물 해시 불일치 {filename}')


def replaced_frame_ids(root: Path, missing: set[str]) -> set[str]:
    """제작 지시가 사라져도 보관 화면 전체가 다른 발행 삽화로 교체된 경우만 제외한다."""
    archive = json.loads((reference_root() / ARCHIVED_ROUTES).read_bytes())
    screens, narration, _ = published_screen_pictures(root)
    replaced = set()
    unresolved = {asset.rsplit('-', 1)[0] for asset in archive['opening'].values()}
    for scene, rows in archive['routes'].items():
        for row in rows:
            picture_id = (row['asset'] or '').rsplit('-', 1)[0]
            if picture_id not in missing:
                continue
            screen = scene, row['screen']
            current = screens.get(screen) or narration.get(screen)
            if current and current.rsplit('-', 1)[0] != picture_id:
                replaced.add(picture_id)
            else:
                unresolved.add(picture_id)
    return replaced - unresolved


def additional_release_locks(locked, published, catalog_releases):
    """보관본 이후 추가된 채택본은 게임과 에셋 양쪽의 발행 경로와 해시가 같아야 잠근다."""
    additions = set()
    for filename, digest in published.items():
        key = Path(filename).stem
        if key in locked or not key.endswith(MAIN_SUFFIX):
            continue
        if not digest or catalog_releases.get(filename) != digest:
            raise EpisodeReviewError(ASSET_MISMATCH, f'{key} 신규 삽화의 게임과 에셋 발행 경로·해시가 일치하지 않습니다.')
        additions.add(key)
    return additions


def review_catalog(root, *, verify_files=False):
    locks = reference_root() / 'ledger/character-story/asset-locks'
    if not any(locks.glob('ep*.yaml')):
        raise ValueError('삽화 잠금 보관본 누락')
    loader = getattr(yaml, 'CSafeLoader', yaml.SafeLoader)
    assets = Path(os.environ.get('SLIME_ASSETS_ROOT', root.parents[len(GARAM_WORKSPACE_PATH.parts) - 1] / 'slime-assets'))
    catalog = assets / ASSET_CATALOG
    manifest = assets / ASSET_MANIFEST
    files = {}
    if manifest.is_file():
        tables = yaml.load(manifest.read_bytes(), Loader=loader)['tables']
        files = tables[REGISTRATION_TABLE]['files']
    catalog_releases = {}
    registered = {}
    retired = set()
    for path in sorted(catalog.glob(STORY_CATALOG_PATTERN)):
        body = path.read_bytes()
        expected = files.get(path.relative_to(manifest.parent).as_posix())
        released = expected == hashlib.sha256(body).hexdigest()
        for item in yaml.load(body, Loader=loader)['registrations']:
            filename = item['path']
            key = item['managementId'].removeprefix('image.backend.story.') + '-' + item['version']
            if Path(filename).stem != key or filename in registered or filename in retired:
                raise EpisodeReviewError('invalid_asset', f'{path.name} · {Path(filename).name} — 삽화 등록 경로와 관리 ID, 버전을 확인하세요.')
            if verify_files:
                verify_picture_file(assets, item)
            # 폐기 이력의 실물 검사는 유지하되 보관 잠금은 현행 등록으로만 해석한다.
            if item.get('source', {}).get('lifecycle_status') == RETIRED_STATUS:
                retired.add(filename)
                continue
            registered[filename] = item['sha256']
            if released:
                catalog_releases[filename] = item['sha256']
    published = published_pictures(root)
    if retired.intersection(published):
        raise EpisodeReviewError(ASSET_MISMATCH, f'게임 발행본이 폐기된 삽화를 참조합니다. {sorted(retired.intersection(published))}')
    excluded = set()
    frames = production_frames(root, excluded=excluded)
    published_ids = {Path(name).stem.rsplit('-', 1)[0] for name in published}
    missing = {Path(name).stem.rsplit('-', 1)[0] for name in registered} - frames.keys() - published_ids
    if missing and published:
        removed = replaced_frame_ids(root, missing)
        excluded.update(removed)
        registered = {name: digest for name, digest in registered.items()
                      if Path(name).stem.rsplit('-', 1)[0] not in removed}
    effective = set()
    replacements = {}
    for path in sorted(locks.glob('ep*.yaml')):
        document = yaml.load(path.read_bytes(), Loader=loader)
        for filename, digest in document['data'].values():
            # 제작 제외가 명시되고 실제 배포본에서도 빠진 경우에만 과거 잠금을 건너뛴다.
            picture_id = Path(filename).stem.rsplit('-', 1)[0]
            if published and picture_id in excluded and picture_id not in published_ids:
                continue
            current = resolve_locked_picture(filename, digest, registered, published,
                                             catalog_releases=catalog_releases)
            effective.add(current)
            previous = Path(filename).stem
            if previous != current:
                replacements[previous] = current
    effective.update(additional_release_locks(effective, published, catalog_releases))
    return {Path(filename).stem for filename in registered}, effective, replacements


ScreenPictures = dict[tuple[str, str], str | None]


def published_screen_pictures(root: Path, *, holds=None) -> tuple[ScreenPictures, ScreenPictures, set[str]]:
    """보관 경로표 이후 다른 삽화를 재사용한 화면은 배포본의 명시적 연결만 따른다."""
    release = root.parents[len(GARAM_WORKSPACE_PATH.parts) - 1] / GAME_RELEASE
    if not release.is_file():
        return {}, {}, set()
    bindings = {}
    narration = {}
    document = json.loads(release.read_bytes())
    for scene_id, scene in document.get('scenes', {}).items():
        screens = scene.get('bindings', {}).get('illustrations', {}).get('screens', {})
        for screen, key in screens.items():
            # 분기 직후에는 경로마다 직전 그림이 달라 명시적 교체가 없다.
            if key == HOLD_PICTURE:
                if holds is not None:
                    holds.add((scene_id, screen))
                continue
            bindings[scene_id, screen] = None if key == TEXT_ONLY else scene['pictures'][key]['asset']
        # 대사 화면은 단계별로 1부터 번호를 매긴다. 별도 검수 구도가 있는 화면은 보존한다.
        for step, lines in scene.get('bindings', {}).get('narration', {}).items():
            if not isinstance(lines, list):
                continue
            for index, line in enumerate(lines, 1):
                picture = line.get('picture') or screens.get(step)
                if picture and picture != HOLD_PICTURE:
                    screen = f'{step}.{index}'
                    narration[scene_id, screen] = None if picture == TEXT_ONLY else scene['pictures'][picture]['asset']
    return bindings, narration, set(document.get('assets', {}))


def renamed_scene_title(root, source, archived, actual, titles):
    """장면 ID와 나머지 표제는 고정하고 채택 대조표에 있는 소유격 인명 변경만 인정한다."""
    match = SCENE_SOURCE.fullmatch(source)
    names = root / CHARACTER_NAMES
    if not match or names.is_symlink() or not names.is_file():
        raise ValueError('장면 표제 불일치')
    scene = match[1]
    old_title = titles.get(scene, '')
    old_name, suffix, rest = old_title.partition('의 ')
    mapping = dict(NAME_ROW.findall(names.read_text(encoding='utf-8')))
    if not suffix or old_name not in mapping or archived != f'# {scene} {old_title}':
        raise ValueError('장면 표제 불일치')
    current = mapping[old_name] + suffix + rest
    if actual != f'# {scene} {current}':
        raise ValueError('장면 표제 불일치')
    return current


def story_routes(root, *, review_episode=None, replacements=None):
    if replacements is None:
        _, _, replacements = review_catalog(root)
    reference = reference_root()
    data = json.loads((reference / ARCHIVED_ROUTES).read_bytes())
    for source, title in data.pop('sources').items():
        path = root / source
        if not path.is_file() or not path.resolve().is_relative_to(root.resolve()) or path.resolve() != root.resolve() / source:
            raise ValueError('검수 원본 누락 또는 링크')
        if title:
            with path.open(encoding='utf-8') as stream:
                actual = stream.readline().rstrip('\r\n')
                if actual != title:
                    data['scenes'][path.stem] = renamed_scene_title(root, source, title, actual, data['scenes'])
    scenes = {p.stem for p in (root / 'scenes').glob('CS-GARAM-SC[0-9][0-9][0-9][0-9].md')}
    if scenes != set(data.pop('sceneIds')):
        raise ValueError('등록부 장면 불일치')
    holds = set()
    published, narration, _ = published_screen_pictures(root, holds=holds)
    for scene, rows in data['routes'].items():
        previous = {}
        for row in rows:
            asset = row['asset']
            screen = (scene, row['screen'])
            # 합류 화면은 같은 경로의 직전 단계 기본 그림을 따른다. 삽입 지문의 개별 그림은 이어받지 않는다.
            route = row['route']
            if screen in holds and route in previous:
                current = previous[route]
            elif screen in published:
                current = published[screen]
            elif screen in narration:
                current = narration[screen]
            elif (inserted := INSERTED_SCREEN.fullmatch(row['screen'])) and (scene, inserted[1]) in published:
                # 보관본에만 남은 발화 번호는 단계 기본값을 따른다. 이후 합류의 기준은 바꾸지 않는다.
                current = published[scene, inserted[1]]
            else:
                row['asset'] = replacements.get(asset, asset)
                continue
            if screen in holds or screen in published:
                previous[route] = current
            row['asset'] = current
            if current is None:
                row[TEXT_ONLY_FLAG] = True
            else:
                row.pop(TEXT_ONLY_FLAG, None)
    for step, asset in data['opening'].items():
        data['opening'][step] = replacements.get(asset, asset)
    if review_episode:
        data['archivedReview'] = {}
        if review_episode == ARCHIVED_REVIEW_EPISODE:
            archive = reference / 'prior.json'
            official = Path(__file__).resolve().parents[3] / GARAM_WORKSPACE_PATH
            data['archivedReview'] = (json.loads(archive.read_bytes())
                                      if archive.is_file() and root.resolve() == official.resolve() else None)
    return data


def production_frames(root, *, excluded=None):
    frames = {}
    for path in sorted((root / 'illustrations').glob('[0-9][0-9]-*.md')):
        document = path.read_text(encoding='utf-8')
        prefix = 'cs-garam-ep' + path.name[:2] + '-'
        for entry in re.finditer(r'^### (art-\d+)\n(.*?)(?=^### |\Z)', document, re.M | re.S):
            key = prefix + entry[1]
            if key in frames:
                raise EpisodeReviewError('duplicate_frame', f'illustrations/{path.name}에서 {key} 제작 지시가 중복됐습니다. 같은 번호의 제목을 하나만 남겨 주세요.')
            # 제작 메모가 식별자보다 앞에 올 수 있다. 식별자 다음 구도만 읽는다.
            identifiers = list(FRAME_ID_LINE.finditer(entry[2]))
            identifier = identifiers[0] if len(identifiers) == 1 else None
            labels = {label.strip() for label in identifier[2].split('·')} if identifier else set()
            is_excluded = bool(labels & EXCLUDED_FRAME_LABELS)
            description = re.match(r'\n\n(.+)', entry[2][identifier.end():]) if identifier else None
            # 재생과 제작에서 제외한 번호는 구도 없이 기본 ID와 상태만 남길 수 있다.
            if not identifier or identifier[1] != key or (not description and not is_excluded):
                line = document.count('\n', 0, entry.start()) + 1
                raise EpisodeReviewError(
                    'invalid_frame',
                    f'공통 삽화 검사 실패 · illustrations/{path.name} {line}행({entry[1]})에서 '
                    f'기본 ID 또는 구도 설명을 읽지 못했습니다. 기본 ID는 `{key}`로 한 번만 적고 '
                    '채택본 ID(-main)는 그 뒤에 따로 표시하세요. 한 줄을 비운 뒤 구도 설명을 적어 주세요.')
            if excluded is not None and is_excluded:
                excluded.add(key)
            frames[key] = description[1] if description else ''
    return frames


def pending_frames(root, routes, frames):
    """제작 후보만 확인한다. 실행 팔레트와 등록률에는 반영하지 않는다."""
    pattern = re.compile(
        r'\| \[(art-\d+)\]\(\.\./illustrations/(\d\d)-[\w-]+\.md#\1\) \| `(DSL-\d+)` \| `([^`]+)` \|')
    pending = {}
    for scene, rows in routes.items():
        text = (root / 'scenes' / f'{scene}.md').read_text(encoding='utf-8')
        if '**미연결 제작 후보**' not in text:
            continue
        table = text.split('**미연결 제작 후보**', 1)[1].strip().split('\n\n', 1)[0].splitlines()
        if len(table) < 3 or table[:2] != ['| 소유 구도 | 검수 경로 | 예정 화면 |', '|---|---|---|']:
            raise ValueError(f'{scene} 미연결 제작 후보 표 오류')
        screens = {(row['route'], row['screen']): row['asset'] for row in rows if not row.get(TEXT_ONLY_FLAG)}
        for line in table[2:]:
            match = pattern.fullmatch(line)
            if not match:
                raise ValueError(f'{scene} 제작 후보 행 오류 {line}')
            art, owner, route, screen = match.groups()
            frame = f'cs-garam-ep{owner}-{art}'
            position = f'{scene}/{route}/{screen}'
            if frame not in frames or (route, screen) not in screens:
                raise ValueError(f'{position} 제작 지시 또는 실행 화면 누락 {frame}')
            if screens[route, screen] or position in pending:
                raise ValueError(f'{position} 연결 완료 또는 중복 후보 {frame}')
            pending[position] = frame
    return pending


def story_progress(root, *, verify_files=False):
    registered, locked, replacements = review_catalog(root, verify_files=verify_files)
    story = story_routes(root, replacements=replacements)
    excluded = set()
    frames = production_frames(root, excluded=excluded)
    first = defaultdict(dict)
    for step, asset in story['opening'].items():
        first[asset].setdefault('opening', step)
    used = defaultdict(set)
    result = {}
    for episode, scenes in story['episodes'].items():
        paths = set()
        for scene in scenes:
            for row in story['routes'][scene]:
                path = scene + '/' + row['route']
                paths.add(path)
                asset = row['asset']
                if asset:
                    first[asset].setdefault(path, row['screen'])
                    used[episode].add(asset)
        prefix = episode.lower() + '-'
        planned = {key for key in frames if key.startswith(prefix)}
        owned = {key.rsplit('-', 1)[0] for key in registered if key.startswith(prefix)}
        if not planned or owned - planned:
            raise ValueError(f'{episode} 제작 지시 누락 {sorted(owned - planned)}')
        planned -= excluded
        owned -= excluded
        result[episode] = dict(scenes=len(scenes), routes=len(paths), planned=len(planned),
                               registered=len(owned), percent=round(100 * len(owned) / len(planned), 1) if planned else 0.0,
                               external=sorted(key for key in used[episode] if not key.startswith(prefix)))
    if first.keys() - locked:
        raise ValueError(f'미잠금 삽화 사용 {sorted(first.keys() - locked)}')
    for episode, summary in result.items():
        summary['provided'] = sorted({asset for other, items in used.items() if other != episode
                                      for asset in items if asset.startswith(episode.lower() + '-')})
    # 보관 경로에 없는 발행 화면은 첫 노출 위치를 추정하지 않고 별도로 집계한다.
    published = {Path(filename).stem for filename in published_pictures(root)}
    outside_routes = locked - first.keys()
    return dict(episodes=result, first=first, pending=pending_frames(root, story['routes'], frames.keys() - excluded),
                published_only=sorted(outside_routes & published), unused=sorted(outside_routes - published),
                registered_versions=len(registered), locked_versions=len(locked))


def episode_display_titles(root: Path, archived: dict[str, str]) -> dict[str, str]:
    """경로표 순서를 유지하고 편성표에 없는 부만 보관 제목으로 표시한다."""
    index = root / EPISODE_INDEX
    if not index.is_file() or index.resolve() != root.resolve() / EPISODE_INDEX:
        return archived
    titles = archived.copy()
    for number, label in EPISODE_TITLE_ROW.findall(index.read_text(encoding='utf-8')):
        episode = EPISODE_PREFIX + number
        if episode in titles and label.strip():
            titles[episode] = label.strip()
    return titles


def episode_review(episode, root=None):
    if root is None:
        assets = Path(os.environ.get('SLIME_ASSETS_ROOT', Path(__file__).resolve().parents[3] / 'slime-assets'))
        root = assets.parent / GARAM_WORKSPACE_PATH
    root = Path(root).resolve()
    episode = re.sub(r'^MS-S01-(?=EP[0-9]{2}$)', 'CS-GARAM-', episode)
    if not re.fullmatch(r'CS-GARAM-EP\d+', episode):
        raise EpisodeReviewError('unknown_episode', '등록된 에피소드를 선택하세요.')

    assets = {}
    registered, locked, replacements = review_catalog(root)
    story = story_routes(root, replacements=replacements, review_episode=episode)
    titles, episodes, scene_titles = story['titles'], story['episodes'], story['scenes']
    excluded = set()
    frames = production_frames(root, excluded=excluded)
    locked_keys = {asset.rsplit('-', 1)[0] for asset in locked}
    for asset in sorted(registered):
        key = asset.rsplit('-', 1)[0]
        if key in locked_keys and asset not in locked:
            continue
        if key in frames and key not in excluded:
            assets[asset] = dict(frame=frames[key], uses=[])
    if episode not in episodes:
        raise EpisodeReviewError('unknown_episode', '등록된 에피소드를 선택하세요.')
    if not locked or locked - assets.keys():
        missing = ', '.join(sorted(locked - assets.keys())[:3])
        if missing:
            raise EpisodeReviewError('missing_frame', f'잠금 목록에 있는 삽화의 제작 지시를 찾지 못했습니다. {missing}의 기본 ID와 구도 설명을 확인하세요.')
        raise EpisodeReviewError('missing_locks', '삽화 잠금 목록이 비어 있습니다. 서버의 에피소드별 잠금 파일을 확인하세요.')
    archive = story['archivedReview']
    decisions = archive or {}
    scenes = {}
    rows = []
    for owner, names in episodes.items():
        for scene in names:
            if owner == episode:
                scenes[scene] = scene + ' ' + scene_titles[scene]
            for row in story['routes'][scene]:
                key = scene + '/' + row['screen']
                if row['asset']:
                    if row['asset'] not in locked:
                        raise EpisodeReviewError('unlocked_image', f"{key}의 삽화 {row['asset']}가 잠금 목록에 없습니다. 대본의 삽화 연결과 서버 잠금 파일을 확인하세요.")
                    if row['actor'] == '삽화':
                        row['text'] = assets[row['asset']]['frame']
                    uses = assets[row['asset']]['uses']
                    if key not in uses:
                        uses.append(key)
                if owner == episode:
                    rows.append(dict(scene=scene, prior=decisions.get(key), **row))
    return dict(episodes=episode_display_titles(root, titles), scenes=scenes, rows=rows,
                assets=assets, archiveUnavailable=archive is None)


if __name__ == '__main__':
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify-files', action='store_true')
    parser.add_argument('--json', action='store_true')
    options = parser.parse_args()
    assets_root = Path(os.environ.get('SLIME_ASSETS_ROOT', Path(__file__).resolve().parents[3] / 'slime-assets'))
    story_root = (assets_root.parent / GARAM_WORKSPACE_PATH).resolve()
    report = story_progress(story_root, verify_files=options.verify_files)
    if options.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print('에피소드 장면 경로 제작번호 등록 등록률 외부참조 외부제공')
        for code, item in report['episodes'].items():
            print(code, item['scenes'], item['routes'], item['planned'], item['registered'],
                  str(item['percent']) + '%', len(item['external']), len(item['provided']))
