"""Linux FL2VA load diagnostics. Observations never participate in admission."""
import json
import os
import threading
import time
from contextlib import contextmanager
from pathlib import Path


def memory_fields(path, names):
    fields = {}
    for line in path.read_text(errors='replace').splitlines():
        key, _, value = line.partition(':')
        if key in names:
            fields[key] = int(value.split()[0])
    return fields


def snapshot(proc, worker_group):
    host = memory_fields(proc / 'meminfo', {'MemAvailable', 'SwapFree'})
    processes = []
    skipped = 0
    for directory in proc.glob('[0-9]*'):
        try:
            stat = (directory / 'stat').read_text(errors='replace')
            identity, _, fields = stat.rpartition(') ')
            fields = fields.split()
            memory = memory_fields(directory / 'status', {'VmRSS', 'RssAnon', 'RssFile', 'VmSwap'})
            if not memory:
                continue
            if (directory / 'stat').read_text(errors='replace').rpartition(') ')[2].split()[19] != fields[19]:
                skipped += 1
                continue
            processes.append(dict(pid=int(directory.name), start_ticks=int(fields[19]),
                                  name=identity.partition('(')[2], generator=int(fields[2]) == worker_group,
                                  **memory))
        except (OSError, ValueError, IndexError):
            skipped += 1
    return dict(time=time.time(), unit='KiB', host=host, skipped=skipped, processes=processes)


@contextmanager
def record_loading_memory(attempt):
    stop = threading.Event()
    group = os.getpgrp()

    def sample():
        try:
            baseline = None
            with (attempt / 'loading-memory.jsonl').open('x') as output:
                while True:
                    record = snapshot(Path('/proc'), group)
                    rows = record['processes']
                    if baseline is None:
                        baseline = {(row['pid'], row['start_ticks']): row.copy() for row in rows}
                    for row in rows:
                        initial = baseline.get((row['pid'], row['start_ticks']), {})
                        row['rss_anon_change_kib'] = row.get('RssAnon', 0) - initial.get('RssAnon', 0)
                        row['swap_change_kib'] = row.get('VmSwap', 0) - initial.get('VmSwap', 0)
                    output.write(json.dumps(record, ensure_ascii=True) + '\n')
                    output.flush()
                    if stop.wait(2):
                        break
        except (OSError, ValueError) as error:
            print(f'FL2VA 로딩 메모리 기록 중단: {error}', flush=True)

    thread = threading.Thread(target=sample, name='loading-memory', daemon=True)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join()
