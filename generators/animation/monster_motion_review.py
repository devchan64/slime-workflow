"""영상 작업의 원본과 6fps 검수 후보를 확인한다. 원본 파일과 생성 이력은 바꾸지 않는다."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

import yaml
from PIL import Image, ImageChops, ImageStat

from workflow.common.generation_storage import resolve_generation_paths

WORKFLOW_ROOT = Path(__file__).resolve().parents[2]
REQUEST_FILE = 'request.json'
STATUS_FILE = 'status.json'
CURRENT_ATTEMPT = 'current-attempt.json'
ATTEMPTS_DIRECTORY = 'attempts'
RESULT_FILE = 'result.json'
FRAME_FILE = 'output-{:03d}.png'
REFERENCE_FILE = 'reference-{}.png'
SOURCE_FPS = 24
SHEET_FPS = 6
COMPLETED = 'completed'
JOB_PATTERN = re.compile(r'\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d-[0-9a-f]{8}')
ATTEMPT_PATTERN = re.compile(r'[0-9a-f]{32}')
REFERENCE_KEYS = ('first', 'last')
STATUS = 'status'
FRAMES = 'frames'
ID = 'id'
ATTEMPT = 'attempt'
REFERENCE_SNAPSHOTS = 'reference_snapshots'
DIGEST = 'sha256'
FRAME_HASHES = 'output_sha256'
RATE = 'fps'
LOOP = 'loop'
SERVICE = 'service'
REQUESTS = 'requests'
SOURCE_RATE = 'sourceFps'
SHEET_RATE = 'sheetFps'
CANVAS = 'canvas'


def read_record(path: Path) -> dict:
    return json.loads(path.read_bytes())


def verify_source_frames(attempt: Path, frame_count: int, canvas: tuple[int, int]) -> list[str]:
    result = read_record(attempt / RESULT_FILE)
    hashes = result[FRAME_HASHES]
    if (result[ATTEMPT] != attempt.name or result[RATE] != SOURCE_FPS
            or result[FRAMES] != frame_count or len(hashes) != frame_count):
        raise ValueError('영상 실행 ID, FPS 또는 프레임 수 불일치')
    for index, digest in enumerate(hashes):
        frame = attempt / FRAME_FILE.format(index)
        if sha256(frame.read_bytes()).hexdigest() != digest:
            raise ValueError(f'원본 프레임 해시 오류 {frame}')
        with Image.open(frame) as image:
            if image.size != canvas or image.format != 'PNG':
                raise ValueError(f'프레임 형식 또는 크기 불일치 {frame}')
            image.verify()
    return hashes


def review_samples(attempt: Path, hashes: list[str], loop: bool, start: int = 0) -> list[dict]:
    """원본 번호는 0부터 센다. 반복 후보는 마지막→첫 셀 차이도 포함하며 자동 채택하지 않는다."""
    stride = SOURCE_FPS // SHEET_FPS
    indices = list(range(start, len(hashes), stride))
    if not indices or start < 0:
        raise ValueError('시작 프레임을 확인하세요.')
    samples = []
    previous = None
    if loop:
        with Image.open(attempt / FRAME_FILE.format(indices[-1])) as image:
            previous = image.convert('RGB')
    for cell, index in enumerate(indices, 1):
        with Image.open(attempt / FRAME_FILE.format(index)) as image:
            current = image.convert('RGB')
        delta = None
        if previous is not None:
            delta = round(sum(ImageStat.Stat(ImageChops.difference(previous, current)).mean) / 3, 4)
        samples.append(dict(cell=cell, sourceFrame=index, sha256=hashes[index], meanRgbChange=delta))
        previous = current
    return samples


def inspect_motion(root: Path, motion: dict, canvas: tuple[int, int], references: dict) -> dict:
    job = motion[ID]
    if not JOB_PATTERN.fullmatch(job):
        raise ValueError('영상 작업 ID 오류')
    folder = root / job
    request = read_record(folder / REQUEST_FILE)
    if request[FRAMES] != motion[FRAMES] or len(request[REFERENCE_SNAPSHOTS]) != len(REFERENCE_KEYS):
        raise ValueError(f'영상 입력 수 불일치 {job}')
    for order, key in enumerate(REFERENCE_KEYS, 1):
        digest = sha256((folder / REFERENCE_FILE.format(order)).read_bytes()).hexdigest()
        if digest != request[REFERENCE_SNAPSHOTS][order - 1][DIGEST] or references.setdefault(motion[key], digest) != digest:
            raise ValueError(f'시작 또는 종료 원화 불일치 {job}')
    status = read_record(folder / STATUS_FILE)
    report = dict(id=job, status=status[STATUS])
    if status[STATUS] != COMPLETED:
        return report
    attempt_id = read_record(folder / CURRENT_ATTEMPT)[ID]
    if not ATTEMPT_PATTERN.fullmatch(attempt_id) or status[ATTEMPT] != attempt_id:
        raise ValueError(f'실행 회차 불일치 {job}')
    attempt = folder / ATTEMPTS_DIRECTORY / attempt_id
    hashes = verify_source_frames(attempt, motion[FRAMES], canvas)
    samples = review_samples(attempt, hashes, motion[LOOP])
    if read_record(folder / CURRENT_ATTEMPT)[ID] != attempt_id or read_record(folder / STATUS_FILE) != status:
        raise ValueError(f'검수 도중 실행 회차 변경 {job}')
    return dict(report, attempt=attempt_id, samples=samples)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    manifest = yaml.safe_load(parser.parse_args().manifest.read_bytes())
    if (manifest[SOURCE_RATE], manifest[SHEET_RATE]) != (SOURCE_FPS, SHEET_FPS):
        raise ValueError('24fps 원본과 6fps 시트만 지원합니다.')
    root, _ = resolve_generation_paths(WORKFLOW_ROOT, manifest[SERVICE])
    references = {}
    reports = {action: inspect_motion(root, motion, tuple(manifest[CANVAS]), references)
               for action, motion in manifest[REQUESTS].items()}
    print(json.dumps(dict(service=manifest[SERVICE], references=references, motions=reports), indent=2))


if __name__ == '__main__':
    main()
