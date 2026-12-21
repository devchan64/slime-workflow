"""Opt-in diagnostics for a Ref2VA replay in an isolated worker."""
import json
import traceback
from collections.abc import Mapping
from pathlib import Path

TAG = 'Ref2VA 유한값 진단'


def install(attempt, torch, encoder, vae, model):
    from torch.utils._python_dispatch import TorchDispatchMode

    log = Path(attempt) / 'finite-trace.jsonl'
    state = {'module': '', 'calls': 0}

    def write(**record):
        with log.open('a', encoding='utf8') as stream:
            print(json.dumps({**state, **record}, ensure_ascii=False), file=stream)

    def check(label, x, record=False):
        if isinstance(x, (tuple, list, Mapping)):
            for k, v in (x.items() if isinstance(x, Mapping) else enumerate(x)):
                check(f'{label}.{k}', v, record)
        elif torch.is_tensor(x) and x.is_floating_point() and x.numel():
            if x.dtype.itemsize == 1:
                return  # FP8 storage, checked after conversion
            lo, hi = torch.aminmax(x.detach())
            if not torch.isfinite(torch.stack((lo, hi))).all().item():
                write(event='nonfinite', boundary=label, shape=list(x.shape),
                      stride=list(x.stride()), dtype=str(x.dtype), low=str(lo.item()),
                      high=str(hi.item()), stack=traceback.format_stack(limit=12))
                raise ValueError(f'Ref2VA 비유한 값 {state["module"]} {label}')
            if record:
                write(event='finite', boundary=label, shape=list(x.shape),
                      dtype=str(x.dtype), stride=list(x.stride()))

    class Trace(TorchDispatchMode):
        def __torch_dispatch__(self, func, types, args=(), kwargs=None):
            name = func._schema.name.split('::')[-1]
            trace = 'attention' in name or name in {
                'mm', 'addmm', 'bmm', 'linear', 'native_layer_norm', 'rms_norm',
                '_softmax', 'silu', 'gelu', 'rsqrt', 'mul', 'add', 'div', 'convolution'}
            if trace:
                state['calls'] += 1
                check(name + '.input', args)
            result = func(*args, **(kwargs or {}))
            if trace:
                check(name + '.output', result[0] if 'attention' in name and isinstance(result,tuple)
                      else result, 'attention' in name)
            return result

    def trace_model(root, label):
        from functools import wraps
        orig = root.forward
        @wraps(orig)
        def forward(*args, **kwargs):
            state['module'] = label
            check(label + '.input', (args, kwargs), True)
            with Trace():
                output = orig(*args, **kwargs)
            check(label + '.output', output, True)
            return output
        root.forward = forward
        for path, module in root.named_modules():
            if path:
                def enter(_m, _a, name=label + '.' + path):
                    state['module'] = name
                module.register_forward_pre_hook(enter)

    trace_model(model, 'transformer')
    for name, module in encoder.named_modules():
        if not name or name.split('.')[-1].isdecimal():
            def encoded(_m, _a, output, path='encoder.' + name):
                check(path, output, True)
            module.register_forward_hook(encoded)
    for name, module in vae.named_modules():
        if isinstance(module, (torch.nn.Conv3d, torch.nn.Conv2d)):
            def conv(_m, args, output, path='vae.' + name):
                check(path + '.input', args)
                check(path + '.output', output)
            module.register_forward_hook(conv)
    original = vae._encode_clip
    def clip(x):
        check('clip.input', x, True)
        result = original(x)
        check('clip.output', result, True)
        return result
    vae._encode_clip = clip
    from functools import wraps
    # Preserve the model signature used by Diffusers when filtering arguments.
    root_forward = model.forward
    sdpa = torch.nn.functional.scaled_dot_product_attention
    def attention(query, key, value, *args, **kwargs):
        q, k, v = query, key, value
        check('sdpa.qkv', (q,k,v), True)
        try:
            result = sdpa(q, k, v, *args, **kwargs)
            check('sdpa.output', result, True)
        except ValueError:
            torch.save((q, k, v, args, kwargs), Path(attempt) / 'failed-sdpa.pt')
            raise
        return result
    @wraps(root_forward)
    def monitored(*args, **kwargs):
        torch.nn.functional.scaled_dot_product_attention = attention
        try:
            return root_forward(*args, **kwargs)
        finally:
            torch.nn.functional.scaled_dot_product_attention = sdpa
    model.forward = monitored
    write(event='installed')
