"""Pause waiting MiniMax I2V jobs after two consecutive identical worker failures."""
import hashlib
import json
from pathlib import Path
import re
import time

from workflow.common.generation_records import write_record_atomically
from workflow.common.gpu_chat_admission import hold_gpu_queue_lock


def record_outcome(queue, jobs, job, status):
    if job.parent != jobs or job.is_symlink():
        return
    marker = queue / '.minimax-i2v-failure'
    with hold_gpu_queue_lock(queue):
        attempt = status.get('attempt', '')
        if status.get('status') != 'failed' or not re.fullmatch('[0-9a-f]{32}', attempt):
            marker.unlink(missing_ok=True)
            return
        error = json.loads((job / 'attempts' / attempt / 'error.json').read_text())['error']
        if not error:
            marker.unlink(missing_ok=True)
            return
        signature = hashlib.sha256(error.encode()).hexdigest()
        now = time.time()
        previous = json.loads(marker.read_text()) if marker.is_file() else {}
        if previous.get('attempt') == attempt:
            return
        write_record_atomically(marker, dict(signature=signature, attempt=attempt, time=now))
        if previous.get('signature') != signature or not 0 <= now - previous['time'] <= 3600:
            return
        print('MiniMax I2V 동일 오류 2회 연속 발생, 대기 작업 일시정지 요청', flush=True)
        for ticket in queue.glob('*.json'):
            try:
                if ticket.is_symlink():
                    continue
                target = Path(json.loads(ticket.read_text())['path'])
                if (target.parent != jobs or target == job or target.is_symlink()
                        or not re.fullmatch('[a-zA-Z0-9_-]{1,128}', target.name)
                        or (target / 'cancel.request').exists()):
                    continue
                if json.loads((target / 'status.json').read_text()).get('status') == 'queued':
                    with (target / 'pause.request').open('x') as signal:
                        signal.write('minimax-i2v-repeated-failure')
            except FileExistsError:
                continue
            except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
                print('MiniMax 대기 작업 확인 실패', ticket.name, exc, flush=True)
