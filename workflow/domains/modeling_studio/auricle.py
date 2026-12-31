"""수평 단면에서 귓바퀴의 앞면과 뒷면을 만들고 뿌리만 두상으로 돌려 연결한다."""
import numpy as np
from scipy.interpolate import PchipInterpolator


def folded_section(samples, root, rim, thickness, recess):
    """바깥쪽 거리와 전방 깊이 좌표를 사용한다. 양 끝은 귀 뿌리의 앞뒤다."""
    samples = np.asarray(samples, dtype=float)
    anchor = np.asarray(root, dtype=float)
    tip = np.asarray(rim, dtype=float)
    if anchor.shape != (2,) or tip.shape != (2,) or samples.ndim != 1:
        raise ValueError("단면 좌표는 2차원, 표본 위치는 1차원이어야 합니다.")
    if not np.isfinite([*anchor, *tip, thickness, recess, *samples]).all():
        raise ValueError("유한한 좌표를 입력하세요.")
    if not (0 < thickness < tip[0] - anchor[0] and tip[1] < anchor[1] and 0 <= recess < thickness):
        raise ValueError("귓바퀴 폭과 깊이, 두께 및 오목한 정도를 확인하세요.")
    if np.any((samples < 0) | (samples > 1)):
        raise ValueError("단면 표본은 0부터 1 사이여야 합니다.")

    # 같은 폭에서 뒷면을 일정 두께만큼 물린 뒤 바깥 끝에서 둥글게 닫는다.
    positions = [0, .12, .27, .42, .5, .58, .73, .88, 1]
    span = tip - anchor
    controls = []
    for fraction, relief in ((0, .5), (.22, .5), (.57, .5), (.91, .36),
                             (1, 0), (.91, -.36), (.57, -.5), (.22, -.5), (0, -.5)):
        controls.append(anchor + fraction * span + [0, relief * thickness])
    controls[2][1] -= recess
    return PchipInterpolator(positions, controls)(samples)
