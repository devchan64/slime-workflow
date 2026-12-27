"""GPU 예약과 프로세스 그룹을 유지한 채 수치 오류에 한 번만 재시도한다."""
from workflow.common.gpu_job_contract import WORKER_FAILED_STATE, WORKER_STATUS_FILENAME
from workflow.common.minimax_recovery_contract import (
    BF16_PRECISION,
    INITIAL_ROLE, ROLE_ENV, RETRY_ROLE, RETRY_PLAN_ENV, RETRY_EXIT_CODE,
    FP32_PRECISION,
    LAYER_REPORT,
)
import json
import os
import re
import subprocess
import sys

from workflow.common.generation_records import write_record_atomically


def retry_plan(job, attempt):
    root = job/'attempts'/attempt
    if json.loads((root/'request.json').read_text()) != json.loads((job/'request.json').read_text()):
        raise ValueError('재시도 전 저장 입력이 변경되었습니다.')
    report = root/LAYER_REPORT
    plan = {'previous': attempt}
    if report.exists():
        evidence = json.loads(report.read_text())
        if evidence.get('math_layer') and evidence.get('precision') in (BF16_PRECISION, FP32_PRECISION):
            plan.update(math_layer=evidence['math_layer'], precision=evidence['precision'])
    return plan


def supervise(job, worker):
    command = [sys.executable, str(worker), '--job-dir', str(job)]
    # 두 자식 프로세스에 취소와 메모리 보호가 함께 적용되도록 세션을 유지한다.
    code = subprocess.call(command, env={**os.environ, ROLE_ENV: INITIAL_ROLE})
    if code != RETRY_EXIT_CODE:
        return code
    status = json.loads((job/WORKER_STATUS_FILENAME).read_text())
    previous = status.get('attempt', '')
    if not status.get('retry_pending') or not re.fullmatch('[a-f0-9]{32}', previous):
        return code
    try:
        if any((job/name).exists() for name in ('pause.request', 'cancel.request')):
            return code
        plan = retry_plan(job, previous)
        print('MiniMax 수치 오류 · 독립 프로세스 재시도 1/1', plan, flush=True)
        retry_env = {**os.environ, ROLE_ENV: RETRY_ROLE, RETRY_PLAN_ENV: json.dumps(plan)}
        return subprocess.call(command, env=retry_env)
    finally:
        # 실행 실패나 강제 종료 뒤에도 재시도 대기 상태를 해제한다.
        if json.loads((job/WORKER_STATUS_FILENAME).read_text()).get('retry_pending'):
            write_record_atomically(job/WORKER_STATUS_FILENAME, dict(status=WORKER_FAILED_STATE, attempt=previous))
