"""FL2VA 모델 출력의 비유한 텐서가 나타날 때 경계 진단을 기록한다."""
from workflow.common.generation_records import write_record_atomically


class NonfiniteLayer(ValueError):
    """Confirmed transformer numerical failure."""


def check_boundary_tensor(torch, attempt, boundary, tensor):
    """검사 시점의 텐서 통계를 별도 기록하고 비유한 값은 즉시 중단한다."""
    if not torch.is_tensor(tensor):
        raise ValueError(f'{boundary}: 검사할 텐서가 없습니다.')
    nan_count = int(torch.isnan(tensor).sum().item())
    inf_count = int(torch.isinf(tensor).sum().item())
    record = {'boundary': boundary, 'shape': list(tensor.shape), 'stride': list(tensor.stride()),
              'dtype': str(tensor.dtype), 'device': str(tensor.device), 'numel': tensor.numel(),
              'nan_count': nan_count, 'inf_count': inf_count, 'finite': nan_count == 0 and inf_count == 0}
    path = attempt/'numeric-boundaries.json'
    import json
    records = json.loads(path.read_text()) if path.exists() else []
    records.append(record)
    write_record_atomically(path, records)
    print(f'수치 경계 검사 {boundary}: nan={nan_count}, inf={inf_count}', flush=True)
    if nan_count or inf_count:
        raise ValueError(f'{boundary}: 비유한 값 nan={nan_count}, inf={inf_count}')


def _tensors(value, torch, path):
    if torch.is_tensor(value):
        yield path, value
    elif isinstance(value, dict):
        for key, child in value.items():
            yield from _tensors(child, torch, f'{path}.{key}')
    elif isinstance(value, (tuple, list)):
        for index, child in enumerate(value):
            yield from _tensors(child, torch, f'{path}[{index}]')


def check_transformer_output(torch, attempt, step, args, kwargs, output):
    """기존 출력 검사에 실패한 경우에만 입력·출력 통계를 수집한다."""
    output_tensors = list(_tensors(output, torch, 'output'))
    failed = [path for path, tensor in output_tensors if not torch.isfinite(tensor).all().item()]
    if not failed:
        return
    records = []
    for path, tensor in [*_tensors(args, torch, 'input.args'), *_tensors(kwargs, torch, 'input.kwargs'), *output_tensors]:
        entry = {'path':path, 'shape':list(tensor.shape), 'stride':list(tensor.stride()),
                 'dtype':str(tensor.dtype), 'device':str(tensor.device), 'numel':tensor.numel()}
        try:
            entry['nan_count'] = int(torch.isnan(tensor).sum().item())
            entry['inf_count'] = int(torch.isinf(tensor).sum().item())
            entry['finite'] = entry['nan_count'] == 0 and entry['inf_count'] == 0
        except Exception as error:
            entry['inspection_error'] = str(error)
        records.append(entry)
    report = {'boundary':'transformer.forward.output', 'model_evaluation':step,
              'first_nonfinite_outputs':failed,
              'output_slots':{'output[0]':'video_noise_pred','output[1]':'audio_noise_pred'} if isinstance(output, (tuple, list)) and len(output)==2 else {},
              'input_observation':'모델 호출 반환 후 텐서 참조를 검사함; 호출 중 변경됐다면 호출 전 상태를 보장하지 않음',
              'scope':'모델 내부 계층·인코더·스케줄러의 최초 손상 위치는 확인하지 않음',
              'tensors':records}
    try:
        write_record_atomically(attempt/'numeric-diagnostics.json', report)
        print(f'수치 진단: 평가 {step}, 비유한 출력 {failed}; numeric-diagnostics.json', flush=True)
    except Exception as error:
        print(f'수치 진단 기록 실패: {type(error).__name__}: {error}; 비유한 출력 {failed}', flush=True)
    raise NonfiniteLayer(f"생성 모델 출력에 비유한 값: 평가 {step}, {', '.join(failed)}")
