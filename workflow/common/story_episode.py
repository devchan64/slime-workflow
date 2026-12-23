"""공식 장면 대본과 에피소드별 제작 지시에서 읽기 전용 검수 자료를 구성한다."""
import json
import os
import re
from pathlib import Path


PICTURE = re.compile(r'(ms-s\d+-ep\d+-art-\d+-(?:main|v\d+))')


def branch_screens(root):
    branches = {}
    text = (root / 'reading-order.md').read_text(encoding='utf-8')
    _, heading, section = text.partition('## 삽화 검수 경로\n')
    if not heading:
        raise ValueError('읽기 순서에서 삽화 검수 경로를 찾을 수 없습니다.')
    for line in section.split('\n## ')[0].splitlines():
        if line.startswith('| MS-SC'):
            scene, route, screens = line.strip('| ').split(' | ')
            paths = branches.setdefault(scene, {})
            if route in paths:
                raise ValueError(f'{scene} {route} 경로 중복')
            paths[route] = set(screens.split()) - {'—'}
    return branches


def scene_rows(lines, paths):
    screens = {}
    question = pending = None
    for line in lines:
        if line.startswith('#'):
            heading = re.fullmatch(r'### 선택 [A-Z] · “(.+)”', line)
            pending = heading.group(1) if heading else None
        if not line.startswith('| `'):
            continue
        fields = line.strip('| ').split(' | ')
        picture = fields[-1]
        if not PICTURE.search(picture) and '재생성 대기' not in picture:
            continue
        key, actor, text = fields[:3]
        screen = key.split('`')[1]
        if screen in screens:
            raise ValueError(f'중복 화면 {screen}')
        screens[screen] = dict(actor=actor, text=text.replace('<br>', '\n'), picture=picture)
        # 일부 선택지는 질문 행 대신 분기 제목에 있다.
        if actor == '선택':
            question = screen if '`' not in text else None
        elif question and pending:
            branch = re.fullmatch(re.escape(question) + r'-([A-Za-z0-9_]+)-1', screen)
            if branch:
                screens[question]['text'] += f'\n`{branch[1]}` {pending}'
        pending = None

    conditional = set().union(*paths.values())
    if conditional - screens.keys():
        raise ValueError(f'대본에 없는 분기 화면 {conditional - screens.keys()}')
    for route, include in paths.items():
        victories = []
        for screen, item in screens.items():
            if screen in conditional and screen not in include:
                continue
            picture = item['picture']
            if picture.startswith('DSL-'):
                [picture] = [part for part in picture.split(' / ')
                             if route in part.split()[0].split(',')]
            match = PICTURE.search(picture)
            if not match and '재생성 대기' not in picture:
                raise ValueError(f'{route} {screen}의 삽화가 없습니다.')
            yield dict(screen=screen, route=route, asset=match[1] if match else '',
                       actor=item['actor'], text=item['text'], victory=';'.join(victories))
            if item['actor'] in ('전투', '조우'):
                victories.append(screen)


def asset_catalog(root):
    import yaml

    locks = root.parents[3] / 'ledger/main-story/asset-locks'
    loader = getattr(yaml, 'CSafeLoader', yaml.SafeLoader)
    assets = Path(os.environ.get('SLIME_ASSETS_ROOT', root.parents[4] / 'slime-assets'))
    catalog = assets / 'ledger/catalog'
    registered = {}
    for path in sorted(catalog.glob('story-s01-ep*.yaml')):
        for item in yaml.load(path.read_bytes(), Loader=loader)['registrations']:
            registered[item['path']] = item['sha256']
    locked = set()
    for path in sorted(locks.glob('ep*.yaml')):
        document = yaml.load(path.read_bytes(), Loader=loader)
        for filename, digest in document['data'].values():
            if registered.get(filename) != digest:
                raise ValueError(f'삽화 등록 원장과 서버 잠금 불일치 {filename}')
            locked.add(Path(filename).stem)
    return {Path(filename).stem for filename in registered}, locked


def episode_review(episode, root=None):
    if root is None:
        assets = Path(os.environ.get('SLIME_ASSETS_ROOT', Path(__file__).resolve().parents[3] / 'slime-assets'))
        root = assets.parent / 'slime-server-private/docs/design/world/main-story'
    root = Path(root).resolve()
    edition = root / 'illustrated-edition'

    assets = {}
    registered, locked = asset_catalog(root)
    titles = {}
    episodes = {}
    for path in sorted((root / 'illustrations').glob('*.md')):
        with path.open(encoding='utf-8') as stream:
            code, _, title = stream.readline().strip().lstrip('# ').partition(' · ')
            if title:
                document = stream.read()
                for entry in re.finditer(r'^`(ms-s[^`]+)`[^\n]*\n\n(.+)', document, re.M):
                    asset, frame = entry.groups()
                    if asset in registered:
                        assets[asset] = dict(frame=frame, uses=[])
                _, heading, section = document.partition('## 장면별 대본')
                if not heading:
                    raise ValueError(f'{path.name}에 장면별 대본이 없습니다.')
                links = re.findall(r'\.\./scenes/(MS-SC\d+)\.md', section.split('\n##')[0])
                if not links or code in episodes or len(set(links)) != len(links):
                    raise ValueError(f'{path.name}의 장면 목록을 확인하세요.')
                titles[code] = title
                episodes[code] = links
    if not re.fullmatch(r'MS-S\d+-EP\d+', episode) or episode not in episodes:
        raise ValueError('등록된 에피소드를 선택하세요.')
    if not locked or locked - assets.keys():
        raise ValueError('삽화 잠금 목록과 제작 지시를 대조하세요.')
    notes = edition / 'episode-reviews' / (episode + '.json')
    decisions = json.loads(notes.read_text(encoding='utf-8')) if notes.exists() else {}
    scenes = {}
    rows = []
    branches = branch_screens(root)
    for owner, names in episodes.items():
        for scene in names:
            lines = (root / 'scenes' / (scene + '.md')).read_text(encoding='utf-8').splitlines()
            if owner == episode:
                scenes[scene] = lines[0].lstrip('# ')
            for row in scene_rows(lines, branches.pop(scene, {'DSL-01': set()})):
                key = scene + '/' + row['screen']
                if row['asset']:
                    if row['asset'] not in locked:
                        raise ValueError(f'{key}의 삽화가 잠금 목록에 없습니다.')
                    uses = assets[row['asset']]['uses']
                    if key not in uses:
                        uses.append(key)
                if owner == episode:
                    rows.append(dict(scene=scene, prior=decisions.get(key), **row))
    if branches:
        raise ValueError(f"미편성 장면의 경로 {sorted(branches)}")
    return dict(episodes=titles, scenes=scenes, rows=rows, assets=assets)
