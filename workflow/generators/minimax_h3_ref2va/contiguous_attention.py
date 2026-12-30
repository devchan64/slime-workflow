"""Ref2VA attention: 연속 Q/K/V 경로만 허용하고 지원 불가 시 중단한다."""
from generators.minimax_h3.runtime_contract import GPU_DEVICE
from .attention_backend import BACKEND_FIELD, CK_INT8, SDPA, backend_name, load_int8_attention
import json
from pathlib import Path


def is_supported_self_attention_shape(shape):
    """가변 길이 입력을 제한된 토큰 범위에서 처리한다. 실제 GPU 메모리는 별도 검사한다."""
    return len(shape) == 4 and shape[0] == 1 and (1 <= shape[1] <= 131072) and shape[2:] == (56, 128)


def install_contiguous_attention(attempt, torch, backend=SDPA):
    backend_name({BACKEND_FIELD: backend})
    kernel = load_int8_attention(torch) if backend == CK_INT8 else None
    from diffusers.models.transformers import transformer_minimax_h3 as h3
    from diffusers.models.attention_dispatch import _AttentionBackendRegistry, AttentionBackendName

    path = Path(attempt) / 'contiguous-attention.jsonl'
    recorded_shapes = set()

    def emit(row):
        with path.open('a', encoding='utf8') as stream:
            stream.write(json.dumps(row, ensure_ascii=False, default=str) + '\n')

    def stop(reason, query, **details):
        emit({'event': 'stopped', 'reason': reason, 'shape': list(query.shape),
              'dtype': str(query.dtype), 'device': str(query.device), **details})
        raise RuntimeError('연속 배치 어텐션을 사용할 수 없어 작업을 중단합니다: ' + reason)

    def optimized(query, key, value, *args, **kwargs):
        active, _ = _AttentionBackendRegistry.get_active_backend()
        shape = tuple(query.shape)
        if (args or kwargs.get('backend') is not None or active != AttentionBackendName.NATIVE
                or kwargs.get('attn_mask') is not None or kwargs.get('dropout_p', 0.0) != 0.0
                or kwargs.get('is_causal', False) is not False or kwargs.get('parallel_config') is not None
                or query.device.type != GPU_DEVICE or query.dtype != torch.bfloat16
                or not is_supported_self_attention_shape(shape)
                or key.shape != query.shape or value.shape != query.shape
                or key.dtype != query.dtype or value.dtype != query.dtype
                or key.device != query.device or value.device != query.device):
            stop('지원하지 않는 어텐션 조건', query, active_backend=str(active),
                 key_shape=list(key.shape), value_shape=list(value.shape),
                 mask_present=kwargs.get('attn_mask') is not None)
        free, total = torch.cuda.mem_get_info(query.device)
        size = query.numel() * query.element_size()
        heads = select_heads(size, free, backend)
        if not heads:
            stop('GPU 여유 메모리 부족', query, free_bytes=free, copy_bytes=3 * size)
        record = (shape, heads)
        if record not in recorded_shapes:
            emit({BACKEND_FIELD: backend, 'event': 'contiguous_attention', 'shape': list(shape), 'dtype': str(query.dtype),
                  'free_bytes_before': free, 'total_bytes': total, 'heads_per_chunk': heads,
                  'copy_bytes': 3 * size * heads // 56})
            recorded_shapes.add(record)
        out = run_heads(torch, query, key, value, heads, kwargs.get('scale'), kernel)
        return out

    h3.dispatch_attention_fn = optimized
    return path


def select_heads(size, free, backend=SDPA):
    # INT8 Q/K/V는 BF16 원본 1.5개분이다. 패딩과 스케일을 포함해 2개분을 더 잡는다.
    buffers = 6 if backend == CK_INT8 else 4
    budget = free - 5 * 1024**3
    if budget >= buffers * size:
        return 56
    for heads in (14, 8, 4):
        # Final output plus one group's Q/K/V and temporary output.
        if budget >= size + buffers * size * heads // 56:
            return heads
    return 0


def run_heads(torch, query, key, value, heads, scale, kernel=None):
    if heads < 56:
        output = torch.empty_like(query, memory_format=torch.contiguous_format)
    for start in range(0, 56, heads):
        group = slice(start, start + heads)
        q, k, v = (
            (t if heads == 56 else t[:, :, group, :]).permute(0, 2, 1, 3).contiguous()
            for t in (query, key, value)
        )
        if not all(t.is_contiguous() for t in (q, k, v)):
            raise RuntimeError('Q/K/V 연속 배치 확인 실패')
        if kernel is None:
            result = torch.nn.functional.scaled_dot_product_attention(
                q, k, v, attn_mask=None, dropout_p=0.0, is_causal=False,
                scale=scale, enable_gqa=False)
        else:
            result = kernel(q, k, v, scale=scale)
        result = result.permute(0, 2, 1, 3)
        if heads == 56:
            return result
        output[:, :, group, :].copy_(result)
        del q, k, v, result
    return output
