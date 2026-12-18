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


def read_merge(folder):
    path = folder / 'layer-merge.json'
    if path.is_symlink():
        raise ValueError('병합 경로 오류')
    return json.loads(path.read_bytes()) if path.exists() else None


def save_merge(folder, count, payload):
    import base64
    from io import BytesIO
    from PIL import Image
    path = folder / 'layer-merge.json'
    if path.is_symlink():
        raise ValueError('병합 경로 오류')
    if payload == {'remove': True}:
        path.unlink(missing_ok=True)
        return
    if set(payload) != {'scope', 'visible', 'stack', 'png'} or payload['scope'] not in ('selected', 'all'):
        raise ValueError('병합 형식 오류')
    if not isinstance(payload['stack'], dict):
        raise ValueError('병합 순서 오류')
    base_count = count
    count = validate_restores(payload['stack'].get('restores', []), count)
    visible = payload['visible']
    if (not isinstance(visible, list) or len(visible) != count or any(type(v) is not bool for v in visible)
            or (payload['scope'] == 'selected' and not any(visible))):
        raise ValueError('병합 선택 오류')
    stack = payload['stack']
    validate_order({k: v for k, v in stack.items() if k not in ('patterns', 'restores')}, count)
    patterns = stack.get('patterns', [])
    if not isinstance(patterns, list) or len(patterns) > 32:
        raise ValueError('패턴 수 오류')
    total = 0
    for patch in patterns:
        if (not isinstance(patch, dict) or set(patch) != {'source', 'target', 'pick', 'size', 'feather', 'strokes'}
                or any(type(patch[k]) is not int or not 0 <= patch[k] < base_count for k in ('source', 'target'))
                or type(patch['size']) is not int or not 2 <= patch['size'] <= 128
                or type(patch['feather']) is not int or not 0 <= patch['feather'] <= 32
                or not isinstance(patch['pick'], list) or len(patch['pick']) != 2
                or any(type(v) is not int or not 0 <= v < 1024 for v in patch['pick'])
                or not patch['strokes']):
            raise ValueError('패턴 설정 오류')
        validate_order(dict(order=stack['order'], manual=[], strokes=patch['strokes']), count)
        total += sum(len(stroke['points']) for stroke in patch['strokes'])
        if total > 100000 or any(stroke['value'] not in (0, 1) for stroke in patch['strokes']):
            raise ValueError('마스크 획 오류')
    png = payload['png']
    if not isinstance(png, str) or len(png) > 6000000:
        raise ValueError('병합 이미지 크기 오류')
    with Image.open(BytesIO(base64.b64decode(png, validate=True)), formats=['PNG']) as image:
        if image.size != (1024, 1024) or image.mode != 'RGBA' or image.is_animated:
            raise ValueError('병합 이미지 형식 오류')
        clean = BytesIO()
        image.info.clear()
        image.save(clean, format='PNG')
    write_record_atomically(path, {**payload, 'png': base64.b64encode(clean.getvalue()).decode('ascii')})


def validate_restores(restores, count):
    if not isinstance(restores, list) or len(restores) > min(16, 64-count):
        raise ValueError('복원 레이어 수 오류')
    total = 0
    for patch in restores:
        if (not isinstance(patch, dict) or set(patch) != {'paths', 'dx', 'dy', 'feather', 'white'}
                or any(type(patch[k]) is not int or abs(patch[k]) > 1024 for k in ('dx', 'dy'))
                or type(patch['white']) is not bool or type(patch['feather']) is not int
                or not 0 <= patch['feather'] <= 32 or not isinstance(patch['paths'], list)
                or not 1 <= len(patch['paths']) <= 32):
            raise ValueError('원본 복원 설정 오류')
        for path in patch['paths']:
            if (not isinstance(path, dict) or set(path) != {'subtract', 'points'}
                    or type(path['subtract']) is not bool or not isinstance(path['points'], list)
                    or not 3 <= len(path['points']) <= 256):
                raise ValueError('닫힌 패스 형식 오류')
            total += len(path['points'])
            if total > 1024 or any(not isinstance(p, list) or len(p) != 6 or
                    any(type(n) not in (int, float) or not -1024 <= n <= 2048 for n in p)
                    or not 0 <= p[0] <= 1024 or not 0 <= p[1] <= 1024 for p in path['points']):
                raise ValueError('패스 좌표 오류')
        if all(path['subtract'] for path in patch['paths']):
            raise ValueError('복원할 영역이 없습니다.')
    return count + len(restores)
