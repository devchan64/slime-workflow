"""로컬 SAM 2.1로 첫 프레임의 대상별 점을 추적해 원본 크기 마스크와 RGBA를 저장한다."""
import json
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

from workflow.common.video_composite import FPS, OUTPUT, digest, read_frames

CPU = 'cpu'
MASK = 'object-{:02d}-{:03d}.png'
MANIFEST = 'tracking.json'
WEIGHTS = 'model.safetensors'
MAX_FRAMES = 107


def point_inputs(objects, size):
    """각 대상의 [x, y, 포함 여부] 목록을 배치로 만들고 부족한 점은 무시 라벨로 채운다."""
    width, height = size
    if not objects or not all(objects):
        raise ValueError('각 대상에 포함점을 지정하세요.')
    length = max(map(len, objects))
    points = np.zeros((1, len(objects), length, 2), dtype=np.float32)
    labels = np.full((1, len(objects), length), -1, dtype=np.int64)
    for index, prompts in enumerate(objects):
        for offset, (x, y, label) in enumerate(prompts):
            if not (0 <= x < width and 0 <= y < height and label in (0, 1)):
                raise ValueError('원본 좌표와 점 라벨(0 또는 1)을 확인하세요.')
            points[0, index, offset] = x, y
            labels[0, index, offset] = label
        if 1 not in labels[0, index]:
            raise ValueError('각 대상에 포함점을 지정하세요.')
    return points.tolist(), labels.tolist()


def track_masks(model_dir, frames, objects):
    """의존성과 가중치는 추적할 때만 읽는다. 반환 순서는 입력 대상 순서와 같다."""
    import torch
    from transformers import Sam2VideoModel, Sam2VideoProcessor

    width, height = frames[0].size
    points, labels = point_inputs(objects, (width, height))
    model = Sam2VideoModel.from_pretrained(model_dir, local_files_only=True).eval()
    processor = Sam2VideoProcessor.from_pretrained(model_dir, local_files_only=True)
    with torch.inference_mode():
        session = processor.init_video_session(video=frames, inference_device=CPU, dtype=torch.float32)
        processor.add_inputs_to_inference_session(
            inference_session=session, frame_idx=0, obj_ids=list(range(1, len(objects) + 1)),
            input_points=points, input_labels=labels,
        )
        for index, result in enumerate(model.propagate_in_video_iterator(inference_session=session, start_frame_idx=0)):
            if result.frame_idx != index:
                raise ValueError('추적 프레임 순서가 맞지 않습니다.')
            logits = result.pred_masks.float().reshape(len(objects), 1, *result.pred_masks.shape[-2:])
            masks = torch.nn.functional.interpolate(
                logits, size=(height, width), mode='bilinear', align_corners=False,
            )
            yield masks[:, 0].numpy() > 0


def extract(source, model_dir, count, objects, output, progress=None):
    """실패 시 임시 출력을 정리하고, 모든 프레임이 준비되면 새 폴더로 공개한다."""
    if output.exists() or output.is_symlink() or not 1 <= count <= MAX_FRAMES:
        raise ValueError(f'새 출력 경로와 1~{MAX_FRAMES}프레임을 지정하세요.')
    manifest = dict(original={}, fps=FPS, frames=count, objects=objects,
                    weights_sha256=digest(model_dir / WEIGHTS), areas=[])
    frames = [Image.fromarray(frame) for frame in read_frames(source, count, manifest['original'])]
    if len(frames) != count or any(frame.size != frames[0].size for frame in frames):
        raise ValueError('원본 프레임 수와 크기를 확인하세요.')
    with tempfile.TemporaryDirectory(dir=output.parent) as temporary:
        staging = Path(temporary)
        tracking = track_masks(model_dir, frames, objects)
        for index, (frame, masks) in enumerate(zip(frames, tracking, strict=True)):
            if masks.shape != (len(objects), *frame.size[::-1]):
                raise ValueError('추적 대상 수 또는 크기가 맞지 않습니다.')
            manifest['areas'].append(masks.sum(axis=(1, 2)).tolist())
            for number, mask in enumerate(masks, 1):
                Image.fromarray(mask.astype(np.uint8) * 255).save(staging / MASK.format(number, index))
            rgba = Image.new('RGBA', frame.size)
            rgba.paste(frame, mask=Image.fromarray(masks.any(axis=0)))
            rgba.save(staging / OUTPUT.format(index))
            if progress:
                progress(index + 1)
        (staging / MANIFEST).write_text(json.dumps(manifest, indent=2))
        staging.rename(output)
