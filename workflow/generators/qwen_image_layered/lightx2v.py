"""LightX2V의 공식 Layered 추론 설정을 독립적으로 준비한다."""
import json
from hashlib import sha256
from .lightx2v_runtime import DEPS, DIRECTORY as RUNTIME
from .assets import ROOT, missing_files
from workflow.common.model_http_download import download_verified_http
from workflow.common.model_prepare_process import inspect_registered_preparation_strict, start_registered_preparation

SERVICE = 'lightx2v-qwen-layered'
PATH = ROOT / '.model' / SERVICE / 'qwen_image_i2i_layered.json'
URL = 'https://raw.githubusercontent.com/ModelTC/LightX2V/3bcb8f9603fc196919443dba0ca863885dc14a92/configs/qwen_image/qwen_image_i2i_layered.json'
DIGEST = '2bb1753095c913f0904dd7ff1f124155a0a1d4faaee471f5dba343dc819c9fe6'
SIZE = 639


def config_ready():
    return (not PATH.is_symlink() and PATH.is_file() and PATH.stat().st_size == SIZE
            and sha256(PATH.read_bytes()).hexdigest() == DIGEST)


def runtime_issue():
    """선택한 작업자 환경에서 공식 CLI의 진입점을 검사한다."""
    import subprocess
    from generators.common.setup_rocm import ROCM_PYTHON_EXECUTABLE
    if not config_ready():
        return '모델 관리에서 LightX2V Layered 설정을 준비하세요.'
    try:
        check = subprocess.run(
            [str(ROCM_PYTHON_EXECUTABLE), '-c',
             'import sys; sys.path[:0]=sys.argv[1:]; import lightx2v.infer', str(RUNTIME), str(DEPS)],
            capture_output=True, timeout=20, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return 'LightX2V 작업자 Python 환경을 확인할 수 없습니다.'
    if check.returncode:
        return 'LightX2V 작업자 로딩 실패 · ' + (check.stderr.decode(errors='replace').strip().splitlines() or ['모델 관리에서 런타임을 준비하세요.'])[-1]
    return ''


def infer(canvas, attempt, request):
    import runpy
    import torch
    import sys
    from PIL import Image
    from .assets import DIRECTORY
    if not config_ready():
        raise ValueError('LightX2V 설정 파일 검증 실패')
    work = attempt / 'runtime-tmp'
    config_path = PATH
    if torch.version.hip:
        config = json.loads(PATH.read_text(encoding='utf-8'))
        config['attn_type'] = 'torch_sdpa'
        config_path = attempt / 'lightx2v-rocm.json'
        config_path.write_text(json.dumps(config, indent=2), encoding='utf-8')
    source = work / 'input.png'
    canvas.save(source)
    sys.path[:0] = [str(RUNTIME), str(DEPS)]
    original = sys.argv
    try:
        sys.argv = ['lightx2v.infer', '--model_cls', 'qwen_image', '--task', 'i2i',
                    '--model_path', str(DIRECTORY), '--config_json', str(config_path),
                    '--prompt', request['prompt'], '--negative_prompt', ' ',
                    '--image_path', str(source), '--save_result_path', str(work / 'layer.png'),
                    '--seed', str(request['seed'])]
        runpy.run_module('lightx2v.infer', run_name='__main__')
    finally:
        sys.argv = original
        sys.path.remove(str(RUNTIME))
        sys.path.remove(str(DEPS))
    layers = []
    for path in sorted(work.glob('layer_*.png')):
        with Image.open(path) as image:
            layers.append(image.copy())
    if len(layers) < request['layers']:
        raise ValueError(f'LightX2V 출력 레이어 부족 · {len(layers)}개')
    return layers


def prepare():
    download_verified_http(URL, PATH, DIGEST, SERVICE + '/config', expected_total_bytes=SIZE)


def manage(command):
    status = inspect_registered_preparation_strict(ROOT, SERVICE)
    ready = config_ready()
    if command == 'prepare' and not ready and status != 'running':
        status = start_registered_preparation(ROOT, SERVICE)['preparation_status']
    config = '설정 SHA-256 확인 완료' if ready else '설정 다운로드 필요'
    weights = '공유 가중치 준비 필요' if missing_files() else '공유 가중치 파일 크기 확인 완료'
    return {'ready': ready, 'generation_ready': False, 'preparation_status': status,
            'message': f'{config} · {weights} · LightX2V ROCm 실행 미검증'}
