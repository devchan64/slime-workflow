"""원본 PSD와 별도로 저장하는 레이어 순서와 브러시 획."""
import json
from workflow.common.generation_records import write_record_atomically


def validate_order(stack, count):
    if (not isinstance(stack, dict) or set(stack) - {'order', 'manual', 'strokes'}
            or not 1 <= count <= 64):
        raise ValueError('순서 형식 오류')
    for key in ('order', 'manual'):
        ids = stack.get(key)
        if (not isinstance(ids, list) or len(ids) > count
                or any(type(i) is not int or not 0 <= i < count for i in ids)
                or len(set(ids)) != len(ids)):
            raise ValueError('레이어 번호 오류')
    if len(stack['order']) != count:
        raise ValueError('레이어 수 오류')
    strokes = stack.get('strokes', [])
    if not isinstance(strokes, list) or len(strokes) > 4096:
        raise ValueError('브러시 획 수 오류')
    previous = total = 0
    for stroke in strokes:
        if not isinstance(stroke, dict) or set(stroke) != {'points', 'value', 'radius', 'serial'}:
            raise ValueError('브러시 형식 오류')
        points = stroke['points']
        if (type(stroke['serial']) is not int or not previous < stroke['serial'] < 2**53
                or type(stroke['radius']) not in (float, int) or not 1 <= stroke['radius'] <= 100
                or type(stroke['value']) is not int or abs(stroke['value']) > count
                or not isinstance(points, list) or not points):
            raise ValueError('브러시 설정 오류')
        previous = stroke['serial']
        total += len(points)
        if total > 100000 or any(not isinstance(p, list) or len(p) != 2 or
                                 any(type(v) not in (int, float) or not -32768 <= v <= 32768 for v in p)
                                 for p in points):
            raise ValueError('브러시 좌표 오류')
    return stack


def order_record(folder, count, stack=None):
    path = folder/'layer-order.json'
    if path.is_symlink():
        raise ValueError('저장 경로 오류')
    if stack is not None:
        write_record_atomically(path, validate_order(stack, count))
    elif path.exists():
        stack = validate_order(json.loads(path.read_bytes()), count)
    return stack
