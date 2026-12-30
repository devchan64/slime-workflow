"""공용 잠금을 인계받아 제작자 환경의 CPU 추론과 포즈 출력을 수행한다."""
import json
import sys
import threading
import time
import traceback
import zipfile
from datetime import datetime

from workflow.common import cpu_job_files as files
from workflow.common.animationgpt_model_download import ANIMATIONGPT_MODEL_DIRECTORY
from workflow.common.cpu_generation import ID_PATTERN
from workflow.common.generation_estimates import calculate_generation_estimate
from workflow.common.generation_records import write_record_atomically
from workflow.common.generation_storage import resolve_generation_paths
from workflow.common.video_composite import digest
from . import contract as c
from .pipeline import run_pipeline

SCOPE = 'CPU 검증·모델 로드·추론·포즈 투영·압축'
HEARTBEAT = 4


def elapsed_samples(job, state):
    samples = []
    for path in sorted(job.parent.glob('*/' + files.STATE), reverse=True):
        if path.parent == job or path.parent.is_symlink() or path.is_symlink():
            continue
        try:
            old = json.loads(path.read_text())
            if old['status'] == files.DONE and old['request'] == state['request']:
                samples.append(old['finished'] - old['started'])
                if len(samples) == 10:
                    break
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return samples


def run(job):
    state = json.loads((job / files.STATE).read_text())
    state.update(started_at=datetime.fromtimestamp(state['started']).astimezone().isoformat())
    samples = elapsed_samples(job, state)
    stopped = threading.Event()
    lock = threading.Lock()

    def report(phase=None):
        with lock:
            if phase is not None:
                state.update(phase=c.PHASES[phase], processed=phase)
            basis = '같은 입력과 시드의 CPU 완료 시간 중앙값' if samples else '동일 입력의 완료 기록 대기'
            state.update(estimate=calculate_generation_estimate(state, samples, basis, SCOPE))
            write_record_atomically(job / files.STATE, state)

    def heartbeat():
        while not stopped.wait(HEARTBEAT):
            report()

    def check_cancel():
        if (job / files.STOP).exists():
            raise InterruptedError('사용자가 모션 생성을 취소했습니다.')

    thread = threading.Thread(target=heartbeat, daemon=True)
    thread.start()
    try:
        check_cancel()
        report(0)
        folder = job / c.RESULT
        result = run_pipeline(state['request'], folder, c.SOURCE, ANIMATIONGPT_MODEL_DIRECTORY,
                              report=report, check_cancel=check_cancel)
        report(3)
        with zipfile.ZipFile(job / c.ARCHIVE, 'x') as archive:
            for path in sorted(folder.rglob('*')):
                check_cancel()
                if path.is_file():
                    archive.write(path, path.relative_to(folder))
        check_cancel()
        info = result['motion']
        state.update(status=files.DONE, phase='완료', processed=len(c.PHASES), frames=info['frames'], fps=info['fps'],
                     pose_available=bool(result['pose_manifest']), pose_error=result['pose_unavailable_reason'],
                     sha256=digest(job / c.ARCHIVE), bytes=(job / c.ARCHIVE).stat().st_size)
    except InterruptedError:
        state.update(status=files.CANCELED, phase='취소됨')
    except Exception as error:
        traceback.print_exc()
        state.update(status=files.FAILED, phase='실패', error=str(error)[-800:])
    finally:
        stopped.set()
        thread.join()
        state.update(finished=time.time())
        report()


if __name__ == '__main__':
    identifier = sys.argv[1]
    if not ID_PATTERN.fullmatch(identifier):
        raise ValueError('작업 ID 형식 오류')
    run(resolve_generation_paths(c.ROOT, c.SERVICE)[0] / identifier)
