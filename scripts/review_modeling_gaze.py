"""브라우저 없이 스튜디오 표시용 GLB와 원본의 독립 시선·눈 감기 스킨 결과를 대조한다."""

import argparse
import json
from pathlib import Path
import subprocess
import tempfile
import numpy as np
from workflow.domains.modeling_studio import (
    display_glb,
    face_motion_review as motion,
    geometry,
    work_review,
)

NODE = "node"
DRIVER = Path(__file__).with_suffix(".mjs")
MODEL_FILE = "display.glb"
REQUEST_FILE = "poses.json"


def compare(root, key):
    entry = work_review.entries(root)[key]
    blob = work_review.read_asset(root, entry, work_review.MODEL)
    model = geometry.parse_binary_model(blob, readonly=True)
    _, pivots = motion.pose(model, np.zeros(8))
    cases = [
        dict(case=name, eyeAngles=(left, right), blink=blink)
        for name, (left, right, blink) in motion.gaze_cases(pivots)
    ]
    # 표정 스트레스 검사의 회전량이 UI 범위를 넘으면 스튜디오와 같은 한계를 적용한다.
    for label, step, params in motion.samples():
        applied = motion.studio_angles(params)
        cases.append(
            dict(
                case=label,
                step=step,
                requested=params.tolist(),
                parameters=applied.tolist(),
            )
        )
    request = dict(parts=motion.PART_NAMES, cases=cases, distance=motion.NEAR_TARGET_M)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder)
        (path / MODEL_FILE).write_bytes(display_glb.compact(blob))
        (path / REQUEST_FILE).write_text(json.dumps(request))
        command = [NODE, DRIVER, path / MODEL_FILE, path / REQUEST_FILE]
        with subprocess.Popen(command, stdout=subprocess.PIPE) as process:
            output = process.stdout
            for row in cases:
                if "parameters" in row:
                    parts, _ = motion.pose(model, row["parameters"])
                else:
                    params = np.zeros(8)
                    params[4:6] = row["blink"]
                    parts, _ = motion.pose(model, params, eye_angles=row["eyeAngles"])
                errors = {}
                for name, (expected, _) in zip(motion.PART_NAMES, parts, strict=True):
                    chunk = output.read(expected.size * np.dtype(np.float64).itemsize)
                    actual = np.frombuffer(chunk, dtype=np.float64).reshape(
                        expected.shape
                    )
                    error = float(
                        np.linalg.norm(actual - expected, axis=1).max() * 1000
                    )
                    if not 0 <= error <= motion.EYE_TOLERANCE_MM:
                        raise ValueError(
                            f"{row['case']} {name} 표시 정점 불일치 {error}mm"
                        )
                    errors[name] = error
                row.update(maxErrorMm=errors)
            if output.read(1):
                raise ValueError("표시 정점 수가 많습니다.")
            if process.wait():
                raise subprocess.CalledProcessError(process.returncode, command)
    return dict(
        reviewId=key, sourceHash=entry[work_review.MODEL]["sha256"], samples=cases
    )


def audit_contacts(display, gaze, cycle):
    """같은 GLB·자세의 전체 관통 검사만 표시 정점 검증과 결합한다."""
    cases = display["samples"]
    combined = []
    for report, segment in ((gaze, motion.GAZE_BLINK), (cycle, motion.STUDIO_CYCLE)):
        if (
            report["sourceHash"] != display["sourceHash"]
            or report["reviewId"] != display["reviewId"]
            or report["segment"] != segment
            or not report["passed"]
        ):
            raise ValueError(
                "동일 모델의 통과한 독립 시선과 화면 표정 검사가 필요합니다."
            )
        for row in report["samples"]:
            if segment == motion.GAZE_BLINK:
                expected = (row["case"], row["eyeAngles"], row["blink"])
                if len(row["eyeErrorMm"]) != 2 or not all(
                    0 <= v <= motion.EYE_TOLERANCE_MM for v in row["eyeErrorMm"]
                ):
                    raise ValueError("좌우 안구 회전 오차를 확인하세요.")
            else:
                expected = (row["segment"], row["step"], row["parameters"])
            combined.append((expected, row))
    n = len(motion.PART_NAMES)
    for rendered, (expected, row) in zip(cases, combined, strict=True):
        actual = (
            (rendered["case"], rendered["step"], rendered["parameters"])
            if "step" in rendered
            else (rendered["case"], rendered["eyeAngles"], rendered["blink"])
        )
        if (
            json.dumps(actual) != json.dumps(expected)
            or row.get("pairCount") != n * (n - 1) // 2
            or row.get("selfHitsByPart") != [0] * n
            or not row["passed"]
            or not motion.passed(row)
        ):
            raise ValueError("표시 자세와 전체 부품 검사 결과를 대조하세요.")
    return dict(
        samples=len(cases),
        minClearanceMm=min(r["clearanceMm"] for _, r in combined),
        maxRootErrorMm=max(r["rootErrorMm"] for _, r in combined),
        maxDisplayErrorMm=max(max(r["maxErrorMm"].values()) for r in cases),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("review_id")
    parser.add_argument(
        "--contacts",
        type=Path,
        nargs=2,
        metavar=("GAZE", "CYCLE"),
        help="gazeBlink와 studioCycle 전체 검사 결과",
    )
    args = parser.parse_args()
    result = compare(args.project.resolve(), args.review_id)
    if args.contacts:
        result["contacts"] = audit_contacts(
            result, *(json.loads(path.read_text()) for path in args.contacts)
        )
    print(json.dumps(result, indent=2, allow_nan=False))
