"""독립 귀 상태에서만 후연을 다듬고 저장 후 다시 검증한다."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from scripts import benchmark_ear_placement as bench
from scripts import ear_donor_profile as donor
from scripts import ear_oblique_fit as oblique
from scripts import ear_rear_arc as arc
from scripts import ear_rear_contours as rear
from scripts import ear_surface_fair as fairing
from scripts import stage_ear_placement as stage
from scripts.compare_ear_history import ripple
from scripts.ear_spread import spread
from scripts.review_ear_rejoin import panel, side_offsets
from workflow.domains.modeling_studio import (
    display_glb,
    ear_cut,
    geometry,
    lip_profile,
    surface,
    topology,
)
from workflow.domains.modeling_studio import trial_review as trial
from workflow.domains.modeling_studio import work_review as work

SOURCE_HASH = "5ab34df7dbeca1824e13f53dbc93e56d58150babe137a5f011752022b2824c98"
FOLDER = "ear-spread"
PANEL = "contours.png"
PARAMETERS = {"angle_deg": 0.6, "upper_mm": 3.5, "relief_mm": 2.5}


FAIR_SOURCE = "ear-spread-r27.141"
FAIR_HASH = "11daad8adc8bef6c9b0a67765dc686ea91ab8547a575690c2d3bf50bc611eb42"
FAIR_NAME = "ear-fair"
FAIR_OPTION = "--fair"
FAIR_PARAMS = {"stiffness": 2, "bound_mm": 0.45}


def edit(blob, params, *, fair=False, profile=None):
    digest = profile[0].DIGEST if profile else (FAIR_HASH if fair else SOURCE_HASH)
    if hashlib.sha256(blob).hexdigest() != digest:
        raise ValueError("독립 귀 기준본이 필요합니다.")
    model = geometry.parse_binary_model(blob)
    count = len(list(model.collect_mesh_parts()))
    originals = []
    for i in range(count - 2, count):
        part = surface.read_part(model, i)
        p, f = part[2:4]
        originals.append((p, f))
        if not fair and not profile:
            adjusted = spread(p, f, **params)
        elif len(originals) == 1:
            adjusted = (
                profile[0].restore(p, f, *profile[1:], **params)
                if profile
                else fairing.fair(p, f, **params)
            )
            positive = adjusted
        else:
            distance, matches = stage.cKDTree(originals[0][0]).query(
                p * surface.REFLECTION
            )
            if distance.max() > stage.TOLERANCE or len(np.unique(matches)) != len(p):
                raise ValueError("대칭 정점 대응을 확인하세요.")
            adjusted = positive[matches] * surface.REFLECTION
        surface.write_part(model, part, adjusted, f)
    out = display_glb.compact_model(model)
    saved = geometry.parse_binary_model(out, readonly=True)
    head = surface.read_part(saved, 0)[2:4]
    metrics = []
    ears = []
    for i, (p, f) in enumerate(originals, count - 2):
        q, g = surface.read_part(saved, i)[2:4]
        if not np.array_equal(g, f) or not np.array_equal(
            stage.rim(q, g), stage.rim(p, f)
        ):
            raise ValueError("귀의 절개선 또는 면 연결이 바뀌었습니다.")
        if topology.self_intersections(q, g)["count"] or bench.seam_hits(head, q, g):
            raise ValueError("귀 자기 교차 또는 두피 관통이 있습니다.")
        metrics.append(lip_profile.deformation_report(p, q, f))
        if fair or profile:
            old, new = fairing.angles(p, f, q)
            if new["p95Deg"] >= old["p95Deg"] or new["maxDeg"] >= old["maxDeg"]:
                raise ValueError("후면의 급격한 굴곡이 줄지 않았습니다.")
            metrics[-1].update(anglesBefore=old, anglesAfter=new)
        ears.append(q)
    distance = stage.cKDTree(ears[0]).query(ears[1] * surface.REFLECTION)[0]
    if distance.max() > stage.TOLERANCE:
        raise ValueError("귀 좌우 대칭을 확인하세요.")
    return out, metrics


def run(
    root, revision, *, fair=False, use_donor=False, use_arc=False, use_oblique=False
):
    if not trial.REVISION.fullmatch(revision):
        raise ValueError("검수 번호를 확인하세요.")
    entries = work.entries(root)
    name = FAIR_NAME if fair else FOLDER
    params = FAIR_PARAMS if fair else PARAMETERS
    inputs = root / trial.INPUTS
    views = json.loads((inputs / trial.VIEWS).read_text())
    source_key = FAIR_SOURCE if fair else bench.SOURCE
    profile = None
    if use_donor:
        source_key, name, params = donor.SOURCE, donor.NAME, donor.PARAMS
        profile = (donor, views, donor.reference(root, views))
    if use_arc:
        source_key, name, params = arc.SOURCE, arc.NAME, arc.PARAMS
        profile = (arc, views)
    if use_oblique:
        source_key, name, params = oblique.SOURCE, oblique.NAME, oblique.PARAMS
        profile = (oblique,)
    blob = work.read_asset(root, entries[source_key], work.MODEL)
    out, metrics = edit(blob, params, fair=fair, profile=profile)
    with np.load(inputs / trial.DEPTH / trial.head_sheet.ARCHIVE) as data:
        mask = data[trial.MASK][rear.REAR].astype(bool)
        relative = data[trial.DEPTH][rear.REAR]
        rgb = data[trial.RGB][rear.REAR]
    source = geometry.parse_binary_model(
        work.read_asset(root, entries[ear_cut.SOURCE], work.MODEL), readonly=True
    )
    base = rear.render(*surface.read_part(source, 0)[2:4], views)
    target, roi = rear.calibrate(base, mask, relative)
    models = [trial.assembled(item)[:2] for item in (blob, out)]
    offsets = [side_offsets(*parts, views) for parts in models]
    before, after = [rear.render(*parts, views) for parts in models]
    centers = [rear.ridge_center_error(target, roi, img) for img in (before, after)]
    audit = rear.compare(target, roi, before, after)
    scores, png = trial.compare(out, inputs)
    initial, _ = trial.compare(blob, inputs)
    if use_oblique and np.any(np.asarray(scores) < initial):
        raise ValueError("8방향 중 실루엣이 퇴행한 방향이 있습니다.")
    if (
        np.mean(scores) < 0.96
        or centers[1] >= centers[0]
        or np.abs(offsets[1]).sum() >= np.abs(offsets[0]).sum()
        or audit["after"]["depthMaeMm"] >= audit["before"]["depthMaeMm"]
    ):
        raise ValueError("후면과 측면 개선을 확인하세요.")
    report = {
        "source": hashlib.sha256(blob).hexdigest(),
        "parameters": params,
        "deformation": metrics,
        "merged": False,
        "selfHits": 0,
        "scalpHits": 0,
        "sideOffsetsPx": offsets,
        "ridgeCenterMaePx": centers,
        "rear": audit,
        "iou": scores,
        "deltaIoU": (np.array(scores) - initial).tolist(),
        "meanIoU": float(np.mean(scores)),
    }
    if profile:
        common = roi & np.isfinite(before) & np.isfinite(after)
        ref = ripple(target, mask & np.isfinite(target))
        errors = [
            float(np.mean(abs((ripple(d, np.isfinite(d)) - ref)[common])))
            for d in (before, after)
        ]
        if not errors[1] < errors[0]:
            raise ValueError("후면 국소 굴곡이 개선되지 않았습니다.")
        report.update(rippleMaeMm=errors)
        if use_donor:
            report.update(donorHash=donor.DONOR_HASH)
    folder = root / (trial.GROUP + revision) / name
    label = "귀 후면 평활" if fair else "귀 뿌리 고정"
    if use_donor:
        label = "귀 후면 단면 복원"
    if use_arc:
        label = "귀 후면 곡면 확장"
    if use_oblique:
        label = "귀 사선 외곽 정합"
    entry = {
        "label": f"{label} · 미접합 · {revision}",
        "meanIoU": report["meanIoU"],
        work.MODEL: trial.store_file(root, folder / ear_cut.MODEL_FILE, out),
        work.COMPARISON: trial.store_file(root, folder / ear_cut.COMPARISON_FILE, png),
        work.EAR_VOLUME: trial.store_file(
            root, folder / PANEL, panel(rgb, mask, (target, before, after))
        ),
    }
    trial.store_file(
        root,
        folder / trial.REPORT,
        json.dumps(report, allow_nan=False, sort_keys=True).encode(),
    )
    work.register(root, {f"{name}-{revision}": entry})
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("revision")
    options = parser.add_mutually_exclusive_group()
    options.add_argument(oblique.FLAG, action="store_true")
    options.add_argument(arc.FLAG, action="store_true")
    options.add_argument(donor.FLAG, action="store_true")
    options.add_argument(FAIR_OPTION, action="store_true")
    args = parser.parse_args()
    print(
        run(
            args.root.resolve(),
            args.revision,
            fair=args.fair,
            use_donor=args.donor_profile,
            use_arc=args.rear_arc,
            use_oblique=args.oblique_fit,
        )
    )
