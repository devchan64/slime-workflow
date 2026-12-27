"""Process-local probes for the single-document, unmasked FL2VA transformer."""
from workflow.common.minimax_recovery_contract import (
    BF16_PRECISION,
    FP32_PRECISION,
    LAYER_REPORT,
)
from contextlib import ExitStack, contextmanager
from functools import partial

from generators.minimax_h3.numeric_diagnostics import NonfiniteLayer, _tensors
from workflow.common.generation_records import write_record_atomically


def describe_tensor(torch, tensor):
    return dict(shape=list(tensor.shape), stride=list(tensor.stride()), dtype=str(tensor.dtype),
                device=str(tensor.device), nan=int(torch.isnan(tensor).sum().item()),
                inf=int(torch.isinf(tensor).sum().item()))


def math_attention(torch, inputs, dtype):
    # Diffusers uses B,S,H,D. Tile queries and heads only; each query sees every key.
    query, key, value = (tensor.transpose(1, 2) for tensor in inputs)
    result = torch.empty_like(query, dtype=dtype)
    with torch.nn.attention.sdpa_kernel(torch.nn.attention.SDPBackend.MATH):
        for head in range(0, query.size(1), 4):
            heads = slice(head, head + 4)
            k, v = key[:, heads].to(dtype), value[:, heads].to(dtype)
            for start in range(0, query.size(2), 512):
                rows = slice(start, start + 512)
                result[:, heads, rows] = torch.nn.functional.scaled_dot_product_attention(
                    query[:, heads, rows].to(dtype), k, v)
    return result.transpose(1, 2)


def supports_math(inputs, options):
    return (all(x.ndim == 4 and x.shape == inputs[0].shape for x in inputs)
            and options.get('attn_mask') is None and not options.get('is_causal')
            and not options.get('dropout_p') and options.get('parallel_config') is None
            and options.get('scale') is None and not options.get('enable_gqa')
            and not options.get('return_lse'))


class LayerProbe:
    def __init__(self, torch, attempt, evaluation, retry):
        self.torch, self.attempt, self.evaluation = torch, attempt, evaluation
        self.retry = retry
        self.layer = 'transformer'
        self.parents = []

    def record(self, boundary, tensors, **details):
        report = dict(boundary=boundary, model_evaluation=self.evaluation(), layer=self.layer,
                      tensors={name: describe_tensor(self.torch, value) for name, value in tensors},
                      **details)
        write_record_atomically(self.attempt/LAYER_REPORT, report)
    def fail(self, boundary, tensors, **details):
        self.record(boundary, tensors, **details)
        raise NonfiniteLayer(f"생성 모델 비유한 값 · 평가 {self.evaluation()} · {self.layer} · {boundary}")

    def inspect(self, boundary, value):
        for name, tensor in _tensors(value, self.torch, boundary):
            if tensor.is_floating_point() and not self.torch.isfinite(tensor).all().item():
                self.fail(name, [(name, tensor)])

    def enter(self, name, module, args, kwargs):
        self.parents.append(self.layer)
        self.layer = name
        self.inspect('input', (args, kwargs))

    def leave(self, name, module, args, output):
        self.layer = name
        self.inspect('output', output)
        self.layer = self.parents.pop()

    def attention(self, dispatch, query, key, value, **options):
        torch = self.torch
        inputs = (query, key, value)
        self.inspect('qkv', inputs)
        eligible = supports_math(inputs, options)
        target = self.retry.get('math_layer')
        if target == self.layer and eligible:
            dtype = torch.float32 if self.retry['precision'] == FP32_PRECISION else query.dtype
            output = math_attention(torch, inputs, dtype).to(query.dtype)
            self.inspect('math.output', output)
            return output
        output = dispatch(*inputs, **options)
        if torch.isfinite(output).all().item():
            return output
        details = dict(backend=str(options.get('backend') or 'default'),
                       masked=options.get('attn_mask') is not None)
        tensors = list(zip(('query', 'key', 'value', 'dispatch'), (*inputs, output)))
        if eligible and not self.retry:
            # Preserve the observed failure even if the diagnostic itself hits OOM.
            self.record('sdpa.output', tensors, **details)
            # Keep the failing inputs locally, never in job status or exported output.
            torch.save(dict(query=query, key=key, value=value, mask=None), self.attempt/'failed-qkv.pt')
            comparisons = {}
            for label, dtype in [(BF16_PRECISION, torch.bfloat16), (FP32_PRECISION, torch.float32)]:
                candidate = math_attention(torch, inputs, dtype)
                comparisons[label] = describe_tensor(torch, candidate)
                if label == BF16_PRECISION:
                    baseline = candidate
                elif not (comparisons[BF16_PRECISION]['nan'] or comparisons[BF16_PRECISION]['inf']
                          or comparisons[label]['nan'] or comparisons[label]['inf']):
                    # Reduce in tiles to avoid a full-size FP32 difference allocation.
                    details['max_abs_difference'] = max(
                        (a.float() - b).abs().amax().item()
                        for a, b in zip(baseline.split(512, dim=1), candidate.split(512, dim=1)))

                if torch.isfinite(candidate.to(query.dtype)).all().item() and 'precision' not in details:
                    details.update(precision=label, math_layer=self.layer)
                del candidate
            details['math'] = comparisons
        self.fail('sdpa.output', tensors, **details)


@contextmanager
def trace_transformer(torch, model, attempt, evaluation, retry):
    from diffusers.models.transformers import transformer_minimax_h3 as h3
    probe = LayerProbe(torch, attempt, evaluation, retry)
    with ExitStack() as stack:
        for name, module in model.named_modules():
            if not name:
                continue
            if ('.' not in name or name.endswith(('.attn', '.ff')) or
                    (name.rsplit('.', 1)[-1].isdigit() and 'blocks.' in name) or
                    (retry and not any(module.children()))):
                stack.callback(module.register_forward_pre_hook(
                    partial(probe.enter, name), with_kwargs=True).remove)
                stack.callback(module.register_forward_hook(partial(probe.leave, name)).remove)
        # Only the H3 module in this single-job worker sees the wrapper.
        original = h3.dispatch_attention_fn
        stack.callback(setattr, h3, 'dispatch_attention_fn', original)
        h3.dispatch_attention_fn = partial(probe.attention, original)
        yield
