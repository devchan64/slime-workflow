"""등록된 통합 두상의 기본색과 스튜디오 홍채 셰이더를 같은 가시 화소에서 비교한다."""

import argparse
import base64
import hashlib
import io
import json
from pathlib import Path
import subprocess

import numpy as np
from PIL import Image
from workflow.domains.modeling_studio import (
    depth_contours as dc,
    display_glb,
    geometry,
    head_sheet,
    mannequin_socket,
    trial_review as trial,
    replay_review as replay,
    work_review as review,
)

EXPORTER = Path(__file__).with_name("modeling_iris_sources.mjs")
NODE = "node"
BACKEND = "egl"
VERTEX = "irisVertex"
FRAGMENT = "irisFragment"
MAPS = "maps"
MODEL_VIEW = "modelViewMatrix"
INSET_IRIS = "studioInsetIris"
INSET_OPTION = "--inset-iris"
POSITION = "pos"
COLOR = "base"
SHEET = "iris.png"
REPORT = "iris.json"
OUTPUT_FORMAT = "PNG"
# r27.1 원화의 검수 중심을 유지한다. 같은 위치에서 기존 r27.65와 비교한다.
CAMERA_HASH = "efd01a3a3e85d9ccc10b40434413b01f2e61e2f85a80dcc845162440f8de512e"
REFERENCE_HASH = "42d8fe8b94aa9c1731e4831fa06cf013fe0579e212f3c57a5bc42803d2fb13ac"
INPUT_HASHES = "inputs"
REVIEW_ENTRY = "review"
CROPS = ((0, 150), (1, 214), (7, 194), (2, 286), (6, 128))
HEIGHT = 276
ZOOM = 4
VERTEX_SOURCE = """#version 330
in vec3 pos;
in vec3 base;
out vec3 studioEyeView;
out vec3 studioEyeOffset;
out vec3 original;
uniform mat4 modelViewMatrix;
uniform vec3 studioEyeCenter;
void main(){
vec3 position=pos;
vec4 mvPosition=vec4(pos,1.);
bool isOrthographic=true;
original=base;
"""
VERTEX_END = """
gl_Position=vec4((float(gl_VertexID)+.5)/8192.-1.,0.,0.,1.);
}"""
FRAGMENT_SOURCE = """#version 330
#define texture2D texture
in vec3 studioEyeView;
in vec3 studioEyeOffset;
in vec3 original;
out vec4 result;
"""
FRAGMENT_END = """
void main(){
result=vec4(studioIris(original,normalize(studioEyeOffset),normalize(studioEyeView)),1.);
}"""
BATCH = 16384


def shade(ctx, program, buffer, texture, params):
    """정면 기준 구면 좌표와 직교 카메라 방향에 실제 GLSL을 적용한다."""
    import moderngl

    texture.use(0)
    result = np.empty((len(params), 3), dtype=float)
    for start in range(0, len(params), BATCH):
        data = params[start : start + BATCH]
        vertices = ctx.buffer(data.astype("f").tobytes())
        try:
            array = ctx.simple_vertex_array(program, vertices, POSITION, COLOR)
            try:
                array.render(mode=moderngl.POINTS)
                rgb = np.frombuffer(
                    buffer.read(components=3, dtype="f4"), dtype="f"
                ).reshape(-1, 3)[: len(data)]
                result[start : start + len(data)] = (
                    np.maximum(rgb, 0) ** (1 / 2.2) * 255
                )
            finally:
                array.release()
        finally:
            vertices.release()
    if not np.isfinite(result).all():
        raise ValueError("홍채 셰이더가 유한하지 않은 값을 반환했습니다.")
    return result.clip(0, 255)


