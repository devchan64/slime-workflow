"""MiniMax H3 영상 요청의 참조 프레임과 동작 및 스텝 규격."""

NO_MOTION_LORA = 'none'
WEAPON_COMBAT_LORA = 'weapon_combat'
MOTION_REPAIR_V2_LORA = 'motion_repair_v2'
FIRST_FRAME = 'first'
BOTH_FRAMES = 'first_last'
LAST_FRAME = 'last'
TEXT_ONLY = 'text'
ART_REFERENCE_MODE = 'ref2va'
MAX_ART_REFERENCES = 9
ART_REFERENCE_FRAMES = range(39, 346, 17)
DIFFUSERS_STEPS = 'diffusers'
EDIT_VIDEO_FILENAME = 'edit-video.mp4'
REFERENCE_TEXT_STAGE = 'reference_text_encode'

REFERENCE_COUNTS = {TEXT_ONLY: 0, FIRST_FRAME: 1, LAST_FRAME: 1, BOTH_FRAMES: 2}


def valid_video_reference_count(mode, count):
    if mode == ART_REFERENCE_MODE:
        return 1 <= count <= MAX_ART_REFERENCES
    return isinstance(mode, str) and REFERENCE_COUNTS.get(mode) == count


def inference_steps(request):
    '''저장된 구형 요청은 실행 횟수를 기록했다. Diffusers 입력은 종료 지점을 하나 더 포함한다.'''
    steps = request['steps']
    return steps if request.get('step_convention') == DIFFUSERS_STEPS else steps + 1
