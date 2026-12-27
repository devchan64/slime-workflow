"""MiniMax 전용 워커에서 MIOpen의 1차원 합성곱 탐색 실패만 복구한다."""
from contextlib import contextmanager
from functools import wraps
import logging

MIOPEN_UNKNOWN_ERROR = 'miopenStatusUnknownError'
ROCM_DEVICE_TYPE = 'cuda'
WINDOW_ELEMENT_LIMIT = 2 ** 20
ZERO_PADDING = 'zeros'
LOG = logging.getLogger(__name__)


def grouped_convolution(layer, signal):
    """같은 장치에서 커널을 행렬 곱으로 적용한다. 긴 곡의 임시 윈도 크기는 구간별로 제한한다."""
    import torch
    padding = layer.padding[0]
    if padding:
        signal = torch.nn.functional.pad(signal, (padding, padding))
    dilation = layer.dilation[0]
    width = dilation * (layer.kernel_size[0] - 1) + 1
    windows = signal.unfold(-1, width, layer.stride[0])[..., ::dilation]
    batch, channels, length, kernel = windows.shape
    groups = layer.groups
    filters = layer.weight.reshape(groups, layer.out_channels // groups, -1)
    output = signal.new_empty((batch, layer.out_channels, length))
    chunk = max(1, WINDOW_ELEMENT_LIMIT // (batch * channels * kernel))
    for start in range(0, length, chunk):
        stop = min(start + chunk, length)
        # 각 출력 위치의 입력 채널과 커널 축을 필터와 같은 순서로 펼친다.
        block = windows[:, :, start:stop, :].transpose(2, 3)
        columns = block.reshape(batch, groups, -1, stop - start)
        output[:, :, start:stop] = torch.matmul(filters, columns).reshape(batch, layer.out_channels, -1)
    if layer.bias is not None:
        output.add_(layer.bias.view(1, -1, 1))
    return output


@contextmanager
def recover_minimax_convolutions(torch):
    """단일 추론 워커에서만 적용하고 예외가 발생해도 원래 forward를 복구한다."""
    if not isinstance(getattr(torch.version, 'hip', None), str):
        yield
        return
    conv = torch.nn.Conv1d
    original = conv.forward

    @wraps(original)
    def forward(layer, input):
        try:
            return original(layer, input)
        except RuntimeError as error:
            if (str(error).strip() != MIOPEN_UNKNOWN_ERROR or input.device.type != ROCM_DEVICE_TYPE
                    or input.ndim != 3 or isinstance(layer.padding, str)
                    or layer.padding_mode != ZERO_PADDING or input.dtype != layer.weight.dtype
                    or torch.is_grad_enabled()):
                raise
            LOG.warning('MiniMax MIOpen 합성곱 실패. 동일 GPU에서 행렬 곱으로 복구합니다. shape=%s', tuple(input.shape))
            return grouped_convolution(layer, input)

    conv.forward = forward
    try:
        yield
    finally:
        conv.forward = original
