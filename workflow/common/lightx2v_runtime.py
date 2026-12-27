"""고정된 공식 LightX2V 소스를 작업자 전용 경로에 준비한다."""
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from workflow.common.management_commands import MODEL_PREPARATION_RUNNING, PREPARATION_COMMAND_NAME
from workflow.common.model_download_records import track_model_download
from workflow.common.model_prepare_process import inspect_registered_preparation_strict, start_registered_preparation

ROOT = Path(__file__).resolve().parents[2]
INFERENCE_MODULE = 'lightx2v/infer.py'
SERVICE = 'lightx2v-runtime'
REVISION = '3bcb8f9603fc196919443dba0ca863885dc14a92'
REPOSITORY = 'https://github.com/ModelTC/LightX2V.git'
DIRECTORY = ROOT / '.local' / SERVICE / REVISION


DEPS = DIRECTORY.parent / "python-deps"


def source_ready():
    if not (DIRECTORY / INFERENCE_MODULE).is_file():
        return False
    result = subprocess.run(['git','-C',str(DIRECTORY),'rev-parse','HEAD'],capture_output=True,text=True)
    return result.returncode == 0 and result.stdout.strip() == REVISION


def prepare_source():
    if source_ready():
        return
    DIRECTORY.parent.mkdir(parents=True,exist_ok=True)
    with track_model_download(SERVICE+'/source'), TemporaryDirectory(dir=DIRECTORY.parent) as tmp:
        checkout = Path(tmp) / 'source'
        subprocess.run(['git','init','-q',str(checkout)],check=True)
        subprocess.run(['git','-C',str(checkout),'fetch','--depth=1',REPOSITORY,REVISION],check=True)
        subprocess.run(['git','-C',str(checkout),'checkout','--detach','-q',REVISION],check=True)
        if not (checkout/INFERENCE_MODULE).is_file():
            raise ValueError('LightX2V 추론 모듈이 없습니다.')
        checkout.rename(DIRECTORY)


def ready():
    return source_ready() and all((DEPS / name).is_dir() for name in
                                  ('loguru-0.7.3.dist-info', 'pillow_heif-1.9.0.dist-info'))


def prepare():
    from generators.common.setup_rocm import ROCM_PYTHON_EXECUTABLE
    prepare_source()
    if not ready():
        with track_model_download(SERVICE+'/python-deps'):
            subprocess.run([str(ROCM_PYTHON_EXECUTABLE), '-m','pip','install','--no-deps','--only-binary=:all:',
                            '--upgrade','--target',str(DEPS),'loguru==0.7.3','pillow-heif==1.9.0'],check=True)


def manage(command):
    state = inspect_registered_preparation_strict(ROOT,SERVICE)
    installed = ready()
    if command == PREPARATION_COMMAND_NAME and not installed and state != MODEL_PREPARATION_RUNNING:
        state = start_registered_preparation(ROOT,SERVICE)['preparation_status']
    return {'ready':installed,'generation_ready':False,'preparation_status':state,
            'message':'lightx2v.infer 소스 준비 완료 · ROCm 추론 미검증' if installed else 'lightx2v.infer 소스 다운로드 필요'}
