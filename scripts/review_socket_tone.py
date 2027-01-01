"""정점과 면이 동일한 안와 채색 후보를 같은 가시 화소에서 비교한다."""

import argparse
import json
from pathlib import Path
import numpy as np
from workflow.domains.modeling_studio import (
    depth_contours,
    head_sheet,
    replay_socket_fit,
    socket_tone,
    trial_review,
    work_review,
)


def measure(root, review):
    entries = work_review.entries(root)

    def assembled(key):
        return trial_review.assembled(
            work_review.read_asset(root, entries[key], work_review.MODEL)
        )

    points, faces, before = assembled(socket_tone.SOURCE)
    updated, triangles, after = assembled(review)
    if not np.array_equal(points, updated) or not np.array_equal(faces, triangles):
        raise ValueError("채색 비교에는 동일한 정점과 면이 필요합니다.")
    changed = np.flatnonzero(np.any(before != after, axis=1))
    if np.any((changed < socket_tone.WALL.start) | (changed >= socket_tone.WALL.stop)):
        raise ValueError("안와 내벽 밖의 정점색이 변경됐습니다.")
    inputs = root / trial_review.INPUTS
    views = json.loads((inputs / trial_review.VIEWS).read_text())
    with np.load(inputs / trial_review.DEPTH / head_sheet.ARCHIVE) as data:
        rgb = data[trial_review.RGB]
    results = []
    for slot in replay_socket_fit.SLOTS:
        _, mask, ids, weights = depth_contours.rasterize(
            points, faces, slot, views[slot]
        )
        y, x = np.where(mask)
        y -= (len(mask) - head_sheet.SIZE) // 2
        wall = (
            replay_socket_fit.visible_wall(ids, weights)
            & (y >= 0)
            & (y < head_sheet.SIZE)
        )
        if not wall.any():
            raise ValueError("안와 내벽의 가시 화소가 없습니다.")
        reference = rgb[slot, y[wall], x[wall]]

        def error(colors):
            actual = (colors[ids[wall]] * weights[wall, :, None]).sum(axis=1)
            return float(np.abs(actual - reference).mean())

        results.append(
            dict(
                slot=slot,
                count=int(wall.sum()),
                before=error(before),
                after=error(after),
            )
        )
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("review")
    args = parser.parse_args()
    print(json.dumps(measure(args.project.resolve(), args.review), indent=2))
