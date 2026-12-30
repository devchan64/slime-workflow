"""추적 프레임 실측과 같은 입력 규격의 완료 기록으로 공용 예상 시간을 갱신한다."""
import json
import threading
import time
from datetime import datetime

from workflow.common.generation_estimates import calculate_generation_estimate
from workflow.common.generation_records import write_record_atomically
from . import contract as c

SCOPE = 'CPU 모델 준비·프레임 추적·PNG 저장 및 ZIP 작성'
INTERVAL = 4
SIZE_FIELDS = ('width', 'height', 'frames')


def samples(job, state):
    durations = []
    for previous in sorted(job.parent.glob('*/' + c.STATE), reverse=True):
        if previous.parent == job or previous.is_symlink() or previous.parent.is_symlink():
            continue
        try:
            record = json.loads(previous.read_text())
            if record['status'] != c.DONE or len(record['objects']) != len(state['objects']):
                continue
            if all(record[key] == state[key] for key in SIZE_FIELDS):
                durations.append(record['finished'] - record['started'])
                if len(durations) >= 10:
                    break
        except (OSError, KeyError, TypeError, ValueError):
            continue
    return durations


class Progress:
    def __init__(self, job, state):
        self.job = job
        self.state = state
        self.history = samples(job, state)
        self.prediction = None
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.heartbeat, daemon=True)
        state.update(started_at=datetime.fromtimestamp(state['started']).astimezone().isoformat())

    def heartbeat(self):
        while not self.stop.wait(INTERVAL):
            self.update()

    def update(self, count=None):
        with self.lock:
            state = self.state
            if count is not None:
                state.update(processed=count)
                self.prediction = (time.time() - state['started']) * state['frames'] / count
            durations = list(self.history)
            basis = '같은 해상도·길이·대상 수의 완료 작업' if durations else '첫 프레임 실측 대기'
            if self.prediction:
                durations.append(self.prediction)
                basis = '현재 프레임 평균과 같은 규격의 완료 작업' if self.history else '현재 프레임 평균'
            estimate = calculate_generation_estimate(state, durations, basis, SCOPE)
            state.update(estimate=estimate)
            write_record_atomically(self.job / c.STATE, state)

    def start(self):
        self.update()
        self.thread.start()

    def finish(self):
        self.stop.set()
        self.thread.join()
        self.update()
