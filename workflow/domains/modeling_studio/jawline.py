"""목과 분리된 두상의 투영 하단을 고정 원화의 턱선과 같은 X에서 비교한다."""
import numpy as np

from . import depth_contours, surface

FIELD = "jawline"
PART = "part"
TRACES = "traces"
SAMPLES = 201


def lower_edge(pixels, edges, columns):
    """삼각형 변과 수직선의 교점 중 가장 아래를 택한다. 빈 열은 보간하지 않는다."""
    start, end = pixels[edges, :2].transpose(1, 0, 2)
    dx = end[:, 0] - start[:, 0]
    bottom = np.full(len(columns), -np.inf)
    for index, x in enumerate(columns):
        hit = (start[:, 0] - x) * (end[:, 0] - x) <= 0
        left, right = start[hit], end[hit]
        span = dx[hit]
        if not len(span):
            raise ValueError("턱선 범위에 두상이 없는 열이 있습니다.")
        ratio = np.divide(x - left[:, 0], span, out=np.zeros_like(span), where=span != 0)
        y = left[:, 1] + ratio * (right[:, 1] - left[:, 1])
        bottom[index] = np.where(span == 0, np.maximum(left[:, 1], right[:, 1]), y).max()
    return bottom


def measure(pixels, edges, trace):
    """원화 픽셀 단위로 잰다. 양수는 원화보다 아래로 내려온 부분이다."""
    try:
        points = np.asarray(trace, dtype=float)
    except (TypeError, ValueError) as error:
        raise ValueError("턱선은 원화 좌표 쌍으로 지정하세요.") from error
    if (points.ndim != 2 or points.shape[1] != 2 or not 2 <= len(points) <= SAMPLES
            or not np.isfinite(points).all() or not np.all(np.diff(points[:, 0]) > 0)):
        raise ValueError("턱선은 X가 증가하는 원화 좌표 쌍으로 지정하세요.")
    x, y = points.T
    columns = np.linspace(x[0], x[-1], SAMPLES)
    error = lower_edge(pixels, edges, columns) - np.interp(columns, x, y)
    return dict(meanAbsPx=float(np.abs(error).mean()), biasPx=float(error.mean()),
                maxAbsPx=float(np.abs(error).max()), errorsPx=error.round(5).tolist())


def compare(before, after, views, options):
    """두 모델에 동일한 두상 부위 번호와 고정 시점을 사용한다."""
    if not isinstance(options, dict) or set(options) != {PART, TRACES}:
        raise ValueError("두상 번호와 턱선 좌표를 지정하세요.")
    part, traces = options[PART], options[TRACES]
    if type(part) is not int or part < 0 or not isinstance(traces, dict) or not traces:
        raise ValueError("두상 번호 또는 시점별 턱선을 확인하세요.")
    available = {str(i): i for i in range(len(views))}
    if not traces.keys() <= available.keys():
        raise ValueError("턱선 카메라 번호를 확인하세요.")

    def evaluate(model):
        try:
            vertices, faces = surface.read_part(model, part)[2:4]
        except IndexError as error:
            raise ValueError("두상 메시 번호가 범위를 벗어났습니다.") from error
        edges = surface.edge_table(faces)[0]
        results = {}
        for key, trace in traces.items():
            i = available[key]
            pixels = depth_contours.project(vertices, i, views[i])
            results[key] = measure(pixels, edges, trace)
        return results

    return dict(before=evaluate(before), after=evaluate(after))
