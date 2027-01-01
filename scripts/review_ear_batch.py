"""단일 위상 두상 후보를 동일한 8방향 원화와 비교한다. 등록과 채택은 수행하지 않는다."""

import numpy as np
from scripts.ear_batch_frames import frames
from scripts.ear_contour_pair import compare
from scripts.ear_cross_section import (
    compare_sections,
    posterior_sections,
    upper_profile,
)
from scripts.ear_section_trace import rear_width, REAR_SLOT
from scripts.review_auricle_fold import visible
from scripts.review_ear_landmarks import (
    CENTERS,
    MATCH_ORDER,
    front_outline,
    side_posterior,
    SIDE_SLOT,
)

VIEW_COUNT = 8
ORDER = (*MATCH_ORDER, *(i for i in range(VIEW_COUNT) if i not in MATCH_ORDER))
FRONT_SLOT = 0
INTERVAL_MM = 2


def review(models, faces, views, masks, depth, *, reuse=True):
    """첫 메시를 기준으로 비교한다. 각 후보의 전체 위상 일치는 호출자가 확인한다."""
    models = tuple(models)
    if len(models) < 2 or any(len(v) != VIEW_COUNT for v in (views, masks, depth)):
        raise ValueError("기준본과 후보 및 8방향 입력을 확인하세요.")
    baseline = posterior_sections(models[0], faces)
    original_profile = upper_profile(models[0], faces)
    reports = [
        dict(
            iou=[None] * VIEW_COUNT,
            contours={},
            upperProfile=dict(before=original_profile, after=upper_profile(a, faces)),
            sections=compare_sections(baseline, posterior_sections(a, faces)),
        )
        for a in models[1:]
    ]
    panels = [{} for _ in reports]
    for slot in ORDER:
        view = views[slot]
        batch = (
            frames(models, faces, slot, view)
            if reuse
            else (visible(a, faces, slot, view) for a in models)
        )
        before = next(batch)
        for after, report, images in zip(batch, reports, panels, strict=True):
            target = masks[slot].astype(bool)
            union = np.count_nonzero(target | after[1])
            if not union:
                raise ValueError("실루엣을 측정할 전경이 없습니다.")
            report["iou"][slot] = np.count_nonzero(target & after[1]) / union
            if slot == FRONT_SLOT:
                report["front"] = front_outline(after[1], target)
            if slot == SIDE_SLOT:
                report["posterior"] = side_posterior(after)
            if slot == REAR_SLOT:
                report["rearBand"] = rear_width(after)
            if slot in CENTERS:
                images[slot], report["contours"][slot] = compare(
                    depth[slot], target, before, after, slot, interval=INTERVAL_MM
                )
    for report in reports:
        report["meanIou"] = float(np.mean(report["iou"]))
    return reports, panels
