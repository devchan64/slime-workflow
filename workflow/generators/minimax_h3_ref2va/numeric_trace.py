"""Ref2VA가 설치한 연속 SDPA 경로를 유지하며 H3 수치 진단을 적용한다."""
from contextlib import ExitStack, contextmanager

from generators.minimax_h3.numeric_diagnostics import check_boundary_tensor, check_transformer_output
from generators.minimax_h3.numeric_guard import trace_transformer

INPUT_BOUNDARIES = {
    'hidden_states': 'video',
    'audio_hidden_states': 'audio',
    'encoder_hidden_states': 'conditioning',
    'timestep': 'timestep',
}


@contextmanager
def trace_evaluations(torch, model, attempt, record_step, *, inspect_layers):
    """평가 번호는 정상 출력 후에만 진행한다. 오류 시 자동 재시도하지 않는다."""
    completed = 0

    def check_input(module, args, kwargs):
        for key, label in INPUT_BOUNDARIES.items():
            tensor = kwargs.get(key)
            if tensor is not None:
                boundary = f'transformer.forward.input.{label}.evaluation-{completed + 1}'
                check_boundary_tensor(torch, attempt, boundary, tensor)

    def check_output(module, args, kwargs, output):
        nonlocal completed
        check_transformer_output(torch, attempt, completed + 1, args, kwargs, output)
        completed += 1
        record_step(completed)

    with ExitStack() as stack:
        if inspect_layers:
            stack.callback(model.register_forward_pre_hook(check_input, with_kwargs=True).remove)
            stack.enter_context(trace_transformer(torch, model, attempt, lambda: completed + 1, {}))
        stack.callback(model.register_forward_hook(check_output, with_kwargs=True).remove)
        yield
