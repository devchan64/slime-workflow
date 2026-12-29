"""오디오 모델 및 작업 파일의 위치와 저장 형식."""

AUDIO_DIRECTORY = 'audio'
AUDIO_RUNTIME_DIRECTORY = 'audio-model-runtime'
ATTEMPTS_DIRECTORY = 'attempts'
REQUEST_FILENAME = 'request.json'
RESULT_FILENAME = 'result.json'
SOUND_OUTPUT = 'sound.wav'
MUSIC_OUTPUT = 'music.wav'
WAV_FORMAT = 'wav'
LOG_FILENAME = 'worker.log'


MODEL_DIRECTORY = '.model'


def shared_model_root(model_root):
    '''분리 설치된 모델의 공용 상위 경로를 반환한다. 기존 번들 전용 구조면 None이다.'''
    if model_root.parent.name == AUDIO_DIRECTORY:
        return model_root.parent.parent
    if model_root.parent.name == AUDIO_RUNTIME_DIRECTORY:
        return model_root.parents[2] / MODEL_DIRECTORY
    return None


MUSIC_WORKER_PATH = 'generators/music/worker.py'


def music_worker_command(root, python, service, job):
    """접수와 상주 모델 인계에서 같은 고정 실행 경로와 인자를 확인한다."""
    return [str(python), '-u', str(root / MUSIC_WORKER_PATH), '--service', service, '--job-dir', str(job)]
