"""r27.200 눈썹을 정면 원화의 외곽에서 대칭으로 생성하고 개별 조명으로 확인한다."""

import argparse
import hashlib
from pathlib import Path

import numpy as np
from scipy.interpolate import PchipInterpolator

from scripts import head_material_review as review
from scripts.head_reference_eyes import display_glb, ear, fit, geometry, surface
from workflow.domains.modeling_studio import appearance

BASE_HASH = "b92c8127e218361fb9d58103cf21cd359c8f71bd3a724c0abd528472e896321a"
MATERIALS = "materials"
MATERIAL = "material"
# r27.1 정면 왼쪽 눈썹의 열, 위쪽 행, 아래쪽 행
OUTLINE = np.array(
    [
        [109, 158, 158],
        [114, 150, 157],
        [122, 145, 155],
        [134, 141, 154],
        [142, 141, 155],
        [154, 143, 157],
        [166, 145, 160],
        [178, 148, 163],
        [182, 150, 164],
        [186, 158, 162],
        [187, 161, 161],
    ]
)


def pigment(x, y, z):
    top, bottom = PchipInterpolator(OUTLINE[:, 0], OUTLINE[:, 1:], extrapolate=False)(
        np.clip(x, 109, 187)
    ).T
    edge = np.minimum.reduce([y - top, bottom - y, x - 109, 187 - x])
    weight = fit.smooth((edge + 2.0) / 3) * fit.smooth((z - 35) / 12)
    shade = fit.smooth((y - top) / np.maximum(1, bottom - top))
    brow = np.array([110, 61, 29]) - shade[:, None] * [48, 31, 14]
    return (review.SKIN + (brow - review.SKIN) * weight[:, None]) / 255


def build(data, views):
    if hashlib.sha256(data).hexdigest() != BASE_HASH:
        raise ValueError("r27.200 원본을 확인하세요.")
    model = geometry.parse_binary_model(data)
    _, primitive, p, _, _ = surface.read_part(model, 0)
    origin, axes = ear.review.camera(0, views)
    mirror = p.copy() * 1000
    mirror[:, 0] = -abs(mirror[:, 0])
    screen = mirror @ axes.T + origin
    colors = pigment(screen[:, 0], screen[:, 1], mirror[:, 2])
    primitive[display_glb.ATTRIBUTES][appearance.VERTEX_COLOR_FIELD] = (
        model.append_accessor_values(colors**2.2, geometry.GLB_VECTOR_FORMAT)
    )
    material = model.document[MATERIALS][primitive[MATERIAL]]
    material[appearance.MATERIAL_PROPERTY_FIELD][appearance.BASE_COLOR_FIELD] = (
        appearance.DEFAULT_MATERIAL_COLOR
    )
    return display_glb.compact_model(model)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "source", "before", "out"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    data = build(
        (args.before / ear.stage.MODEL).read_bytes(),
        ear.inputs(args.root, args.source)[0],
    )
    args.out.mkdir()
    (args.out / ear.stage.MODEL).write_bytes(data)


def compare_lights(mesh, views, refs):
    """같은 피부의 눈 밑과 볼의 밝기 차를 원화 및 두 조명에서 대조한다."""
    rows = []
    stats = []
    for slot, x in [(0, 150), (1, 214), (7, 194)]:
        key = review.render(mesh, views, slot)[1]
        fill = review.render(mesh, views, slot, light=review.FILL_LIGHT)[1]
        images = (refs[slot], key, fill)
        rows.append(np.hstack([img[120:270, x - 80 : x + 80] for img in images]))

        def contrast(image, x=x):
            green = image[:, :, 1].astype(float)
            return float(
                green[239:251, x - 20 : x + 20].mean()
                - green[212:224, x - 20 : x + 20].mean()
            )

        stats.append(
            {
                "slot": slot,
                "reference": contrast(images[0]),
                "key": contrast(key),
                "fill": contrast(fill),
            }
        )
    return np.vstack(rows), stats
