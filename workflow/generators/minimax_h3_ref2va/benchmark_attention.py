"""공용 GPU 대기열에서 r14 관측 크기의 합성 BF16 자기 어텐션을 비교한다."""
import argparse
from datetime import datetime
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
import uuid
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from workflow.generators.minimax_h3_ref2va.attention_backend import CK_INT8, CK_VERSION, SDPA, load_int8_attention
from workflow.generators.minimax_h3_ref2va.contiguous_attention import run_heads, select_heads
from generators.minimax_h3.runtime_contract import GPU_DEVICE
from workflow.common.generation_records import write_record_atomically

SERVICE = "minimax-h3-experiment"
BASE = ROOT / ".tmp/test" / SERVICE
JOB_ARG = "--job-dir"
LOG = "worker.log"
REPORT = "benchmark.json"
# r14 contiguous-attention.jsonl의 첫 관측값. 실제 측정은 공용 대기열의 독립 실행이다.
TRACE_FREE_BYTES = {3520: 9930604544, 63134: 9922215936}
HEADS = 56
REPEATS = 6
SEED = 128432
ALLOCATOR = "PYTORCH_ALLOC_CONF"


def submit():
    from generators.common.setup_rocm import ROCM_PYTHON_EXECUTABLE
    from workflow.common.gpu_job_queue import launch_gpu_process
    stamp = datetime.now(ZoneInfo("Asia/Seoul")).strftime("%Y-%m-%d_%H-%M-%S-")
    job = BASE / (stamp + uuid.uuid4().hex[:8])
    job.mkdir(parents=True)
    command = [str(ROCM_PYTHON_EXECUTABLE), str(Path(__file__).resolve()), JOB_ARG, str(job)]
    with (job / LOG).open("ab", buffering=0) as log:
        launch_gpu_process(command, job, SERVICE, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    print(job)


def measure(torch, inputs, kernel, heads):
    # 입력을 제외한 추가 할당량과 Q/K/V 재배치를 포함한 GPU 시간만 측정한다.
    gpu = torch.cuda
    start, end = (gpu.Event(enable_timing=True) for _ in range(2))
    gpu.synchronize()
    gpu.reset_peak_memory_stats()
    base = gpu.memory_allocated()
    start.record()
    output = run_heads(torch, *inputs, heads, None, kernel)
    end.record()
    gpu.synchronize()
    if output.shape != inputs[0].shape or output.dtype != inputs[0].dtype:
        raise RuntimeError("어텐션 출력 규격 불일치")
    return output, start.elapsed_time(end), (gpu.max_memory_allocated() - base) / 2**20


def compare(torch, length, kitchen, heads):
    torch.manual_seed(SEED)  # 분할 크기가 달라도 같은 입력으로 비교한다.
    shape = (1, length, HEADS, 128)
    inputs = [torch.randn(shape, device=GPU_DEVICE, dtype=torch.bfloat16) for _ in range(3)]
    kernels = {SDPA: None, CK_INT8: kitchen}
    times = {name: [] for name in kernels}
    peaks = {name: [] for name in kernels}
    for kernel in kernels.values():
        measure(torch, inputs, kernel, heads)
    for trial in range(REPEATS):
        for name in (list(kernels) if trial % 2 == 0 else list(reversed(kernels))):
            output, ms, mib = measure(torch, inputs, kernels[name], heads)
            times[name].append(ms)
            peaks[name].append(mib)
            print(length, name, ms, mib, flush=True)
            if trial == REPEATS - 1:
                if name == SDPA:
                    reference = output
                else:
                    candidate = output
            del output
    # 전체 FP32 사본 없이 마지막 쌍의 모든 원소를 비교한다.
    squared = energy = absolute = largest = 0.0
    for x, y in zip(reference.split(1024, dim=1), candidate.split(1024, dim=1)):
        delta = (x.float() - y.float()).abs()
        if not torch.isfinite(delta).all().item():
            raise RuntimeError("어텐션 출력에서 NaN 또는 무한대 검출")
        squared += delta.square().sum().item()
        energy += x.float().square().sum().item()
        absolute += delta.sum().item()
        largest = max(largest, delta.max().item())
    return dict(shape=shape, heads_per_chunk=heads, times_ms=times, peak_extra_mib={k:max(v) for k,v in peaks.items()},
                median_ms={k:median(v) for k,v in times.items()}, speedup=median(times[SDPA])/median(times[CK_INT8]),
                relative_l2=(squared/energy)**0.5, max_abs=largest, mean_abs=absolute/reference.numel(), finite=True)


def run(job):
    os.environ[ALLOCATOR] = "expandable_segments:False"
    import torch
    kernel = load_int8_attention(torch)
    report = dict(gpu=torch.cuda.get_device_name(), torch=str(torch.__version__), hip=torch.version.hip,
                  kitchen=CK_VERSION, seed=SEED, synthetic=True, warmups=1, repeats=REPEATS, results=[])
    with torch.inference_mode():
        for length, free in TRACE_FREE_BYTES.items():
            size = length * HEADS * 128 * torch.bfloat16.itemsize
            selected = {name: select_heads(size, free, name) for name in (SDPA, CK_INT8)}
            for heads in dict.fromkeys([HEADS, *selected.values()]):
                result = compare(torch, length, kernel, heads)
                result.update(trace_free_bytes=free, selected_heads=selected)
                report["results"].append(result)
                write_record_atomically(job / REPORT, report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(JOB_ARG, type=Path)
    directory = parser.parse_args().job_dir
    if directory is None:
        submit()
    else:
        run(directory)
