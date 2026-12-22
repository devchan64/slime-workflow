"""공식 장면·삽화 경로표에서 읽기 전용 검수 자료를 구성한다."""
import csv
import json
import os
import re
from collections import defaultdict
from pathlib import Path


def episode_review(episode, root=None):
    if root is None:
        assets = Path(os.environ.get('SLIME_ASSETS_ROOT', Path(__file__).resolve().parents[3] / 'slime-assets'))
        root = assets.parent / 'slime-server-private/docs/design/world/main-story'
    edition = root / 'illustrated-edition'

    def read(name):
        with (edition / (name + '.csv')).open(encoding='utf-8-sig', newline='') as stream:
            yield from csv.DictReader(stream)

    titles = {}
    for path in sorted((root / 'illustrations').glob('*.md')):
        with path.open(encoding='utf-8') as stream:
            code, _, title = stream.readline().strip().lstrip('# ').partition(' · ')
            if title:
                titles[code] = title
    episodes = defaultdict(list)
    for row in read('episode-scenes'):
        episodes[row['episode']].append(row['scene'])
    if not re.fullmatch(r'MS-S\d+-EP\d+', episode) or episode not in episodes:
        raise ValueError('등록된 에피소드를 선택하세요.')
    notes = edition / 'episode-reviews' / (episode + '.json')
    decisions = json.loads(notes.read_text(encoding='utf-8')) if notes.exists() else {}
    scenes = {}
    dialogue = {}
    for scene in episodes[episode]:
        if not re.fullmatch(r'MS-SC\d+', scene):
            raise ValueError('장면 ID 오류')
        lines = (root / 'scenes' / (scene + '.md')).read_text(encoding='utf-8').splitlines()
        scenes[scene] = lines[0].lstrip('# ')
        # 선택문이 질문 행 대신 각 분기의 제목에 있는 장면도 있다.
        question = pending = None
        for line in lines:
            if line.startswith('#'):
                heading = re.fullmatch(r'### 선택 [A-Z] · “(.+)”', line)
                pending = heading.group(1) if heading else None
            if line.startswith('| `') and 'ms-s' in line:
                key, actor, text, *_ = line.split(' | ')
                screen = key.split('`')[1]
                dialogue[scene, screen] = (actor, text.replace('<br>', '\n'))
                if actor == '선택':
                    question = screen if '`' not in text else None
                elif question and pending:
                    branch = re.fullmatch(re.escape(question) + r'-([A-Za-z0-9_]+)-1', screen)
                    if branch:
                        speaker, prompt = dialogue[scene, question]
                        dialogue[scene, question] = (speaker, f'{prompt}\n`{branch[1]}` {pending}')
                pending = None
    frames = {r['illustration_id']: r['frame'] for r in read('illustration-plan')}
    assets = {r['illustration_id']: dict(frame=frames.get(r['illustration_id'], ''), uses=[])
              for r in read('illustration-files')}
    rows = []
    for r in read('illustration-routes'):
        scene, screen, asset = r['scene'], r['screen'], r['illustration_id']
        key = scene + '/' + screen
        if asset in assets and key not in assets[asset]['uses']:
            assets[asset]['uses'].append(key)
        if scene in scenes:
            actor, text = dialogue.get((scene, screen), (r['op'], '대본 대조 필요'))
            rows.append(dict(scene=scene, screen=screen, route=r['route'], asset=asset,
                             actor=actor, text=text, victory=r['required_victories'],
                             prior=decisions.get(key)))
    return dict(episodes={e: titles.get(e, '') for e in episodes}, scenes=scenes, rows=rows, assets=assets)
