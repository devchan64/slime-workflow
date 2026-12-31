"""MiniMax 작업의 GPU 예약 안에서 공용 .venv의 Demucs을 사용한다."""
from generators.music.audio_layout import (
    ATTEMPTS_DIRECTORY,
    MUSIC_OUTPUT,
    REQUEST_FILENAME,
)
from generators.music.service_constants import MINIMAX_MUSIC_SERVICE
import gc
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import sys

from generators.music.contracts import WORKFLOW_ROOT_DIRECTORY, read_music_record, resolve_music_paths
from generators.music.demucs.separation import DEMUCS_PYTHON, MODEL_ROOT, separate_audio, encode_music_mp3
from workflow.common.generation_records import write_record_atomically


def separation_command():
    python = DEMUCS_PYTHON
    if not python.is_file():
        raise FileNotFoundError('MR 분리에 필요한 Demucs 환경(setup --scope demucs-runtime)을 준비하세요.')
    return [str(python), '-u', '-m', 'generators.music.minimax_stems']


def separate_minimax(attempt, recorder):
    import torch
    gc.collect()
    torch.cuda.empty_cache()
    recorder.update_generation_stage('separation')
    env = dict(os.environ, PYTORCH_ALLOC_CONF='expandable_segments:False')
    env.pop('PYTORCH_CUDA_ALLOC_CONF', None)
    # ROCm 컴파일러가 사용자 할당량이 작은 시스템 /tmp를 쓰지 않도록 자식에만 지정한다.
    with TemporaryDirectory(dir=attempt.resolve(), prefix='demucs-') as scratch:
        env.update(TMPDIR=scratch, TMP=scratch, TEMP=scratch)
        subprocess.run([*separation_command(), str(attempt)], cwd=WORKFLOW_ROOT_DIRECTORY, env=env, check=True)
    return read_music_record(attempt/'separation.json')


def run_separator(attempt):
    from generators.music.contracts import validate_music_identifier
    import torch

    jobs, _, _ = resolve_music_paths(MINIMAX_MUSIC_SERVICE)
    validate_music_identifier(attempt.parent.parent.name)
    if (attempt.resolve() != attempt or attempt.parent.name != ATTEMPTS_DIRECTORY
            or attempt.parents[2] != jobs.resolve() or (attempt/MUSIC_OUTPUT).is_symlink()):
        raise ValueError('MiniMax 분리 작업 경로 오류')
    request = read_music_record(attempt/REQUEST_FILENAME)
    if request.get('service') != MINIMAX_MUSIC_SERVICE or request.get('separate_mr') is not True:
        raise ValueError('MR 분리 요청을 확인하세요.')

    class StageLog:
        def update_generation_stage(self, stage):
            print('MiniMax:', stage, flush=True)

    separation = separate_audio(MODEL_ROOT, attempt, StageLog())
    separation['torch_peak_allocated_mib'] = torch.cuda.max_memory_allocated()/2**20
    separation['torch_peak_reserved_mib'] = torch.cuda.max_memory_reserved()/2**20
    write_record_atomically(attempt/'separation.json', {
        'separation': separation, 'mp3_outputs': encode_music_mp3(attempt),
    })


if __name__ == '__main__':
    run_separator(Path(sys.argv[1]))
