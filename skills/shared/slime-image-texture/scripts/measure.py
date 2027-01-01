"""일반 이미지 또는 액션 카드 질감 비교 결과를 JSON으로 출력한다."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import sys

from PIL import Image, ImageOps

WORKFLOW = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(WORKFLOW))
from workflow.common.image_texture import ACTION_AREA, FULL_AREA, Direction, OPAQUE, measure_texture


def inspect_image(path: Path, area: tuple, direction: Direction, alpha: int) -> dict:
    data = path.read_bytes()
    with Image.open(io.BytesIO(data)) as source:
        if getattr(source, 'n_frames', 1) != 1:
            raise ValueError(f'{path}에서 비교할 정지 프레임을 지정해 주세요.')
        image = ImageOps.exif_transpose(source)
        result = measure_texture(image, area, direction, alpha)
    return dict(path=str(path), sha256=hashlib.sha256(data).hexdigest(), size=image.size, **result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('images', type=Path, nargs='+')
    parser.add_argument('--reference', type=Path, help='비교할 기준 이미지')
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--area', type=float, nargs=4, metavar=('LEFT', 'TOP', 'RIGHT', 'BOTTOM'))
    group.add_argument('--action', action='store_true', help='기존 액션 카드 발밑 영역과 세로 방향')
    parser.add_argument('--direction', choices=[d.value for d in Direction])
    parser.add_argument('--min-alpha', type=int, default=OPAQUE)
    args = parser.parse_args()
    if args.action and args.direction:
        parser.error('--action은 세로 방향으로 고정됩니다.')
    area = ACTION_AREA if args.action else tuple(args.area or FULL_AREA)
    direction = Direction.VERTICAL if args.action else Direction(args.direction or Direction.BOTH)
    settings = (area, direction, args.min_alpha)
    try:
        reference = inspect_image(args.reference, *settings) if args.reference else None
        rows = []
        for path in args.images:
            row = inspect_image(path, *settings)
            if reference:
                row.update(same_size=row['size'] == reference['size'],
                           delta_mean=round(row['mean'] - reference['mean'], 2))
            rows.append(row)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(dict(area=area, direction=direction.value, min_alpha=args.min_alpha,
                          reference=reference, images=rows), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
