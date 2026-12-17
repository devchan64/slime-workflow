"""Qwen-Image-Layered Diffusers의 DiT 호출별 ROCm 이벤트와 구간별 경과 시간."""
import hashlib
import json
import math
import os
import platform
from pathlib import Path
from statistics import median
from time import perf_counter

from workflow.common.generation_records import write_record_atomically
from .assets import REVISION


class DitProfile:
    def __init__(self, attempt, request):
        self.path = attempt/'dit-profile.json'
        self.started = perf_counter()
        self.marks = {}
        self.rows = []
        self.calls = []
        self.error = None
        self.torch = None
        self.settings = dict(model_revision=REVISION, resolution=640, cfg=4, dtype='bfloat16',
                             layers=request['layers'], steps=request['steps'], seed=request['seed'],
                             merge_edges=request.get('merge_edges',True),
                             clean_background=request.get('clean_background',False),
                             input_hashes=[s.get('sha256') for s in request.get('reference_snapshots',[])],
                             prompt_sha256=hashlib.sha256(request['prompt'].encode()).hexdigest())

    def mark(self, name):
        self.marks[name] = perf_counter()

    def attach(self, torch, pipeline, diagnostics):
        self.torch = torch
        try:
            driver = Path('/sys/module/amdgpu/version')
            self.settings.update(gpu=torch.cuda.get_device_name(), torch=str(torch.__version__),
                                 hip=torch.version.hip, kernel=platform.release(),
                                 driver=driver.read_text().strip() if driver.is_file() else None,
                                 transformer=type(pipeline.transformer).__name__,
                                 scheduler=type(pipeline.scheduler).__name__,
                                 text_diagnostics=diagnostics,
                                 allocator=os.getenv('PYTORCH_ALLOC_CONF') or os.getenv('PYTORCH_CUDA_ALLOC_CONF'))
        except Exception as exc:
            self.error = str(exc)

    def begin(self, hidden):
        if self.error:
            return
        try:
            if not self.calls:
                if not self.rows:
                    self.mark("denoise")
                self.step_start = perf_counter()
            self.settings.setdefault('hidden_shape', list(hidden.shape))
            begin = self.torch.cuda.Event(enable_timing=True)
            end = self.torch.cuda.Event(enable_timing=True)
            self.calls.append((begin,end))
            begin.record()
        except Exception as exc:
            self.error = str(exc)

    def end(self):
        if not self.error:
            try:
                self.calls[-1][1].record()
            except Exception as exc:
                self.error = str(exc)

    def step(self, number):
        if self.error:
            return
        if len(self.calls)!=2 or number!=len(self.rows)+1:
            self.error = f'unexpected CFG calls at step {number}: {len(self.calls)}'
            return
        # 기존 출력·잠재값 검사에서 동기화된 이벤트만 읽는다.
        try:
            elapsed = (perf_counter()-self.step_start)*1000
            cond, uncond = [start.elapsed_time(end) for start,end in self.calls]
            if not all(math.isfinite(ms) and ms>0 for ms in (cond,uncond)):
                raise ValueError('DiT GPU 시간 오류')
            self.rows.append(dict(step=number,cond_ms=cond,uncond_ms=uncond,
                                  dit_ms=cond+uncond,forward_to_callback_ms=elapsed))
            self.calls.clear()
        except Exception as exc:
            self.error = str(exc)

    def save(self, success):
        try:
            self.mark('finish')
            points = [('prepare',self.started),*self.marks.items()]
            durations = {name:(end-start)*1000 for (name,start),(_,end) in zip(points,points[1:])}
            complete = success and not self.error and not self.calls and len(self.rows)==self.settings['steps']
            report = dict(complete=complete, error=self.error, settings=self.settings,
                          phase_ms=durations, steps=self.rows)
            if complete:
                times = [row['dit_ms'] for row in self.rows]
                total = (self.marks['finish']-self.started)*1000
                report['summary'] = dict(total_ms=total,dit_ms=sum(times),first_step_dit_ms=times[0],
                                         later_median_dit_ms=median(times[1:]) if len(times)>1 else None,
                                         dit_percent=100*sum(times)/total)
            write_record_atomically(self.path,report)
            print('DiT profile', self.path.name, report.get('summary') or self.error or 'incomplete', flush=True)
        except Exception as exc:
            print('DiT 측정 기록 실패', exc, flush=True)


if __name__ == '__main__':
    from .assets import JOBS
    for path in sorted(JOBS.glob('*/attempts/*/dit-profile.json')):
        report = json.loads(path.read_text())
        job = path.parents[2].name
        if not report.get('complete'):
            print(job, path.parent.name, '미완료', report.get('error'))
            continue
        data = report['summary']
        print(job, path.parent.name, f"{report['settings']['layers']}레이어",
              f"생성 {data['total_ms']/1000:.2f}초 · 로딩 {report['phase_ms']['load']/1000:.2f}초 · "
              f"DiT {data['dit_ms']/1000:.2f}초 ({data['dit_percent']:.1f}%) · "
              f"첫 스텝 {data['first_step_dit_ms']:.1f}ms · 이후 중앙값 {data['later_median_dit_ms']:.1f}ms")
