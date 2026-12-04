"""텍스트 인코딩 뒤 파이프라인 구성 요소를 해제하고 메모리 변화를 측정한다."""
import gc
import time


def release_text_encoder(pipe, encoder_reference, cuda):
    before, total = cuda.mem_get_info()
    started = time.monotonic()
    pipe.unload_components('text_encoder')
    gc.collect()
    cuda.empty_cache()
    cuda.synchronize()
    after, _ = cuda.mem_get_info()
    retained = encoder_reference() is not None
    print(f'REF2VA_TEXT_ENCODER_RELEASE before_free_bytes={before} after_free_bytes={after} total_bytes={total} retained={retained} seconds={time.monotonic()-started:.2f}', flush=True)
    if retained:
        raise RuntimeError('텍스트 인코더 참조가 남아 메모리 해제 여부를 확인할 수 없습니다.')
    return before, after
