"""Save video before running the optional FL2VA audio decoder."""
from workflow.common.minimax_recovery_contract import AUDIO_FALLBACK
import re
import traceback


def silent_request(request):
    prompt = request['prompt']
    fields = dict(re.findall(r'(?im)^\s*(overall_soundscape|non_diegetic_music)[ \t]*:[ \t]*([^\r\n]*)', prompt.lower()))
    silent = {'n/a', 'none', 'silent', 'silence', '무음'}
    music = fields.get('non_diegetic_music', 'n/a').strip().rstrip('.')
    sound = fields.get('overall_soundscape', '').strip().rstrip('.')
    if music not in silent:
        return False
    if sound:
        return sound in silent
    return bool(re.search(r'스프라이트|\bsprites?\b', request.get('history_tag', '') + ' ' + prompt, re.I))


def detach_audio_decoder(pipe):
    # Diffusers exposes a deep copy through pipe.blocks. Edit this worker's
    # executable sequence only, leaving joint denoising and video decode intact.
    blocks = pipe._blocks.sub_blocks
    if list(blocks)[-2:] != ['decode.video', 'decode.audio']:
        raise RuntimeError('MiniMax H3 디코더 순서가 변경되었습니다.')
    return blocks.pop('decode.audio')


def save_with_optional_audio(attempt, frames, request, save, add_audio):
    hashes = save(attempt, frames, 24)
    if silent_request(request):
        return hashes, 'skipped'
    try:
        add_audio()
    except InterruptedError:
        raise
    except Exception:
        traceback.print_exc()
        print('오디오 처리 실패로 무음 영상을 유지합니다.', flush=True)
        return hashes, AUDIO_FALLBACK
    return hashes, 'included'
