"""이주 앞쪽과 이개강 뒤쪽의 이동을 분리한 양측 귀 조형 도구."""

import numpy as np

STEPS = 16


def _fade(distance):
    weight = np.clip(distance, 0, 1)
    return weight * weight * (3 - 2 * weight)


def shape_concha(vertices_mm, *, center_mm, front_mm, rear_mm, depth_mm):
    """정중면 X=0, 전방 +Z의 두상에 적용한다. 기준점은 오른쪽 이개강 중심이다.

    입력 메시를 보존한다. 같은 높이의 다른 부품은 제외한 두상 정점만 전달하고
    반환한 좌표는 원래 삼각형과 함께 자기 교차 및 접합부 단면을 검사한다.
    """
    points = np.asarray(vertices_mm, dtype=float)
    center = np.asarray(center_mm, dtype=float)
    if points.ndim != 2 or points.shape[1] != 3 or not np.isfinite(points).all():
        raise ValueError("유한한 3차원 두상 정점이 필요합니다.")
    if center.shape != (3,) or not np.isfinite(center).all() or center[0] <= 22:
        raise ValueError("정중면에서 22mm보다 먼 양의 X 기준점이 필요합니다.")
    amounts = np.array([front_mm, rear_mm, depth_mm], dtype=float)
    if (
        amounts.shape != (3,)
        or not np.isfinite(amounts).all()
        or np.any((amounts < 0) | (amounts > 10))
    ):
        raise ValueError("각 변형량은 0~10mm 범위여야 합니다.")
    lateral, height, forward = center
    x, y, z = points.T
    region = (
        (np.abs(np.abs(x) - lateral) < 22)
        & (np.abs(y - height) < 27)
        & (np.abs(z - forward) < 28)
    )
    result = points.copy()
    u, v, w = result[region].T.copy()
    for _ in range(STEPS):
        envelope = (
            _fade((22 - abs(abs(u) - lateral)) / 12)
            * _fade((27 - abs(v - height)) / 9)
            * _fade((28 - abs(w - forward)) / 10)
        )
        rear = np.exp(-(((v - height) / 11) ** 2) - ((w - forward + 4) / 9) ** 2)
        front = np.exp(-(((v - height + 4) / 11) ** 2) - ((w - forward - 6) / 9) ** 2)
        w += envelope * (front_mm * front - rear_mm * rear) / STEPS
        hollow = np.exp(-(((v - height + 5) / 8) ** 2) - ((w - forward - 2) / 6) ** 2)
        u -= np.sign(u) * depth_mm * envelope * hollow / STEPS
    result[region] = np.column_stack((u, v, w))
    return result


def adjust_relief(vertices_mm, *, center_yz_mm, weights, floor_mm, rim_mm):
    """귀 안쪽의 정점 가중치를 사용해 양쪽 이개강과 이주의 높이를 조정한다.

    같은 위치에 투영되는 귀 뒷면과 접합부의 가중치는 0으로 지정한다.
    X만 변경하므로 측면 정사영에서 YZ 좌표가 유지된다. 가림은 다시 검사한다.
    """
    points = np.asarray(vertices_mm, dtype=float)
    center = np.asarray(center_yz_mm, dtype=float)
    influence = np.asarray(weights, dtype=float)
    if points.ndim != 2 or points.shape[1] != 3 or not np.isfinite(points).all():
        raise ValueError("유한한 3차원 두상 정점이 필요합니다.")
    if influence.shape != (len(points),) or not np.all(
        (0 <= influence) & (influence <= 1)
    ):
        raise ValueError("정점마다 0~1 범위의 가중치가 필요합니다.")
    if center.shape != (2,) or not np.isfinite(center).all():
        raise ValueError("귀 안쪽의 높이와 앞뒤 위치를 확인하세요.")
    if not (0 <= floor_mm <= 6 and 0 <= rim_mm <= 3):
        raise ValueError("바닥은 0~6mm, 이주 가장자리는 0~3mm 범위여야 합니다.")
    x, y, z = points.T
    height, forward = center
    envelope = _fade((27 - abs(y - height)) / 9) * _fade((22 - abs(z - forward)) / 10)
    floor = np.exp(-(((y - height + 1) / 10) ** 2) - ((z - forward + 5) / 6.3) ** 2)
    rim = np.exp(-(((y - height - 2) / 6) ** 2) - ((z - forward - 6) / 5.5) ** 2)
    delta = influence * envelope * (rim_mm * rim - floor_mm * floor)
    if np.any((delta != 0) & (abs(x) + delta <= 0)):
        raise ValueError("변형 범위가 정중면에 닿습니다.")
    result = points.copy()
    result[:, 0] += np.sign(x) * delta
    return result
