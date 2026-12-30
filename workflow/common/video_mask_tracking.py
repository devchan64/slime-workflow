"""수동 기준 마스크를 구간 안에서만 전파한다. 원본과 기존 수동 프레임은 덮어쓰지 않는다."""
import argparse
import base64
import json
from pathlib import Path

import cv2
import numpy as np

from workflow.common.video_composite import read_frames
from workflow.common.video_masks import LAYERS, MAX_MASK_BYTES, decode_layer, encode_snapshot, validate_edit

MAX_EDGE = 640
AREA_CHANGE = .35
PNG = '.png'


def propagate(previous, current, mask):
    # 역방향 흐름으로 현재 픽셀에 대응하는 이전 마스크 위치를 찾는다.
    flow = cv2.calcOpticalFlowFarneback(current, previous, None, .5, 4, 21, 4, 7, 1.5, 0)
    height, width = mask.shape
    flow = cv2.resize(flow, (width, height))
    flow[..., 0] *= width / current.shape[1]
    flow[..., 1] *= height / current.shape[0]
    flow[..., 0] += np.arange(width, dtype=np.float32)
    flow[..., 1] += np.arange(height, dtype=np.float32)[:, None]
    return cv2.remap(mask, flow, None, cv2.INTER_NEAREST, borderMode=cv2.BORDER_CONSTANT)


def fill_interval(edit, gray, size, layer, seed, end):
    step = 1 if end > seed else -1
    frames = edit['layers']
    mask = decode_layer(frames[seed][layer], size).astype(np.uint8)
    if not mask.any():
        raise ValueError('기준 프레임에 대상 영역을 그리세요.')
    for index in range(seed + step, end + step, step):
        if layer in frames[index]:
            mask = decode_layer(frames[index][layer], size).astype(np.uint8)
            continue
        estimate = propagate(gray[index-step], gray[index], mask)
        if not estimate.any() or abs(int(estimate.sum()) - int(mask.sum())) > AREA_CHANGE * int(mask.sum()):
            print(f'{index + 1}프레임에서 영역 소실 또는 면적 급변으로 해당 방향 추적 중단')
            break
        ok, data = cv2.imencode(PNG, estimate * 255)
        if not ok:
            raise ValueError('추적 마스크 저장 실패')
        frames[index][layer] = base64.b64encode(data).decode()
        mask = estimate


def track(source, snapshot, output, layer, start, seed, end):
    if snapshot.is_symlink() or not snapshot.is_file() or snapshot.stat().st_size > MAX_MASK_BYTES:
        raise ValueError('마스크 사본을 확인하세요.')
    edit = json.loads(snapshot.read_text())
    count = len(edit['layers'])
    if not 1 <= start <= seed <= end <= count <= 345 or layer not in edit['layers'][seed-1]:
        raise ValueError('구간과 기준 프레임의 레이어를 확인하세요.')
    metadata = {}
    gray = {}
    for index, frame in enumerate(read_frames(source, count, metadata)):
        if index == 0:
            size = frame.shape[1::-1]
            validate_edit(edit, size, count, metadata['sha256'])
            scale = min(1, MAX_EDGE / max(size))
        if start <= index + 1 <= end:
            reduced = cv2.resize(frame, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
            gray[index] = cv2.cvtColor(reduced, cv2.COLOR_RGB2GRAY)
    for stop in (start, end):
        fill_interval(edit, gray, size, layer, seed-1, stop-1)
    payload = encode_snapshot(edit)
    with output.open('xb') as stream:
        stream.write(payload)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('snapshot', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('layer', choices=LAYERS)
    for argument in ('start', 'seed', 'end'):
        parser.add_argument(argument, type=int)
    args = parser.parse_args()
    track(**vars(args))
