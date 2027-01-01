"""독립 귓바퀴의 뿌리를 고정하고 상단 후연과 벌어짐을 조절한다."""

import numpy as np
from scipy.spatial import cKDTree

from scripts.ear_rear_contours import smooth
from scripts.stage_ear_placement import rim


def spread(points, faces, angle_deg, upper_mm, relief_mm):
    """미터 단위 두상 좌표에서 좌우 대칭으로 이동한다. 절개선은 변형하지 않는다."""
    width, y, back = (points * 1000).T
    sign = np.sign(width)
    width = abs(width)
    back = -back
    distance = cKDTree(rim(points, faces)).query(points)[0] * 1000
    free = smooth((distance - 1) / 10) * smooth((width - 72) / 8)
    angle = (
        smooth((y - 805) / 10)
        * smooth((837 - y) / 8)
        * np.deg2rad(angle_deg)
        * free
        * smooth((back - 12) / 20)
    )
    dx = width - 75
    db = back - 18
    shift = dx * (np.cos(angle) - 1) + db * np.sin(angle)
    depth = db * (np.cos(angle) - 1) - dx * np.sin(angle)
    depth += (
        upper_mm * free * np.exp(-(((y - 841.8) / 2.6) ** 2)) * smooth((back - 21) / 12)
    )
    depth -= (
        smooth((y - 805) / 10)
        * relief_mm
        * free
        * np.exp(-(((width - 81) / 5) ** 2) - ((y - 818) / 15) ** 2)
        * smooth((back - 24) / 10)
        * smooth((45 - back) / 5)
    )
    return points + np.column_stack([sign * shift, np.zeros_like(y), -depth]) * 0.001
