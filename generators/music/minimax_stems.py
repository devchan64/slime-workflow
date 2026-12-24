"""MiniMax 작업의 GPU 예약 안에서 기존 Demucs 전용 환경을 사용한다."""
import gc
import os
from pathlib import Path
import subprocess
import sys

from generators.music.contracts import WORKFLOW_ROOT_DIRECTORY, read_music_record, resolve_music_paths
from workflow.common.generation_records import write_record_atomically


def separation_command():
    _, _, python = resolve_music_paths('music-heartmula')
    if not python.is_file():
        raise FileNotFoundError('MR 분리에 필요한 HeartMuLa 전용 환경을 준비하세요.')
    return [str(python), '-u', '-m', 'generators.music.minimax_stems']


def separate_minimax(attempt, recorder):
    import torch
    gc.collect()
    torch.cuda.empty_cache()
    recorder.update_generation_stage('separation')
    env = dict(os.environ, PYTORCH_ALLOC_CONF='expandable_segments:False')
    env.pop('PYTORCH_CUDA_ALLOC_CONF', None)
    subprocess.run([*separation_command(), str(attempt)], cwd=WORKFLOW_ROOT_DIRECTORY, env=env, check=True)
    return read_music_record(attempt/'separation.json')


def run_separator(attempt):
    from generators.music.heartmula.separation import separate_heartmula_audio, encode_music_mp3
    from generators.music.contracts import validate_music_identifier
    import torch

    jobs, _, _ = resolve_music_paths('music-minimax')
    validate_music_identifier(attempt.parent.parent.name)
    if (attempt.resolve() != attempt or attempt.parent.name != 'attempts'
            or attempt.parents[2] != jobs.resolve() or (attempt/'music.wav').is_symlink()):
        raise ValueError('MiniMax 분리 작업 경로 오류')
    request = read_music_record(attempt/'request.json')
    if request.get('service') != 'music-minimax' or request.get('separate_mr') is not True:
        raise ValueError('MR 분리 요청을 확인하세요.')

    class StageLog:
        def update_generation_stage(self, stage):
            print('MiniMax:', stage, flush=True)

    _, model_root, _ = resolve_music_paths('music-heartmula')
    separation = separate_heartmula_audio(model_root, attempt, StageLog())
    separation['torch_peak_allocated_mib'] = torch.cuda.max_memory_allocated()/2**20
    separation['torch_peak_reserved_mib'] = torch.cuda.max_memory_reserved()/2**20
    write_record_atomically(attempt/'separation.json', {
        'separation': separation, 'mp3_outputs': encode_music_mp3(attempt),
    })


if __name__ == '__main__':
    run_separator(Path(sys.argv[1]))
