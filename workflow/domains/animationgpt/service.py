"""AnimationGPT 생성 요청과 이력의 읽기 전용 미리보기."""
import base64
from workflow.common import cpu_generation as cpu
from workflow.common.cpu_job_files import DONE
from workflow.common.generation_records import validate_history_tag
from workflow.common.generation_storage import resolve_generation_paths
from workflow.common.management_commands import GENERATION_COMMAND_NAME
from . import contract as c
from .pipeline import validate_request, validate_upstream


def ready():
    from workflow.common.animationgpt_model_download import (
        inspect_animationgpt_model_files, inspect_author_t5_model_files, inspect_author_weight,
    )
    if not c.PYTHON.is_file() or not c.LEGACY.is_file():
        raise ValueError('워크플로와 AnimationGPT 제작자 Python 3.10 환경을 준비하세요.')
    validate_upstream(c.SOURCE)
    if not (inspect_animationgpt_model_files() and inspect_author_t5_model_files() and inspect_author_weight()):
        raise ValueError('모델 관리에서 AnimationGPT 가중치를 준비하세요.')


def result(job, state, command, payload):
    if state['status'] != DONE:
        raise ValueError('완료한 모션만 조회할 수 있습니다.')
    if command == c.EXPORT:
        return cpu.archive_chunk(job, state, payload, c.ARCHIVE)
    import numpy as np
    directory = job / c.RESULT
    joints = np.load(directory / c.JOINTS, allow_pickle=False)
    video = directory / c.POSE
    return dict(joints=joints.tolist(), fps=state['fps'],
                video=base64.b64encode(video.read_bytes()).decode() if state['pose_available'] else None)


def execute(command, payload):
    if command == GENERATION_COMMAND_NAME:
        values = dict(payload)
        tag = validate_history_tag(values.pop(c.TAG, ''))
        if not tag:
            raise ValueError('생성 이력 태그를 입력하세요.')
        request = validate_request(values)
        ready()
        root, _ = resolve_generation_paths(c.ROOT, c.SERVICE)
        return cpu.submit(c, root, c.PYTHON, dict(request=request, history_tag=tag, phase=c.PHASES[0]))
    fields = {c.PREVIEW: {'id'}, c.EXPORT: {'id','offset'}}
    return cpu.execute(c, command, payload, fields, result)