def span(image):
    """지정된 중앙 16개 행에서 가장 긴 어두운 구간의 폭과 중심을 원화 픽셀로 기록한다."""
    measurements = []
    for row in image[145:161, :, 1]:
        intervals = np.flatnonzero(np.diff(np.r_[0, row < 125, 0])).reshape(-1, 2)
        if not len(intervals):
            raise ValueError("홍채 측정 구간이 비어 있습니다.")
        start, end = max(intervals, key=lambda pair: pair[1] - pair[0])
        measurements.append(((end - start) / ZOOM, (start + end) / (2 * ZOOM)))
    return np.median(measurements, axis=0).tolist()


def render(blob, reference, views, *, inset_iris=False):
    import moderngl

    model = geometry.parse_binary_model(blob, readonly=True)
    if display_glb.UNSUPPORTED.intersection(model.document):
        raise ValueError("외부 리소스가 없는 통합 두상 검수본만 지원합니다.")
    parts = list(model.collect_mesh_parts())
    if len(parts) < 3 or any(
        model.names.get(name) != parts[i][0]
        for i, name in enumerate(mannequin_socket.PART_NAMES)
    ):
        raise ValueError("두상과 독립 안구의 순서를 확인하세요.")
    vertices, faces, colors = trial.assembled(blob)
    source = json.loads(subprocess.check_output([NODE, str(EXPORTER)], input=blob))
    ctx = moderngl.create_standalone_context(backend=BACKEND)
    try:
        program = ctx.program(
            vertex_shader=VERTEX_SOURCE + source[VERTEX] + VERTEX_END,
            fragment_shader=FRAGMENT_SOURCE + source[FRAGMENT] + FRAGMENT_END,
        )
        program[INSET_IRIS].value = inset_iris
        buffer = ctx.simple_framebuffer((BATCH, 1), components=4, dtype="f4")
        buffer.use()
        eyes = []
        start = len(parts[0][2])
        for i, name in enumerate(mannequin_socket.PART_NAMES[1:], 1):
            stop = start + len(parts[i][2])
            eye = vertices[start:stop]
            center = (eye.max(0) + eye.min(0)) / 2
            data = source[MAPS][name]
            texture = ctx.texture(
                (data["width"], data["height"]), 4, base64.b64decode(data["rgba"])
            )
            texture.repeat_x = texture.repeat_y = False
            eyes.append((start, stop, center, texture))
            start = stop
        rows = []
        stats = []
        for slot, mid in CROPS:
            view = views[slot]
            projected = dc.project(vertices, slot, view)
            projected[:, :2] = (projected[:, :2] - [mid, 292]) * ZOOM + [207, 138]
            ids, weights = dc.visible_triangle_samples(projected, faces)
            mask = ids[:HEIGHT] >= 0
            corners = faces[ids[:HEIGHT][mask]]
            w = weights[:HEIGHT][mask, :, None]
            image = np.full((*mask.shape, 3), 255, np.uint8)
            image[mask] = (colors[corners] * w).sum(1).clip(0, 255)
            shaded = image.copy()
            ray = (
                dc.project(np.eye(3), slot, view)
                - dc.project(np.zeros((3, 3)), slot, view)
            )[:, 2]
            matrix = np.eye(4, dtype="f")
            matrix[2, :3] = ray / np.linalg.norm(ray)
            program[MODEL_VIEW].write(matrix.T.copy())
            y, x = np.where(mask)
            for first, last, center, texture in eyes:
                chosen = (corners[:, 0] >= first) & (corners[:, 0] < last)
                if not chosen.any():
                    continue
                points = (vertices[corners[chosen]] * w[chosen]).sum(1) - center
                normal = points / np.linalg.norm(points, axis=1)[:, None]
                pixels = y[chosen], x[chosen]
                params = np.c_[normal, (image[pixels] / 255) ** 2.2]
                shaded[pixels] = shade(ctx, program, buffer, texture, params)
            target = Image.fromarray(reference[slot]).transform(
                (head_sheet.SIZE, HEIGHT),
                Image.Transform.AFFINE,
                (0.25, 0, mid - 51.75, 0, 0.25, 154.5),
                Image.Resampling.BICUBIC,
            )
            panels = [np.asarray(target), image, shaded]
            stats.append(dict(slot=slot, spans=[span(panel) for panel in panels]))
            rows.append(np.hstack(panels))
        stream = io.BytesIO()
        Image.fromarray(np.vstack(rows)).save(stream, format=OUTPUT_FORMAT)
        return stream.getvalue(), stats
    finally:
        ctx.release()


