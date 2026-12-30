"""SAM 2.1 CPU 추적 요청과 마스크 결과."""
import base64
import hashlib

from workflow.common import cpu_generation as cpu
from workflow.common.generation_records import validate_history_tag
from workflow.common.generation_storage import resolve_generation_paths
from workflow.common.management_commands import GENERATION_COMMAND_NAME
from generators.common.setup_rocm import ROCM_PYTHON_EXECUTABLE
from workflow.common.video_sam2 import FPS, MASK, OUTPUT, MAX_FRAMES, WEIGHTS, point_inputs
from workflow.generators.minimax_h3_ref2va.contracts import decode_video_attachment, validate_video_content
from . import contract as c

SUBMIT_FIELDS = {'video', 'objects', 'history_tag'}


def validate(payload):
    if set(payload) != SUBMIT_FIELDS:
        raise ValueError('video, objects, history_tag만 지정하세요.')
    tag = validate_history_tag(payload['history_tag'])
    objects = payload['objects']
    if not tag or not isinstance(objects, list) or not 1 <= len(objects) <= c.MAX_OBJECTS:
        raise ValueError('이력 태그와 대상 1~4개가 필요합니다.')
    for points in objects:
        if not isinstance(points, list) or not 1 <= len(points) <= c.MAX_POINTS:
            raise ValueError('대상마다 1~64개 점을 지정하세요.')
        for point in points:
            if not isinstance(point, list) or len(point) != 3 or any(type(n) is not int for n in point):
                raise ValueError('점마다 정수 [x, y, 포함 여부]를 입력하세요.')
    data = decode_video_attachment(payload['video'])
    width, height, fps, count = validate_video_content(data)
    if abs(fps - FPS) > .001 or count > MAX_FRAMES:
        raise ValueError('24fps, 22~107프레임 MP4가 필요합니다.')
    point_inputs(objects, (width, height))
    return data, dict(source=hashlib.sha256(data).hexdigest(), width=width, height=height,
                      frames=count, history_tag=tag, objects=objects)


def result(job, state, command, payload):
    if state['status'] != c.DONE:
        raise ValueError('완료한 작업만 내려받을 수 있습니다.')
    if command == c.PREVIEW:
        frame = payload.get('frame')
        if type(frame) is not int or not 1 <= frame <= state['frames']:
            raise ValueError('프레임 번호를 확인하세요.')
        png = job / c.OUTPUT_DIR / OUTPUT.format(frame - 1)
        return dict(frame=frame, png=base64.b64encode(png.read_bytes()).decode())
    if command == c.MASKS:
        number = payload.get('object')
        if type(number) is not int or not 1 <= number <= len(state['objects']):
            raise ValueError('대상 번호를 확인하세요.')
        frames = job / c.OUTPUT_DIR
        masks = [base64.b64encode((frames / MASK.format(number, i)).read_bytes()).decode()
                 for i in range(state['frames'])]
        return dict(source=state['source'], masks=masks)
    return cpu.archive_chunk(job, state, payload, c.ARCHIVE)


def execute(command, payload):
    if command == GENERATION_COMMAND_NAME:
        if not (c.MODEL / WEIGHTS).is_file() or not ROCM_PYTHON_EXECUTABLE.is_file():
            raise ValueError('SAM 2.1 가중치와 영상 실행 환경을 준비하세요.')
        data, request = validate(payload)
        root, _ = resolve_generation_paths(c.ROOT, c.SERVICE)
        return cpu.submit(c, root, ROCM_PYTHON_EXECUTABLE, request, {c.VIDEO: data})
    fields = {c.EXPORT: {'id','offset'}, c.MASKS: {'id','object'}, c.PREVIEW: {'id','frame'}}
    return cpu.execute(c, command, payload, fields, result)
