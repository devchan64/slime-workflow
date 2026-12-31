"""검증한 원곡을 같은 작업의 새 시도로 복사해 MR 분리만 재시도한다."""
from pathlib import Path
import re
import shutil

from generators.music.audio_layout import ATTEMPTS_DIRECTORY, MUSIC_OUTPUT, REQUEST_FILENAME, WAV_FORMAT
from generators.music.contracts import read_music_record
from generators.music.runtime import calculate_music_checksum
from workflow.common.generation_records import write_record_atomically

STEM_CHECKPOINT = 'stem-source.json'
TERMINATION = 'minimax-termination.json'
ADAPTER = 'input-adapter.json'
DURATION_CONTROL = 'duration-control.json'
SUCCESS = 'completed'
ATTEMPT_ID = re.compile('[a-f0-9]{32}')


def save_stem_source(attempt: Path, result: dict):
    """분리 작업이 중단돼도 완료된 합성과 그 해시를 재사용할 수 있게 남긴다."""
    write_record_atomically(attempt.parents[1] / STEM_CHECKPOINT, result)


def restore_stem_source(attempt: Path, request: dict) -> dict | None:
    """체크포인트가 없을 때만 일반 생성한다. 원본이 변경되면 재합성하지 않고 중단한다."""
    job = attempt.parents[1]
    checkpoint = job / STEM_CHECKPOINT
    if not checkpoint.exists():
        return None
    import soundfile as sf

    result = read_music_record(checkpoint)
    source_id = result['attempt']
    if not ATTEMPT_ID.fullmatch(source_id) or source_id == attempt.name:
        raise ValueError('MR 분리 원곡 시도 ID 오류')
    source = job / ATTEMPTS_DIRECTORY / source_id
    if source.is_symlink() or source.resolve().parent != attempt.parent.resolve():
        raise ValueError('MR 분리 원곡 경로 오류')
    if read_music_record(source / REQUEST_FILENAME) != request or result['prompt_sha256'] != request['prompt_sha256']:
        raise ValueError('MR 분리 원곡 요청 불일치')
    if read_music_record(source / TERMINATION).get('pipeline_status') != SUCCESS:
        raise ValueError('원곡 추론이 완료되지 않았습니다.')
    for name in (MUSIC_OUTPUT, TERMINATION, ADAPTER, DURATION_CONTROL):
        path = source / name
        if path.is_symlink():
            raise ValueError('원곡 복구에는 일반 파일만 사용할 수 있습니다.')
        if path.exists():
            shutil.copyfile(path, attempt / name)
    audio = attempt / MUSIC_OUTPUT
    if calculate_music_checksum(audio) != result['output_sha256']:
        raise ValueError('MR 분리 원곡 해시 불일치')
    info = sf.info(audio)
    if info.frames <= 0 or info.channels != 2 or info.samplerate != result['sample_rate']:
        raise ValueError('MR 분리 원곡 형식 오류')
    return dict(result, attempt=attempt.name, restored_from_attempt=source_id,
                duration_seconds=info.frames / info.samplerate, format=WAV_FORMAT, channels=info.channels)
