"""Wall times are intervals. Parallel stages must not be added together."""
from collections import defaultdict
from contextlib import contextmanager
import csv
import json
import math
from pathlib import Path
from time import monotonic


@contextmanager
def stage(root, name):
    started = monotonic()
    try:
        yield
    finally:
        path = Path(root) / 'stages'
        path.mkdir(exist_ok=True)
        (path / f'{name}.json').write_text(json.dumps([started, monotonic()]))


def write_stages(root, start):
    spans = {}
    for path in sorted((root / 'stages').glob('*.json')):
        begin, end = json.loads(path.read_text())
        spans[path.stem] = {'offset_seconds': round(begin - start, 4),
                            'elapsed_seconds': round(end - begin, 4)}
    (root / 'stages.json').write_text(json.dumps(spans, indent=2))
    return spans


def write_rankings(root, groups):
    cases = []
    modules = defaultdict(list)
    for group in groups:
        path = root / group
        ids = json.loads((path / 'executed.json').read_text())
        timings = json.loads((path / 'timing.json').read_text())
        if [name for name, _ in timings] != ids:
            raise ValueError(f'{group} 검사별 시간 기록 불일치')
        for name, seconds in timings:
            if not math.isfinite(seconds) or seconds < 0:
                raise ValueError(f'{group} 잘못된 검사 시간')
            cases.append((seconds, group, name))
            modules[name.rsplit('.', 2)[0]].append(seconds)
    with (root / 'cases.csv').open('w', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['seconds', 'group', 'test_id'])
        writer.writerows(sorted(cases, reverse=True))
    with (root / 'modules.csv').open('w', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['seconds', 'count', 'max_seconds', 'module'])
        writer.writerows(sorted(((round(sum(values), 6), len(values), max(values), name)
                                 for name, values in modules.items()), reverse=True))
