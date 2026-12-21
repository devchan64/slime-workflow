"""Keep the queue reservation and process group across one fresh ROCm child."""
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
    report = root/'numeric-layer.json'
    plan = {'previous': attempt}
    if report.exists():
        evidence = json.loads(report.read_text())
        if evidence.get('math_layer') and evidence.get('precision') in ('bf16', 'fp32'):
            plan.update(math_layer=evidence['math_layer'], precision=evidence['precision'])
    return plan


def supervise(job, worker):
    command = [sys.executable, str(worker), '--job-dir', str(job)]
    # No separate session: cancellation and the memory guard cover both processes.
    code = subprocess.call(command, env=dict(os.environ, H3_PROCESS_ROLE='initial'))
    if code != 75:
        return code
    status = json.loads((job/'status.json').read_text())
    previous = status.get('attempt', '')
    if not status.get('retry_pending') or not re.fullmatch('[a-f0-9]{32}', previous):
        return code
    try:
        if any((job/name).exists() for name in ('pause.request', 'cancel.request')):
            return code
        plan = retry_plan(job, previous)
        print('MiniMax 수치 오류 · 독립 프로세스 재시도 1/1', plan, flush=True)
        return subprocess.call(command, env=dict(os.environ, H3_PROCESS_ROLE='retry',
                                                  H3_RETRY_PLAN=json.dumps(plan)))
    finally:
        # A failed launch or a killed child must not leave a pending retry forever.
        if json.loads((job/'status.json').read_text()).get('retry_pending'):
            write_record_atomically(job/'status.json', dict(status='failed', attempt=previous))