def fixed_views(root, item):
    """고정 확대 영역을 사용하므로 원화와 카메라가 일치한 재생성 기록만 허용한다."""
    path = (root / item[review.MODEL]["path"]).with_name(trial.REPORT)
    if not path.is_relative_to(root) or path.resolve() != path:
        raise ValueError("검수 기록 경로를 확인하세요.")
    raw = path.read_bytes()
    report = json.loads(raw)
    if REVIEW_ENTRY not in report:
        binding = path.with_name(replay.REVIEW_BINDING)
        if binding.is_symlink() or not binding.is_file():
            raise ValueError("검수 기록과 원화의 연결 정보가 없습니다.")
        report = json.loads(binding.read_bytes())
        if (report.get("reportHash") != hashlib.sha256(raw).hexdigest()
            or report.get(INPUT_HASHES) != replay._fingerprints(root / trial.INPUTS)):
            raise ValueError("원화 입력 또는 연결된 조형 기록이 변경됐습니다.")
    if any(
        report[REVIEW_ENTRY][kind] != item[kind]
        for kind in (review.MODEL, review.COMPARISON)
    ):
        raise ValueError("모델과 비교표가 같은 검수 기록에 속하지 않습니다.")
    camera = (root / trial.INPUTS / trial.VIEWS).read_bytes()
    if (
        hashlib.sha256(camera).hexdigest() != CAMERA_HASH
        or report[INPUT_HASHES][trial.VIEWS] != CAMERA_HASH
        or report[INPUT_HASHES][replay.REFERENCE] != REFERENCE_HASH
    ):
        raise ValueError("r27.1 원화와 등록 시점의 고정 카메라가 필요합니다.")
    return json.loads(camera)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("review_id")
    parser.add_argument("output", type=Path)
    parser.add_argument("--register", action="store_true")
    parser.add_argument(INSET_OPTION, action="store_true", help="스튜디오의 깊은 홍채 평면으로 비교")
    args = parser.parse_args()
    root = args.project.resolve()
    item = review.entries(root)[args.review_id]
    blob = review.read_asset(root, item, review.MODEL)
    comparison = review.read_asset(root, item, review.COMPARISON)
    reference = np.asarray(Image.open(io.BytesIO(comparison))).reshape(
        8, head_sheet.SIZE, 3 * head_sheet.SIZE, 3
    )[:, :, : head_sheet.SIZE]
    views = fixed_views(root, item)
    png, stats = render(blob, reference, views, inset_iris=args.inset_iris)
    report = dict(sourceHash=item[review.MODEL]["sha256"], measurements=stats, insetIris=args.inset_iris)
    path = args.output.resolve()
    if args.register:
        candidate = path / SHEET
        if not candidate.is_relative_to(root) or not review.ALLOWED.fullmatch(
            str(candidate.relative_to(root))
        ):
            raise ValueError("프로젝트 내부 검수 폴더를 지정하세요.")
        record = trial.store_file(root, candidate, png)
        trial.store_file(root, path / REPORT, json.dumps(report, indent=2).encode())
        item[review.IRIS_FIT] = record
        review.register(root, {args.review_id: item})
    else:
        path.mkdir(parents=True, exist_ok=False)
        (path / SHEET).write_bytes(png)
        (path / REPORT).write_text(json.dumps(report, indent=2))
    print(json.dumps(report))


if __name__ == "__main__":
    main()
