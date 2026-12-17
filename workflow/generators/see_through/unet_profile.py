"""선택한 작업에서만 UNet 호출과 ROCm 센서 값을 기록한다."""
from contextlib import contextmanager
from pathlib import Path
from statistics import median
from time import perf_counter

from workflow.common.generation_records import write_record_atomically


def sensor_path():
    # 여러 GPU가 보이면 다른 장치의 값을 잘못 연결하지 않는다.
    paths = [p for p in Path('/sys/class/drm').glob('card[0-9]*/device/hwmon/hwmon*')
             if read(p/'name') == 'amdgpu' and read(p/'freq1_label') == 'sclk']
    return paths[0] if len(paths) == 1 else None


def read(path):
    try:
        return path.read_text().strip()
    except OSError:
        return None


def sample(path):
    if path is None:
        return {}
    result = {}
    for key, file, scale in [('clock_mhz', 'freq1_input', 1e6), ('power_w', 'power1_average', 1e6),
                             ('temp_c', 'temp1_input', 1e3), ('busy_pct', '../../gpu_busy_percent', 1)]:
        value = read(path/file)
        if value and value.lstrip('-').isdigit():
            result[key] = int(value)/scale
    return result


class UnetProfile:
    def __init__(self, attempt, request):
        self.start = perf_counter()
        self.path = attempt/'unet-profile.json'
        self.sensor = sensor_path()
        self.steps = request['steps']//2
        self.settings = dict(seed=request['seed'], steps=request['steps'], resolution=request['resolution'],
                             inputs=[r['sha256'] for r in request.get('reference_snapshots', [])],
                             sensor=str(self.sensor) if self.sensor else None)
        self.phases = {}
        self.calls = []
        self.error = None

    def mark(self, name):
        self.phases[name] = round(perf_counter()-self.start, 4)

    @contextmanager
    def trace(self, pipe, torch, stage):
        # 기존 유한성 검사보다 먼저 종료 이벤트를 기록한다.
        pending = None

        def begin(module, args):
            nonlocal pending
            if self.error:
                return
            try:
                step = pipe._slime_progress['count']
                part = 'depth' if stage == 'depth' else ('body' if step < self.steps else 'head')
                row = dict(part=part, step=step+1, **sample(self.sensor))
                start, end = (torch.cuda.Event(enable_timing=True) for _ in range(2))
                start.record()
                pending = row, start, end
            except Exception as exc:
                self.error = str(exc)

        def finish(module, args, output):
            nonlocal pending
            if pending is None:
                return
            try:
                pending[2].record()
                self.calls.append(pending)
            except Exception as exc:
                self.error = str(exc)
            pending = None

        pre = pipe.unet.register_forward_pre_hook(begin)
        try:
            post = pipe.unet.register_forward_hook(finish, prepend=True)
            try:
                yield
            finally:
                post.remove()
        finally:
            pre.remove()

    def save(self, success):
        self.mark('end')
        rows, summary = [], {}
        try:
            if self.calls:
                self.calls[-1][2].synchronize()
            for row, start, end in self.calls:
                rows.append(dict(row, gpu_ms=round(start.elapsed_time(end), 3)))
            for part in ('body', 'head', 'depth'):
                group = [r for r in rows if r['part'] == part]
                if group:
                    times = [r['gpu_ms'] for r in group]
                    clocks = [r['clock_mhz'] for r in group if 'clock_mhz' in r]
                    summary[part] = dict(calls=len(group), total_ms=round(sum(times), 3),
                                         median_ms=median(times), median_mhz=median(clocks) if clocks else None)
        except Exception as exc:
            self.error = str(exc)
        write_record_atomically(self.path, dict(success=success, error=self.error, settings=self.settings,
                                               elapsed_s=self.phases, summary=summary, calls=rows))
