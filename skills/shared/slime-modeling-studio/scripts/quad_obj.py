"""검증한 GLB의 바인드 형상을 편집용 OBJ 텍스트 스트림에 기록한다. UV와 스킨은 제외한다."""

import numpy as np

from workflow.domains.modeling_studio import topology
from workflow.domains.modeling_studio.geometry import parse_binary_model


def write_quad_obj(content, stream):
    """호출자가 새 후보 파일을 열고 실패한 불완전 파일을 채택하지 않도록 관리한다."""
    model = parse_binary_model(content)
    transforms = model.calculate_world_transforms()
    offset = 1
    for index, (node, primitive, vertices, faces) in enumerate(
        model.collect_mesh_parts()
    ):
        matrix = transforms[node]
        points = vertices @ matrix[:3, :3].T + matrix[:3, 3]
        print(f"o part_{index}", file=stream)
        np.savetxt(stream, points, fmt="v %.9g %.9g %.9g")
        data = primitive.get("extras", {}).get(topology.QUAD_DATA)
        if data:
            loops = np.asarray(data["quads"], dtype=int)
            if (
                loops.ndim != 2
                or loops.shape[1] != 4
                or loops.min() < 0
                or loops.max() >= len(points)
            ):
                raise ValueError("잘못된 사각형 정점 번호입니다.")
            if data["mode"] == topology.PAIR_MODE:
                pairs = np.asarray(data["trianglePairs"], dtype=int)
                if (
                    pairs.shape != (len(loops), 2)
                    or pairs.min() < 0
                    or pairs.max() >= len(faces)
                    or len(np.unique(pairs)) != pairs.size
                ):
                    raise ValueError("사각형과 삼각형의 대응표를 확인하세요.")
                source = faces[pairs]
                remaining = np.delete(faces, pairs.ravel(), axis=0)
            elif data["mode"] == topology.FULL_MODE:
                source = faces.reshape(-1, 2, 3)
                remaining = faces[:0]
            else:
                raise ValueError("사각형 변환 방식을 확인하세요.")
            expected = loops[:, [0, 1, 2, 0, 2, 3]].reshape(-1, 6)
            if not np.array_equal(
                np.sort(source.reshape(-1, 6), axis=1), np.sort(expected, axis=1)
            ):
                raise ValueError("현재 삼각형과 사각형 원본이 다릅니다.")
            np.savetxt(stream, loops + offset, fmt="f %d %d %d %d")
            faces = remaining
        np.savetxt(stream, faces.astype(np.int64) + offset, fmt="f %d %d %d")
        offset += len(points)
