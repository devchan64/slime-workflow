"""기존 MP4 후보 또는 흰색으로 합성한다. 새 디렉터리에만 완성본을 공개한다."""
import argparse
import hashlib
import json
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

from workflow.common.video_masks import FPS, MAX_MASK_BYTES, merge_frames, validate_edit

RESULT = 'result.json'
ATTEMPTS = 'attempts'
OUTPUT = 'output-{:03d}.png'
MANIFEST = 'composition.json'
WHITE = 'white'


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def decoded_frames(path, count):
    """가변 프레임 간격과 회전 메타데이터를 임의로 보정하지 않는다."""
    import av
    with av.open(str(path)) as container:
        stream = container.streams.video[0]
        if stream.average_rate != FPS:
            raise ValueError('24fps 영상이 필요합니다.')
        seen = 0
        for frame in container.decode(stream):
            if seen >= count or frame.rotation or frame.pts is None or abs(float(frame.pts * frame.time_base) - seen / FPS) > .001:
                raise ValueError('영상 시각, 방향 또는 길이가 마스크와 다릅니다.')
            seen += 1
            yield frame.to_ndarray(format='rgb24')
        if seen != count:
            raise ValueError('영상 프레임이 누락됐습니다.')


def read_frames(path, count, metadata):
    """작업 결과가 있는 경우 같은 시도의 무손실 PNG 묶음만 채택한다."""
    if path.is_symlink() or not path.is_file():
        raise ValueError('일반 영상 파일을 지정하세요.')
    metadata.update(file=path.name, sha256=digest(path))
    directory = path.parent
    job = directory.parent.parent
    record = job / RESULT
    if directory.parent.name != ATTEMPTS or not record.is_file():
        yield from decoded_frames(path, count)
        return
    result = json.loads(record.read_text())
    if (result['attempt'] != directory.name or result['video_sha256'] != metadata['sha256']
            or result['fps'] != FPS or result['frames'] != count or len(result['output_sha256']) != count):
        raise ValueError('완료된 시도와 입력 영상이 일치하지 않습니다.')
    metadata.update(service=job.parent.parent.name, job=job.name, attempt=directory.name)
    for index, expected in enumerate(result['output_sha256']):
        png = directory / OUTPUT.format(index)
        if png.is_symlink() or not png.is_file() or digest(png) != expected:
            raise ValueError(f'{index + 1}번 원본 PNG를 확인하세요.')
        with Image.open(png) as image:
            yield np.asarray(image.convert('RGB'))


def candidates(path, count, size, metadata):
    if path is None:
        metadata.update(fill=WHITE)
        white = np.full((*size[::-1], 3), 255, np.uint8)
        for _ in range(count):
            yield white
        return
    for frame in read_frames(path, count, metadata):
        height, width = frame.shape[:2]
        if width * size[1] != height * size[0]:
            raise ValueError('후보의 종횡비가 다릅니다.')
        metadata.update(width=width, height=height)
        yield frame if (width, height) == size else np.asarray(Image.fromarray(frame).resize(size, Image.Resampling.LANCZOS))


def compose(source, mask, output, candidate=None):
    from itertools import chain
    if output.exists() or output.is_symlink():
        raise ValueError('새 출력 디렉터리를 지정하세요.')
    if mask.is_symlink() or not mask.is_file() or mask.stat().st_size > MAX_MASK_BYTES:
        raise ValueError('마스크 사본을 확인하세요.')
    edit = json.loads(mask.read_text())
    count = len(edit['layers'])
    if not 1 <= count <= 345:
        raise ValueError('마스크 길이를 확인하세요.')
    manifest = dict(original={}, candidate={}, frames=count, fps=FPS, mask_sha256=digest(mask), output_sha256=[])
    originals = read_frames(source, count, manifest['original'])
    first = next(originals)
    size = first.shape[1::-1]
    validate_edit(edit, size, count, manifest['original']['sha256'])
    replacement = candidates(candidate, count, size, manifest['candidate'])
    with tempfile.TemporaryDirectory(dir=output.parent) as temporary:
        staging = Path(temporary)
        for index, frame in enumerate(merge_frames(chain([first], originals), replacement, edit)):
            png = staging / OUTPUT.format(index)
            Image.fromarray(frame).save(png)
            manifest['output_sha256'].append(digest(png))
        (staging / MANIFEST).write_text(json.dumps(manifest, indent=2))
        staging.rename(output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('mask', type=Path)
    parser.add_argument('output', type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--candidate', type=Path)
    mode.add_argument('--white', action='store_true')
    args = parser.parse_args()
    compose(args.source, args.mask, args.output, args.candidate)
